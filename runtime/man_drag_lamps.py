"""Supply a private lamp layout for the MAN drawbar trailer."""

from hashlib import sha256
import json

from runtime.man_drag_model import DRAG_MODEL_KEY
from runtime.man_wagon_drag import DRAWBAR_ID, NATIVE_PLATFORM


DRAG_LAMP_KEY = DRAG_MODEL_KEY.removeprefix(b"models/")
STOCK_LAMP_TABLE = 0x149F8B598
STOCK_LAMP_SIZE = 0x280C
LAMP_TABLE_SHA256 = frozenset({
    "614b21d1550e0656714abf5364d6e9e2027040b7aeedd21680a64631cf097783",
    # The verified standalone MAN runtime includes four additional emitters.
    "ac7f79701bad36c8a4c8a2f8cc4ad92675bdb1c5ea933d6ee785aa94c9dba537",
})

LAMP_TABLE_SITE = 0x143FE7FC3
LAMP_TABLE_ORIGINAL = bytes.fromhex(
    "488d05ce35fa05 48894518 48c745200c280000 48c7453000000000"
    " 48894538 48c745400c280000"
)
LAMP_KEY_SITE = 0x143BFBE76
LAMP_KEY_ORIGINAL = bytes.fromhex("0fb64210c1e003")
LAMP_KEY_CONTINUATION = 0x143BFBEC0


def default_drag_lamp_layout(*, deck_offset=-2.772):
    """Place the game emitters on the drag's existing lamp meshes."""
    lamps = []
    for side in (-1, 1):
        lamps.append({
            "kind": "TailBrake",
            "position": [side * .925, .675, deck_offset - .329],
            "yaw_degrees": 180,
            "mount": "Body",
            "size": [.080, .057],
            "surface": "Drawbar rear cluster",
        })
        for station in (.31, 4.15):
            lamps.append({
                "kind": "SideMarker",
                "position": [side * 1.245, .91, deck_offset + station],
                "yaw_degrees": side * 90,
                "mount": "Body",
                "size": [.112, .055],
                "surface": "Drawbar amber marker",
            })
    return lamps


def build_drag_lamp_table(pe, layout):
    """Append the drawbar to a copy of the verified stock lamp definitions."""
    original = pe.get_data(STOCK_LAMP_TABLE - pe.OPTIONAL_HEADER.ImageBase, STOCK_LAMP_SIZE)
    if sha256(original).hexdigest() not in LAMP_TABLE_SHA256 or not original.endswith(b"}\n"):
        raise ValueError("Unrecognised stock trailer lamp table")
    if not isinstance(layout, (list, tuple)) or not layout:
        raise ValueError("The drag lamp layout must contain a list of emitters")
    key = json.dumps(DRAG_LAMP_KEY.decode("ascii"))
    lamps = json.dumps(layout, separators=(",", ":"), allow_nan=False)
    return original[:-2].rstrip(b"\n") + f",\n  {key}: {lamps}\n}}\n".encode("ascii")


def patch_drag_lamps(pe, jump, stub, compare, embed, *,
                     drawbar_id=DRAWBAR_ID, layout=None):
    """Register the private layout and select it for the matching instance."""
    if not drawbar_id or len(drawbar_id) > 64 or b"\0" in drawbar_id:
        raise ValueError("Invalid drawbar trailer identity")

    base = pe.OPTIONAL_HEADER.ImageBase
    for site, expected in ((LAMP_TABLE_SITE, LAMP_TABLE_ORIGINAL),
                           (LAMP_KEY_SITE, LAMP_KEY_ORIGINAL)):
        if pe.get_data(site - base, len(expected)) != expected:
            raise ValueError(f"Unexpected trailer lamp selector at {site:#x}")

    if layout is None:
        layout = default_drag_lamp_layout()
    table = build_drag_lamp_table(pe, layout)
    size = len(table)
    initialise = stub(f"""
        lea rax, [rip + drag_lamp_table]
        mov qword ptr [rbp+0x18], rax
        mov qword ptr [rbp+0x20], {size}
        mov qword ptr [rbp+0x30], 0
        mov qword ptr [rbp+0x38], rax
        mov qword ptr [rbp+0x40], {size}
        jmp {LAMP_TABLE_SITE + len(LAMP_TABLE_ORIGINAL)}
    """, {"drag_lamp_table": embed(table)}, LAMP_TABLE_SITE)
    jump(LAMP_TABLE_SITE, LAMP_TABLE_ORIGINAL, initialise)

    # RDX points to the render descriptor. The native branch uses the same
    # array and stride after selecting a lamp layout for this descriptor.
    choose = stub(f"""
        cmp byte ptr [rdx+0x10], {NATIVE_PLATFORM}
        jne stock
        mov rax, qword ptr [rbp+0x300]
        test rax, rax
        jz stock
        mov rcx, qword ptr [rdx+8]
        cmp rcx, qword ptr [rax+0x29f8]
        jae stock
        mov rax, qword ptr [rax+0x29f0]
        test rax, rax
        jz stock
        imul rcx, rcx, 0x238
        add rax, rcx
        cmp byte ptr [rax+0x230], {NATIVE_PLATFORM}
        jne stock
        cmp qword ptr [rax+0x50], {len(drawbar_id)}
        jne stock
        mov rax, qword ptr [rax+0x48]
        test rax, rax
        jz stock
        {compare("rax", drawbar_id, "stock")}
        lea rax, [rip + drag_lamp_key]
        mov r12d, {len(DRAG_LAMP_KEY)}
        jmp {LAMP_KEY_CONTINUATION}
    stock:
        movzx eax, byte ptr [rdx+0x10]
        shl eax, 3
        jmp {LAMP_KEY_SITE + len(LAMP_KEY_ORIGINAL)}
    drag_lamp_key:
        .byte {','.join(map(str, DRAG_LAMP_KEY))}
    """, {}, LAMP_KEY_SITE)
    jump(LAMP_KEY_SITE, LAMP_KEY_ORIGINAL, choose)
