"""Use the EX-20C animated cylinders at the 50G's attachment points only."""

from struct import pack

from ec950_rig_01410 import float_store, hook, select_model

from Steam01410.jd50g_fit import EXHAUST, MARKER, rotate_bucket

# Model-space pin centres before the EX-20C visual bind offset.
# The stock constructor registers two boom cylinders. Skip the second on the 50G.
MOUNTS = (
    (0x4816D14, (-0.078, 1.198, 0.654), (-0.077, 3.269, 2.375)),
    (0x4816D9B, None, None),
    (0x4816E22, (-0.076, 4.125, 2.630), (-0.075, 3.623, 5.544)),
    (0x4816EA1, (-0.073, 2.641, 5.491), (-0.0716, 0.7647, 4.7576)),
)


# The native bucket solver consumes left and right bind-space endpoints
# before it applies the coupler, bucket curl, stick, boom and upper rotation.
# Keep the full EX-20C cutting width. Only its stock Y and Z miss our teeth.
CUT_SITES = (0x784ABBF, 0x784AC00)
TOOTH_YZ = rotate_bucket(0.005257, 3.473151)


PROFILE_START = 0xB314D20
PROFILE_SITE = 0x7292FDA


def bucket_profile():
    """Map measured working surfaces into the common stock bucket template."""
    # Invert the native EX-20C transform applied before articulation.
    def bind(x, y, z):
        y -= 0.9162
        z -= 4.3342
        c, s = 1 - 2 * .919965**2, -2 * .919965 * .392
        return ((x + .0729) / .8625 - .06784,
                (c * y + s * z) / .8625 + .5186,
                (c * z - s * y) / .8625 + 3.4239)

    def segment(x, start, end, width, thickness):
        # The native iterator has already copied the name. Keep its stride.
        return pack("<16x8f", *bind(x, *start), *bind(x, *end), width / .8625, thickness / .8625)

    centres = (-.415478, -.2070465, .061304, .268957)
    shell = ((.018, 3.59834), (.026, 4.2895), (.092, 4.4529), (.233, 4.56188),
             (.339, 4.57211), (.471, 4.4893), (.671, 4.2953), (.579, 4.11649))
    shell = [rotate_bucket(*point) for point in shell]
    teeth = [segment(x, TOOTH_YZ, shell[0], .045594, .011) for x in centres]
    body = [segment(-.0729, a, b, .928166, .022) for a, b in zip(shell, shell[1:])]
    return b"".join(teeth + body)


def install(base, thunk, patch, rel, match_numbered, *, shared_exhaust=False):
    original = bytes.fromhex("488b8d380a0000")
    routes = {}
    for site, barrel, rod in MOUNTS:
        if barrel is None:
            # Resume at the stick descriptor, after the right lift registration.
            update = f"jmp {base + 0x4816DB9:#x}"
        else:
            update = "\n".join(
                float_store(offset + axis * 4, value)
                for offset, pin in ((0x840, barrel), (0x370, rod))
                for axis, value in enumerate(pin)
            )
        routes[f"jd50g-ram-{site:x}"] = hook(thunk, patch, rel, site, original, f"""
            {select_model('[rbp+0x990]', '[rbp+0x9b0]', 'resume', marker=MARKER)}
            {update}
        resume:
            mov rcx, [rbp+0xa38]
            jmp {base + site + len(original):#x}
        """)
    for site in CUT_SITES:
        original = bytes.fromhex("c7451889b94640")
        select = match_numbered("rbx", 8, 0x10, b"runtime-spawn-", b"-johndeere50g",
                                "deere_digits", "stock_cut")
        routes[f"jd50g-cut-{site:x}"] = hook(thunk, patch, rel, site, original, f"""
            mov dword ptr [rbp+0x18],0x4046b989
            cmp byte ptr [rbx+0x616],13
            jne stock_cut
            {select}
            {float_store(0x14, TOOTH_YZ[0])}
            {float_store(0x18, TOOTH_YZ[1])}
        stock_cut:
            jmp {base + site + len(original):#x}
        """)
    profile = bucket_profile()
    select = match_numbered("rbx", 8, 0x10, b"runtime-spawn-", b"-johndeere50g",
                            "profile_digits", "stock_profile")
    original = bytes.fromhex("488b5a18f2410f106710")
    routes["jd50g-bucket-profile"] = hook(thunk, patch, rel, PROFILE_SITE, original, f"""
        mov rbx, [rdx+0x18]
        lea rax, [{base + PROFILE_START:#x}]
        mov r10, r15
        sub r10, rax
        cmp r10, {len(profile)}
        jae stock_profile
        cmp byte ptr [rbx+0x616],13
        jne stock_profile
        {select}
        lea rax, [{base + PROFILE_START:#x}]
        sub r15, rax
        lea rax, [rip+deere_profile]
        add r15, rax
    stock_profile:
        movsd xmm4, [r15+0x10]
        jmp {base + PROFILE_SITE + len(original):#x}
    deere_profile:
        .byte {",".join(map(str, profile))}
    """)
    routes["jd50g-contents"] = install_contents(base, thunk, patch, rel, match_numbered)
    if shared_exhaust:
        # The mixed fleet installs both particle routes together in fw_lines.
        return routes
    # Both particle paths consume a copy of the primary exhaust descriptor.
    # Retain the upper-body pivot transform, direction and heat.
    for site, record, offset, opcode, replay in (
        (0x3F4B32A, "r13", 0x3B0, "488b85c0030000", "mov rax,[rbp+0x3c0]"),
        (0x3F4CA37, "r15", 0x1C0, "0f1085c0010000", "movups xmm0,[rbp+0x1c0]"),
    ):
        select = match_numbered(record, 8, 0x10, b"runtime-spawn-", b"-johndeere50g",
                                "pipe_digits", "stock_pipe")
        update = "\n".join(float_store(offset+4*i, v) for i, v in enumerate(EXHAUST))
        routes[f"jd50g-exhaust-{site:x}"] = hook(thunk, patch, rel, site, bytes.fromhex(opcode), f"""
            cmp byte ptr [{record}+0x616],13
            jne stock_pipe
            {select}
            {update}
        stock_pipe:
            {replay}
            jmp {base + site + 7:#x}
        """)
    # Native level 2 emits 12 to 55 particles/s versus the EX-20C's 60 to
    # 280 at level 5. Preserve a disabled or already lower smoke setting.
    select = match_numbered("r15", 8, 0x10, b"runtime-spawn-", b"-johndeere50g",
                            "smoke_digits", "stock_smoke")
    routes["jd50g-smoke"] = hook(thunk, patch, rel, 0x3F4CDB7, bytes.fromhex("440fb6a5ee030000"), f"""
        movzx r12d,byte ptr [rbp+0x3ee]
        cmp r12d,2
        jbe stock_smoke
        cmp byte ptr [r15+0x616],13
        jne stock_smoke
        {select}
        mov r12d,2
    stock_smoke:
        jmp {base + 0x3F4CDBF:#x}
    """)
    return routes


