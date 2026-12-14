"""Surface relief for the EC950EL fitted bucket contents in Steam 0.1.4.10."""
import fw30x
from math import cos, sin
from struct import pack

from ec950_rig_01410 import hook


def relief():
    # The native top surface is a 21 by 21 grid. Mix broad uneven ridges
    # with smaller clumps, fixed to the bucket so motion never causes flicker.
    # Scale the game's existing mound to preserve fill response and the rim.
    result = bytearray()
    for row in range(21):
        for col in range(21):
            height = (1.14 + .19*sin(.78*col + .33*row) + .15*cos(1.27*row - .42*col)
                      + .12*sin(2.53*col - 1.82*row) + .075*cos(2.14*row + 1.53*col))
            if row in (0, 20) or col in (0, 20):
                height = 1.
            result.extend(pack("<f", height))
    return result


def install(base, thunk, patch, rel):
    # 0x47f1610 has computed a fill-dependent height in XMM0. Only the
    # EC950 profile has 19 contour points and 1.113 m of usable half-width.
    # XMM10 is 2u-1. The fifth ABI argument on the stack is v.
    site = 0x47f1937
    original = bytes.fromhex("f3440f595758")
    return hook(thunk, patch, rel, site, original, f"""
        cmp dword ptr [rdi+0x58],{0x3f48f5c3 if fw30x.large() else 0x3f0b851f if fw30x.active() else 0x3f8e76c9:#x}
        jne resume
        cmp qword ptr [rdi+0x50],19
        jne resume
        movaps xmm1,xmm10
        mulss xmm1,dword ptr [rip+ten]
        addss xmm1,dword ptr [rip+ten]
        cvtss2si eax,xmm1
        cmp eax,20
        ja resume
        movss xmm1,dword ptr [rsp+0x120]
        mulss xmm1,dword ptr [rip+twenty]
        cvtss2si ecx,xmm1
        cmp ecx,20
        ja resume
        imul ecx,ecx,21
        add eax,ecx
        lea rcx,[rip+surface]
        mulss xmm0,dword ptr [rcx+rax*4]
    resume:
        mulss xmm10,dword ptr [rdi+0x58]
        jmp {base + site + len(original):#x}
    ten:
        .long 0x41200000
    twenty:
        .long 0x41a00000
    surface:
        .byte {','.join(str(b) for b in relief())}
    """)
