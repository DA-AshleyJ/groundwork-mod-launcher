"""Fit the MAN drawbar's tandem suspension to its four visible wheels."""

from runtime.man_wagon_drag import NATIVE_PLATFORM


LIVE_HEIGHT_SITE = 0x147381B20
LIVE_HEIGHT_BYTES = bytes.fromhex("488b85e02a0000")
PREVIEW_HEIGHT_SITE = 0x14789BE35
PREVIEW_HEIGHT_BYTES = bytes.fromhex("660f7ef866440f7ec1")
WHEEL_FORCE_SITES = (
    (0x147382553, bytes.fromhex("f3440f1095606a0000f3450f58d2"),
     "mov r11,qword ptr [rbp+0x6be0]",
     "movss xmm10,dword ptr [rbp+0x6a60]; addss xmm10,xmm10"),
    (0x14789C860, bytes.fromhex("f3440f109d90010000f3450f58db"),
     "mov r11,r15",
     "movss xmm11,dword ptr [rbp+0x190]; addss xmm11,xmm11"),
)


def drawbar_check(compare, drawbar_id):
    return f"""
        cmp byte ptr [r11+0x230],{NATIVE_PLATFORM}
        jne stock
        cmp qword ptr [r11+0x50],{len(drawbar_id)}
        jne stock
        mov r11,qword ptr [r11+0x48]
        test r11,r11
        jz stock
        {compare("r11", drawbar_id, "stock")}
    """


def patch_drag_terrain(jump, stub, compare, *, drawbar_id):
    # The donor fits height and side slope to three pairs. At its calibrated
    # halfway position the middle pair's interpolated height leaves the fit
    # determined by the four actual tyres, including over a local crest.
    check = drawbar_check(compare, drawbar_id)
    code = stub(f"""
        pushfq
        push r11
        mov r11,qword ptr [rbp+0x6be0]
        {check}
        movsd xmm0,qword ptr [rbp+0x2ad0]
        movsd xmm1,qword ptr [rbp+0x2ae0]
        addps xmm0,xmm1
        movsd xmm1,qword ptr [rip+halves]
        mulps xmm0,xmm1
        movsd qword ptr [rbp+0x2ad8],xmm0
    stock:
        pop r11
        popfq
        mov rax,qword ptr [rbp+0x2ae0]
        jmp {LIVE_HEIGHT_SITE + len(LIVE_HEIGHT_BYTES)}
    halves: .float 0.5, 0.5
    """, {}, LIVE_HEIGHT_SITE, extra_stack=(3, 16))
    jump(LIVE_HEIGHT_SITE, LIVE_HEIGHT_BYTES, code)

    code = stub(f"""
        pushfq
        push r11
        mov r11,r15
        {check}
        movaps xmm9,xmm7
        addss xmm9,xmm11
        mulss xmm9,dword ptr [rip+half]
        movaps xmm10,xmm8
        addss xmm10,xmm0
        mulss xmm10,dword ptr [rip+half]
    stock:
        pop r11
        popfq
        movd eax,xmm7
        movd ecx,xmm8
        jmp {PREVIEW_HEIGHT_SITE + len(PREVIEW_HEIGHT_BYTES)}
    half: .float 0.5
    """, {}, PREVIEW_HEIGHT_SITE, extra_stack=(3, 16))
    jump(PREVIEW_HEIGHT_SITE, PREVIEW_HEIGHT_BYTES, code)

    # These are the two wheel-update exits immediately before the axle
    # aggregates. Eliminate all three simulated forces on each unused tyre.
    # Keep the real tyres' native load, drag, roll and suspension.
    for site, original, trailer, restore in WHEEL_FORCE_SITES:
        code = stub(f"""
            pushfq
            push r11
            {trailer}
            {check}
            {trailer}
            mov qword ptr [r11+0x108],0
            mov dword ptr [r11+0x110],0
            mov qword ptr [r11+0x124],0
            mov dword ptr [r11+0x12c],0
        stock:
            pop r11
            popfq
            {restore}
            jmp {site + len(original)}
        """, {}, site, extra_stack=(3, 16))
        jump(site, original, code)
