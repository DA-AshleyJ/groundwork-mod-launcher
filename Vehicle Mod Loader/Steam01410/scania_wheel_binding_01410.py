"""Bind the authored Scania wheels to their own centres in Steam 0.1.4.10."""

import json
from struct import pack, unpack_from


MARKER = "!GWS_SCANIA_AXLE"
HUB_WIDTH_KEY = "groundwork_scania_half_track_m"
CENTRE_STORE = 0x47F8FE9
TYRE_RADIUS = .55225
STOCK_STORE = bytes.fromhex("f30f11b550090000c7855409000085eb113ff30f11bd58090000")
# The constructor enumerates right then left, front axle first.
HUBS = (
    (1.012, 0.55, 2.10), (-1.012, 0.55, 2.10),
    (1.012, 0.55, -1.05), (-1.012, 0.55, -1.05),
    (1.012, 0.55, -2.40), (-1.012, 0.55, -2.40),
)


def mark_model(data, marker=MARKER):
    size = unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20:20 + size])
    nodes = doc["nodes"]
    if any(node.get("name") == marker for node in nodes):
        return data
    scene = doc["scenes"][doc.get("scene", 0)]
    scene["nodes"].append(len(nodes))
    nodes.append({"name": marker})
    encoded = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode()
    encoded += b" " * (-len(encoded) % 4)
    tail = data[20 + size:]
    return pack("<4sIIII", b"glTF", 2, 20 + len(encoded) + len(tail),
                len(encoded), 0x4E4F534A) + encoded + tail


def half_track(model):
    size = unpack_from("<I", model, 12)[0]
    doc = json.loads(model[20:20 + size])
    extras = doc.get("extras")
    distance = extras.get(HUB_WIDTH_KEY, HUBS[0][0]) if isinstance(extras, dict) else HUBS[0][0]
    if type(distance) not in (float, int) or not 0.8 <= distance <= 1.4:
        raise ValueError("The Rookden half-track must be between 0.8 and 1.4 metres.")
    return distance


def install(base, thunk, patch, rel, literal, *, wheel_half_track):
    """Replace the hub vector only when the render tree contains the Scania marker."""
    tag = MARKER.encode("ascii")
    assert len(tag) == 16
    first, second = unpack_from("<QQ", tag)
    stock = ",".join(str(value) for value in STOCK_STORE)
    centres = b"".join(pack("<4f", wheel_half_track if x > 0 else -wheel_half_track, y, z, 0)
                       for x, y, z in HUBS)
    # The native name lookup hands the same B-tree root and height to each wheel.
    # The marker sorts before the native part names, so inspect its leftmost key.
    # XMM8 retains the stock parent axle Z for the later child-relative subtraction.
    code = f"""
        mov [rsp+0x20], rax
        mov r10, [rbp+0x9e0]
        mov r11, [rbp+0x988]
        cmp r11, 8
        ja stock
    left:
        test r10, r10
        jz stock
        test r11, r11
        jz leaf
        mov r10, [r10+0x170]
        dec r11
        jmp left
    leaf:
        cmp word ptr [r10+0x16a], 0
        je stock
        cmp qword ptr [r10+0x18], 16
        jne stock
        mov r10, [r10+0x10]
        test r10, r10
        jz stock
        mov r11, {first:#x}
        cmp [r10], r11
        jne stock
        mov r11, {second:#x}
        cmp [r10+8], r11
        jne stock
        lea r10, [r13-1]
        cmp r10, 5
        ja stock
        shl r10, 4
        lea r11, [rip+centres]
        add r11, r10
        movss xmm6, [r11]
        movss xmm7, [r11+8]
        mov r10d, [r11+4]
        movss [rbp+0x950], xmm6
        mov [rbp+0x954], r10d
        movss [rbp+0x958], xmm7
        jmp resume
    stock:
        .byte {stock}
    resume:
        mov rax, [rsp+0x20]
        jmp {base+CENTRE_STORE+len(STOCK_STORE):#x}
        {literal("centres", centres)}
    """
    address = thunk(code, hook_inside=CENTRE_STORE)
    replacement = rel(b"\xe9", CENTRE_STORE, address).ljust(len(STOCK_STORE), b"\x90")
    patch(CENTRE_STORE, STOCK_STORE, replacement)
    # The wheel constructor reads its rolling radius separately from its
    # pivot. XMM7 and XMM8 are the child and parent Z used by the native
    # subtraction below. Only the Scania uses different stations.
    site = 0x47F91BC
    original = bytes.fromhex("f20f1015fc5a6a05")
    rolling = thunk(f"""
        ucomiss xmm7, xmm8
        je stock
        movsd xmm2, [rip+fitted]
        jmp {base+site+len(original):#x}
    stock:
        movsd xmm2, [rip+standard]
        jmp {base+site+len(original):#x}
        {literal("fitted", pack("<2f",TYRE_RADIUS,.19))}
        {literal("standard", pack("<2f",.57,.19))}
    """, hook_inside=site)
    patch(site, original, rel(b"\xe9", site, rolling).ljust(len(original), b"\x90"))
    # The GLB's .55 m pivot recentres the vertices, but the suspension
    # parent still starts at .57 m. Apply the wheel radius difference once
    # on either child-construction path, retaining native suspension travel.
    # XMM7 now contains child Z minus parent Z (zero on stock wheels).
    for site in (0x47F9262, 0x47F92E8):
        original = bytes.fromhex("c744301c00000000")
        height = thunk(f"""
            movd ecx, xmm7
            shl ecx, 1
            jz store
            mov ecx, {int.from_bytes(pack("<f",TYRE_RADIUS-.57),"little")}
        store:
            mov [rax+rsi+0x1c], ecx
            jmp {base+site+len(original):#x}
        """, hook_inside=site)
        patch(site, original, rel(b"\xe9",site,height).ljust(len(original), b"\x90"))
    return address
