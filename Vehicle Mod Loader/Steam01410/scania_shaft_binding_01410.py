"""Supply the three authored prop-shaft mounts for a local-space Scania asset."""
import json
import math
from struct import pack, unpack_from
from scania_wheel_binding_01410 import MARKER

MOUNT_LOAD = 0x47F9492
STOCK_LOAD = bytes.fromhex("f30f10b48580030000f2450f104c8e20f3450f10448e28")

def mount_rows(model):
    size = unpack_from("<I", model, 12)[0]
    document = json.loads(model[20:20 + size])
    nodes = {n.get("name"): n for n in document["nodes"]}
    rows = []
    for i in range(1, 4):
        node = nodes.get(f"Semi_Day_Cab_Driveshaft_{i}", {})
        if node.get("extras", {}).get("scania_shaft_space") != "mount-local":
            return None
        xyz, quat = node["translation"], node["rotation"]
        if len(xyz)!=3 or len(quat)!=4 or any(not math.isfinite(v) for v in (*xyz,*quat)):
            raise ValueError("Invalid prop-shaft placement")
        if abs(quat[1])+abs(quat[2])>1e-5 or abs(sum(v*v for v in quat)-1)>1e-5:
            raise ValueError("Expected a longitudinal shaft with a pitch-only mount")
        pitch=2*math.atan2(quat[0],quat[3])
        if abs(xyz[0])>.2 or not 0<xyz[1]<1.5 or abs(xyz[2])>4 or abs(pitch)>.7:
            raise ValueError("Prop-shaft placement outside the Rookden chassis")
        rows.append((*xyz,pitch))
    return rows

def install(base, thunk, patch, rel, literal, model):
    rows=mount_rows(model)
    if rows is None:
        return None
    a,b=unpack_from("<QQ", MARKER.encode())
    stock=",".join(map(str,STOCK_LOAD))
    data=b"".join(pack("<4f",*row) for row in rows)
    code=f"""
        mov r10, [rbp+0x9e0]
        mov r11, [rbp+0x988]
        cmp r11, 8
        ja stockshaft
    shaftleft:
        test r10, r10
        jz stockshaft
        test r11, r11
        jz shaftleaf
        mov r10, [r10+0x170]
        dec r11
        jmp shaftleft
    shaftleaf:
        cmp word ptr [r10+0x16a], 0
        je stockshaft
        cmp qword ptr [r10+0x18], 16
        jne stockshaft
        mov r10, [r10+0x10]
        test r10, r10
        jz stockshaft
        mov r11, {a:#x}
        cmp [r10], r11
        jne stockshaft
        mov r11, {b:#x}
        cmp [r10+8], r11
        jne stockshaft
        cmp rax, 2
        ja stockshaft
        mov r10, rax
        shl r10, 4
        lea r11, [rip+shaftdata]
        add r10, r11
        movss xmm6, [r10+12]
        movsd xmm9, [r10]
        movss xmm8, [r10+8]
        jmp shaftresume
    stockshaft:
        .byte {stock}
    shaftresume:
        jmp {base+MOUNT_LOAD+len(STOCK_LOAD):#x}
        {literal("shaftdata",data)}
    """
    loc=thunk(code,hook_inside=MOUNT_LOAD)
    patch(MOUNT_LOAD, STOCK_LOAD, rel(b"\xe9", MOUNT_LOAD, loc).ljust(len(STOCK_LOAD), b"\x90"))
    return loc
