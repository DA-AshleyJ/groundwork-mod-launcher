"""Apply manual crane luff to the checked Groundwork 0.1.4.10 render channel."""

from build_playthrough_models import match_numbered

BASE = 0x140000000
LUFF_SITE = 0x740C45F
STOCK_CALL = "e80c3d5800"
NATIVE_DRILL_STEP = 0x7990170
NATIVE_RESUME = 0x740C464
POSE_RESUME = 0x740C502


def install_luff(machine, jump, *, cache_luff):
    """Use the crane-owned angle while keeping the native drill on its original path."""
    identity = match_numbered("r9", 8, 0x10, b"runtime-spawn-", b"-liebherr-ltm1050",
                              "crane_luff_digits", "stock")
    branch = machine(f"""
        sub rsp, 0x40
        cmp r14b, 20
        jne stock
        mov r8, qword ptr [rbp+0x6cc8]
        test r8, r8
        jz stock
        cmp rbx, qword ptr [r8+0x2e58]
        jae stock
        mov r9, qword ptr [r8+0x2e50]
        test r9, r9
        jz stock
        imul r10, rbx, 0x620
        add r9, r10
        cmp byte ptr [r9+0x616], 20
        jne stock
        {identity}
        mov qword ptr [rsp+0x20], r9
        lea r10, [rip+luff_proc]
        mov rax, qword ptr [r10]
        xorps xmm0, xmm0
        test rax, rax
        jz apply
        mov rcx, r8
        mov rdx, r9
        call rax
        xorps xmm1, xmm1
        maxss xmm0, xmm1
    apply:
        minss xmm0, dword ptr [rip+max_angle]
        divss xmm0, dword ptr [rip+stock_angle]
        mov r9, qword ptr [rsp+0x20]
        movss dword ptr [r9+0x5c8], xmm0
        mov byte ptr [rdi+0xbe], 0
        mov dword ptr [rdi+0x7c], 0

        # A second renderer consumer still reads the rig fraction directly.
        # Invert its smoothstep so it sees the same explicit crane angle.
        xorps xmm2, xmm2
        ucomiss xmm0, xmm2
        jbe store_rig
        movss xmm3, dword ptr [rip+one]
        mov eax, 12
    invert:
        movaps xmm4, xmm2
        addss xmm4, xmm3
        mulss xmm4, dword ptr [rip+half]
        movaps xmm5, xmm4
        mulss xmm5, xmm4
        movaps xmm1, xmm4
        mulss xmm1, dword ptr [rip+negative_two]
        addss xmm1, dword ptr [rip+three]
        mulss xmm5, xmm1
        ucomiss xmm0, xmm5
        jbe upper
        movaps xmm2, xmm4
        jmp next_step
    upper:
        movaps xmm3, xmm4
    next_step:
        dec eax
        jnz invert
        addss xmm2, xmm3
        mulss xmm2, dword ptr [rip+half_travel]
        addss xmm2, dword ptr [rip+transport]
    store_rig:
        movss dword ptr [rdi+0x78], xmm2
        movaps xmm1, xmm0
        mov r15, qword ptr [rbp+0x6cb0]
        add rsp, 0x40
        jmp {BASE + POSE_RESUME:#x}
    stock:
        add rsp, 0x40
        call {BASE + NATIVE_DRILL_STEP:#x}
        jmp {BASE + NATIVE_RESUME:#x}
    max_angle:   .long 0x3f9c61aa
    stock_angle: .long 0x3fc02038
    one:         .long 0x3f800000
    half:        .long 0x3f000000
    negative_two:.long 0xc0000000
    three:       .long 0x40400000
    half_travel: .long 0x3ea66666
    transport:   .long 0x3eb33333
    """, {"luff_proc": cache_luff}, LUFF_SITE, extra_stack=(4, 0x40))
    jump(LUFF_SITE, STOCK_CALL, branch)
