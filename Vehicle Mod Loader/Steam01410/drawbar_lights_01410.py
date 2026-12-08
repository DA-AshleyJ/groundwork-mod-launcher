"""Register private drawbar and detachable-body light layouts on Steam 0.1.4.10."""

from hashlib import sha256
import json

from man_drag_lamps import default_drag_lamp_layout
from man_drawbar_01410 import compare_bytes, matching
from uk_tipper_dealer_01410 import MAN_DRAWBAR, MAN_FLATBED, MAN_TIPPER

TABLE_ADDRESS = 0xA00C510
TABLE_SIZE = 0x280C
TABLE_SHA256 = "b9a5b7916ea19c9021d713d93a96a65ca2aac4b2084812841e19601a042886e7"
TABLE_SITE = 0x3BB2793
TABLE_STOCK = bytes.fromhex("488d05769d4506 48894518 48c745200c280000 48c7453000000000"
                           "48894538 48c745400c280000")
KEY_SITE = 0x3C45ED6
KEY_STOCK = bytes.fromhex("0fb64210c1e003")
KEY_RESTART = 0x3C45F20


def install(image, trailer_routes, embed, thunk, patch, rel, literal):
    original = image.get_data(TABLE_ADDRESS, TABLE_SIZE)
    if sha256(original).hexdigest() != TABLE_SHA256:
        raise ValueError("Unexpected 0.1.4.10 trailer lamp table")
    stock = json.loads(original)
    routes = [(offer, route[1], route[3].removeprefix(b"models/"))
              for offer, route in zip((MAN_DRAWBAR, MAN_TIPPER, MAN_FLATBED),
                                      (trailer_routes[i] for i in (0, 2, 3)), strict=True)]
    for n, (_, _, key) in enumerate(routes):
        name = key.decode("ascii")
        if name in stock:
            raise ValueError("The private trailer lamp key is already assigned")
        stock[name] = default_drag_lamp_layout() if n == 0 else []
    payload = json.dumps(stock, separators=(",", ":"), allow_nan=False).encode("ascii")
    table = embed(payload)
    base = image.OPTIONAL_HEADER.ImageBase

    def jump(site, original, target):
        patch(site, original, rel(b"\xe9", site, target).ljust(len(original), b"\x90"))

    build_table = thunk(f"""
        lea rax, [rip+trailer_lamp_table]
        mov qword ptr [rbp+0x18], rax
        mov qword ptr [rbp+0x20], {len(payload)}
        mov qword ptr [rbp+0x30], 0
        mov qword ptr [rbp+0x38], rax
        mov qword ptr [rbp+0x40], {len(payload)}
        jmp {base+TABLE_SITE+len(TABLE_STOCK)}
    """, hook_inside=TABLE_SITE, refs={"trailer_lamp_table": table})
    jump(TABLE_SITE, TABLE_STOCK, build_table)
    tests, names = [], []
    for n, (offer, kind, key) in enumerate(routes):
        label = f"try_next_{n}"
        name = f"lamp_name_{n}"
        tests.append(f"""
            cmp byte ptr [rdx+0x10], {kind}
            jne {label}
            cmp byte ptr [rax+0x230], {kind}
            jne {label}
            {matching(compare_bytes, 'rax', 0x48, 0x50, 'rcx', (*offer.legacy, offer.prefix),
                      f'lamp_match_{n}', label, f'lamp_id_{n}')}
        lamp_match_{n}:
            lea rax, [rip+{name}]
            mov r12d, {len(key)}
            jmp {base+KEY_RESTART}
            {label}:
        """)
        names.append(literal(name, key))
    selection = thunk(f"""
        mov rax, qword ptr [rbp+0x300]
        test rax, rax
        jz stock
        mov rcx, qword ptr [rdx+8]
        cmp rcx, qword ptr [rax+0x2a00]
        jae stock
        mov rax, qword ptr [rax+0x29f8]
        test rax, rax
        jz stock
        imul rcx, rcx, 0x238
        add rax, rcx
        {"".join(tests)}
        stock:
        .byte {",".join(map(str, KEY_STOCK))}
        jmp {base+KEY_SITE+len(KEY_STOCK)}
        {"".join(names)}
    """, hook_inside=KEY_SITE)
    jump(KEY_SITE, KEY_STOCK, selection)
    return table
