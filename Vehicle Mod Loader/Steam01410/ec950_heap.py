"""Surface relief for the EC950EL fitted bucket contents in Steam 0.1.4.10."""
from ec950_payload_width import HALF_WIDTHS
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


def install(base, thunk, patch, rel, rigs):
    # The fitted profiles carry the authored inner half-width. Do not
    # alter unselected profiles or the stock bucket's relief.
    widths = [int.from_bytes(pack("<f", HALF_WIDTHS[k]), "little") for k in rigs]
    checks = "\n".join(f"cmp dword ptr [rdi+0x58],{w:#x}\nje fitted" for w in widths)
    # XMM10 is 2u-1. The fifth ABI argument on the stack is v.
    site = 0x47f1937
    original = bytes.fromhex("f3440f595758")
    return hook(thunk, patch, rel, site, original, f"""
        {checks}
        jmp resume
    fitted:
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
