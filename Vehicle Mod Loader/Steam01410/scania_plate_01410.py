"""Pivot the Scania's fifth-wheel casting to follow a coupled UK skid plate."""
from struct import pack, unpack
from scania_wheel_binding_01410 import MARKER

ATTACH = 0x47F8B62
POSE = 0x3FB6B8E
# The native axial joint has no indices. Tag its unused data bytes so it
# stays distinct from the tractor's three rotating prop shafts.
PLATE = 0x534314


def _relative_rotation():
    # Inverse chassis orientation times trailer orientation, xyzw.
    parts = (
        ("+30", "-03", "-12", "+21"),
        ("+31", "+02", "-13", "-20"),
        ("+32", "-01", "+10", "-23"),
        ("+33", "+00", "+11", "+22"),
    )
    code = []
    for index, terms in enumerate(parts):
        for n, (sign, a, b) in enumerate(terms):
            dest = f"xmm{index}" if n == 0 else "xmm4"
            code.append(f"movss {dest}, [r8+{0x3fc+int(a)*4}]")
            code.append(f"mulss {dest}, [rdx+{0x178+int(b)*4}]")
            if n:
                op = "addss" if sign == "+" else "subss"
                code.append(f"{op} xmm{index}, xmm4")
    return "\n".join(code)


def install(base, thunk, patch, rel, literal, match_numbered):
    first, last = unpack("<QQ", MARKER.encode())
    name = b"scania_fifth_wheel"
    # Insert one dynamic parent at the kingpin. Reuse the native entity
    # constructor and its queued hierarchy operation. The original static
    # mesh lookup subtracts the pivot, preserving its authored position.
    mount = thunk(f"""
        mov r10, r8
        mov r11, r9
        cmp r11, 8
        ja stock
    descend:
        test r10,r10
        jz stock
        test r11,r11
        jz leaf
        mov r10,[r10+0x170]
        dec r11
        jmp descend
    leaf:
        cmp word ptr [r10+0x16a],0
        je stock
        cmp qword ptr [r10+0x18],16
        jne stock
        mov r10,[r10+0x10]
        test r10,r10
        jz stock
        mov r11,{first:#x}
        cmp [r10],r11
        jne stock
        mov r11,{last:#x}
        cmp [r10+8],r11
        jne stock
        lea rax,[rip+centre]
        mov [rsp+0x38],rax
        lea rax,[rip+label]
        mov [rsp+0x28],rax
        mov qword ptr [rsp+0x30],{len(name)}
        mov qword ptr [rsp+0x20],{PLATE}
        mov rcx,[rbp+0xa38]
        mov rdx,[rbp+0xa40]
        mov r8,[rbp+0xa28]
        movzx r9d,byte ptr [rbp+0x970]
        call {base+0x4786da0}
        mov [rsp+0x30],rax
        mov rcx,[rbp+0xa60]
        test rcx,rcx
        cmovz rcx,[rbp+0xa58]
        mov rdx,[rcx+0x10]
        mov rax,[rcx]
        sub rax,rdx
        cmp rax,0x68
        jae attach
        mov qword ptr [rsp+0x20],1
        mov r8d,0x68
        mov r9d,1
        call {base+0x94d48e0}
        mov rcx,[rbp+0xa60]
        test rcx,rcx
        cmovz rcx,[rbp+0xa58]
        mov rdx,[rcx+0x10]
    attach:
        mov rax,[rcx+8]
        add rax,rdx
        lea r10,[rip+link]
        mov [rax],r10
        movups xmm0,[rip+identity]
        movups [rax+8],xmm0
        lea r10,[rip+centre]
        mov [rsp+0x38],r10
        movups xmm0,[r10]
        movups [rax+0x18],xmm0
        movabs r10,0x3f8000003f800000
        mov [rax+0x28],r10
        mov r10,[rbp+0x9a0]
        mov [rax+0x38],r10
        mov byte ptr [rax+0x48],0
        mov r10,[rsp+0x30]
        mov [rax+0x58],r10
        add qword ptr [rcx+0x10],0x68
        lea rax,[rip+mesh_name]
        mov [rsp+0x20],rax
        mov qword ptr [rsp+0x28],0x18
        mov rcx,[rbp+0xa60]
        mov rdx,[rbp+0xa58]
        mov r8,[rbp+0x9e0]
        mov r9,[rbp+0x988]
    stock:
        call {base+0x4785900}
        jmp {base+ATTACH+5}
        {literal("centre",pack("<4f",0,1.34,-2,1))}
        {literal("identity",pack("<4f",0,0,0,1))}
        {literal("label",name)}
    """,hook_inside=ATTACH,refs={"link":0x5675B40,"mesh_name":0xA01F54C})
    patch(ATTACH,rel(b"\xe8",ATTACH,0x4785900),rel(b"\xe9",ATTACH,mount))

    # The joint pass has already resolved the machine and its world slot.
    # Strip yaw twist so the plate stays pointed along the tractor's frame.
    match = match_numbered("r8",8,0x10,b"runtime-spawn-",b"-scania-xt-6x4",
                           "scan_digits","resume")
    uk = match_numbered("rdx",0x48,0x50,b"runtime-aggregate-tipper-",b"",
                        "uk_digits","next")
    pose = thunk(f"""
        cmp dword ptr [r13],{PLATE}
        jne resume
        mov r8,[rbp+0x248]
        cmp byte ptr [r8+0x616],18
        jne resume
        {match}
        movups xmm0,[rip+identity]
        movaps [rbp-0x20],xmm0
        mov rcx,[rbp+0x228]
        mov rdx,[rcx+0x29f8]
        mov r9,[rcx+0x2a00]
        test rdx,rdx
        jz resume
        cmp r9,512
        ja resume
        mov rcx,[rbp+0x1c0]
    trailer:
        test r9,r9
        jz resume
        cmp qword ptr [rdx],1
        jne next
        cmp [rdx+8],rcx
        jne next
        cmp byte ptr [rdx+0x230],1
        je tilt
    next:
        add rdx,0x238
        dec r9
        jmp trailer
    tilt:
        {uk}
        {_relative_rotation()}
        movaps xmm4,xmm0
        mulss xmm4,xmm1
        mulss xmm0,xmm3
        movaps xmm5,xmm2
        mulss xmm5,xmm1
        addss xmm0,xmm5
        mulss xmm2,xmm3
        subss xmm2,xmm4
        mulss xmm3,xmm3
        mulss xmm1,xmm1
        addss xmm3,xmm1
        ucomiss xmm3,[rip+minimum]
        jb resume
        ucomiss xmm3,[rip+maximum]
        ja resume
        sqrtss xmm4,xmm3
        shufps xmm4,xmm4,0
        xorps xmm1,xmm1
        unpcklps xmm0,xmm1
        unpcklps xmm2,xmm3
        movlhps xmm0,xmm2
        divps xmm0,xmm4
        movaps [rbp-0x20],xmm0
    resume:
        xorps xmm3,xmm3
        movzx eax,byte ptr [r13+6]
        jmp {base+POSE+8}
        {literal("identity",pack("<4f",0,0,0,1))}
        {literal("minimum",pack("<f",.8))}
        {literal("maximum",pack("<f",1.001))}
    """,hook_inside=POSE)
    patch(POSE,bytes.fromhex("0f57db410fb64506"),rel(b"\xe9",POSE,pose)+b"\x90"*3)
    return {"scania-plate-mount":mount,"scania-plate-pose":pose}