# Inside the bucket side plates, lip to heel to the upper rim. Physical
# coordinates exclude the 200 mm mesh bind offset. Keep the game's 22 points.
INNER_YZ = (
    (.070, 3.710), (.070, 3.800), (.070, 3.900), (.070, 4.000),
    (.070, 4.100), (.070, 4.200), (.070, 4.270), (.070, 4.314),
    (.078, 4.359), (.090, 4.394), (.107, 4.421), (.131, 4.449),
    (.156, 4.475), (.186, 4.498), (.216, 4.515), (.246, 4.528),
    (.276, 4.535), (.306, 4.538), (.366, 4.531), (.426, 4.505),
    (.481, 4.455), (.521, 4.390),
)
INNER_YZ = tuple(rotate_bucket(*point) for point in INNER_YZ)
CONTENTS = 0x47F29F0
# Saved caller registers for mesh creation, refresh and both surface queries.
LOAD_CALLERS = ((0x3FDC95A, 0x1C0), (0x3FDD9F4, 0x1C0),
                (0x4341469, 0x1A0), (0x4341C9C, 0x1A0))


def load_profile():
    # Undo the EX-20C fill frame. Preserve its orientation so the native
    # partial-fill clipper and soil surface still respond to bucket rotation.
    q, w = -.9199653864, .3919996619
    c, s = 1 - 2 * q * q, 2 * q * w
    def pair(y, z):
        y -= .9162 - .5571002364
        z -= 4.3342 - .4881922603
        return pack("<2f", c*y + s*z, c*z - s*y)

    return b"".join(pair(y, z) for y, z in INNER_YZ)


def install_contents(base, thunk, patch, rel, match_numbered):
    # Replace only the completed profile of an ordinary 50G bucket. Keep
    # the allocation, capacity, load simulation and stock attachments intact.
    profile = load_profile()
    original = bytes.fromhex("48890e48894608")
    calls = "\n".join(f"""
        lea r10, [{base + caller:#x}]
        cmp [rbp+0x1d8], r10
        jne skip_{caller}
        mov r9, [rbp+{offset:#x}]
        jmp check_record
    skip_{caller}:
    """ for caller, offset in LOAD_CALLERS)
    select = match_numbered("r9", 8, 0x10, b"runtime-spawn-", b"-johndeere50g",
                            "load_digits", "stock")
    return hook(thunk, patch, rel, CONTENTS, original, f"""
        mov [rsi], rcx
        mov [rsi+8], rax
        cmp bl, 13
        jne stock
        test dil, dil
        jnz stock
        cmp qword ptr [rsi+0x50], 22
        jne stock
        {calls}
        jmp stock
    check_record:
        test r9,r9
        jz stock
        cmp byte ptr [r9+0x616],13
        jne stock
        {select}
        mov r11,[rsi+0x48]
        test r11,r11
        jz stock
        {float_store(0x58, .420, "rsi")}
        lea r10,[rip+inside]
        xor ecx,ecx
    copy_pair:
        mov rax,[r10+rcx*8]
        mov [r11+rcx*8],rax
        inc ecx
        cmp ecx,22
        jb copy_pair
    stock:
        jmp {base + CONTENTS + len(original):#x}
    inside:
        .byte {",".join(map(str, profile))}
    """)
