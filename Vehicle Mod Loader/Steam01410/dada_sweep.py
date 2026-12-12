"""Move the native tyre and cargo contact strips with each Dada bogie."""
from man_drawbar_01410 import BASE, numbered
from uk_tipper_dealer_01410 import DADA


def install(machine, jump, compare, dada):
    # Native wheel query 0x7910B30 has a 0x448 frame and no calls.
    # Keep a snapshot in its unused incoming RCX home slot. At the strip
    # writer RDX no longer holds the trailer. Leave all other rows alone.
    prefix = DADA.prefix
    site = 0x7910BA7
    route = machine(f"""
        mov qword ptr [rsp+0x450],0
        cmp r10b,1
        jne stock
        {numbered(compare,'qword ptr [rdx+0x48]','qword ptr [rdx+0x50]',
                  'r11',prefix,'stock','deck_digit')}
        mov r11,[rdx+0x48]
        movzx eax,byte ptr [r11+{len(prefix)}]
        sub eax,48
        cmp qword ptr [rdx+0x50],{len(prefix)+1}
        je row
        cmp qword ptr [rdx+0x50],{len(prefix)+2}
        jne stock
        test eax,eax
        jz stock
        imul eax,eax,10
        movzx r11d,byte ptr [r11+{len(prefix)+1}]
        lea eax,[rax+r11-48]
        cmp eax,27
        ja stock
    row:
        imul eax,eax,20
        lea r11,[rip+decks]
        mov rax,[r11+rax]
        mov [rsp+0x450],rax
    stock:
        xor eax,eax
        movss xmm15,[rsp+0x480]
        jmp {BASE+site+10}
    """, {"decks": dada+128+16}, site)
    jump(site, "f3440f10bc2480040000", route)

    site = 0x7910C44
    route = machine(f"""
        maxss xmm0,xmm1
        addss xmm0,xmm3
        addss xmm0,[rsp+0x450]
        addss xmm0,[rsp+0x454]
        jmp {BASE+site+8}
    """, {}, site)
    jump(site, "f30f5fc1f30f58c3", route)

    # Each segment has an enabled flag, two Z stations, two heights and
    # half-width. The deck front and the raised tractor neck stay fixed.
    site = 0x79111BE
    slide = "".join(f"""
        movss xmm1,[rsp+{station}]
        subss xmm1,[rsp+0x450]
        movss [rsp+{station}],xmm1
    """ for station in (0x18c, 0x1a4, 0x1a8, 0x1bc, 0x1c0))
    route = machine(f"""
        cmp qword ptr [rsp+0x450],0
        je stock
        {slide}
        movss xmm1,[rsp+0x19c]
        addss xmm1,[rsp+0x454]
        movss [rsp+0x19c],xmm1
    stock:
        movss xmm1,[rsp+0x470]
        jmp {BASE+site+9}
    """, {}, site)
    jump(site, "f30f108c2470040000", route)
