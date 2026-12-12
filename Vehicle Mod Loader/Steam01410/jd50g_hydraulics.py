"""Use the EX-20C animated cylinders at the 50G's attachment points only."""

from struct import pack

from ec950_rig_01410 import float_store, hook, select_model

from Steam01410.jd50g_fit import MARKER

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
TOOTH_YZ = (0.005257, 3.473151)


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
    teeth = [segment(x, TOOTH_YZ, shell[0], .045594, .011) for x in centres]
    body = [segment(-.0729, a, b, .928166, .022) for a, b in zip(shell, shell[1:])]
    return b"".join(teeth + body)


def install(base, thunk, patch, rel, match_numbered):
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
    return routes
