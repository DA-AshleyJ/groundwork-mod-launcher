"""Fit the width of the contained payload to the EC950EL cutting bucket."""
import fw30x
from ec950_rig_01410 import hook, load_pair, machine_routes


def install(base, thunk, patch, rel, rigs):
    """Use the same wall clearance as the stock digging bucket."""
    site = 0x75debf6
    original = bytes.fromhex("f30f10057297c803")
    # Kind 25 only. RSI is the machine. The native code has calculated the
    # centre and fore/aft bounds from the sample contour, but loads a fixed
    # donor half-width here. Keep its 25 mm inset and downstream min clamp.
    def fitted(key, rig):
        half_width = rig["linkage_measurements"]["bucket_inside_width_m"] * .5 - .025
        return load_pair("xmm0", half_width, 0.)
    return hook(thunk, patch, rel, site, original, f"""
        {machine_routes("rsi", rigs, fitted)}
        jmp resume
    stock:
        {load_pair("xmm0", .775329053401947, 0.)}
    resume:
        jmp {base + site + len(original):#x}
    """)


# Native fitted contents are a second mesh, independent of the clod
# instances. Measured inner surface of a3 in metres, cutting lip to heel.
# Keep the 19-point order expected by the native partial-fill clipper.
FW46X_INNER_YZ = (
    (1.896851, 4.733722),
    (1.799798, 4.568677),
    (1.691813, 4.389052),
    (1.583828, 4.209428),
    (1.456997, 3.998608),
    (1.330729, 3.798386),
    (1.251382, 3.687258),
    (1.146192, 3.604537),
    (1.039863, 3.544537),
    (0.926167, 3.522436),
    (0.794927, 3.523145),
    (0.678953, 3.546487),
    (0.548067, 3.612817),
    (0.271917, 3.886893),
    (0.161917, 4.081829),
    (0.153513, 4.394841),
    (0.13721, 4.647321),
    (0.317767, 4.898738),
    (0.766338, 4.958402),
)
FW30X_INNER_YZ = (
    (1.3445571973568504, 4.70892852925191),
    (1.3038810736060422, 4.591253850826138),
    (1.2543662713936605, 4.436774677388846),
    (1.1777951045261106, 4.204754196168887),
    (1.1006188486841562, 3.991013587167656),
    (1.0291922494752845, 3.795130432033134),
    (0.9796167677887964, 3.6944651643359157),
    (0.9067972762406243, 3.614501472195885),
    (0.8354296515720402, 3.556329145491823),
    (0.8015318023990275, 3.5403483574810997),
    (0.7021990856898963, 3.514136872742851),
    (0.625383254951659, 3.511049497483105),
    (0.4743546009027157, 3.571277558021068),
    (-0.0476788427172235, 3.9489945284887797),
    (-0.06281241339952981, 3.995603950373241),
    (-0.06463054441607455, 4.241971068210842),
    (-0.07250133772138476, 4.479620475097847),
    (-0.01772055586538282, 4.535250420534141),
    (0.22501356501593162, 4.60571185838475),
)
INNER_YZ = (
    (3.44, 5.87), (3.20, 5.53), (2.97, 5.23), (2.82, 4.93),
    (2.62, 4.69), (2.38, 4.46), (2.23, 4.35), (2.07, 4.25),
    (1.86, 4.19), (1.65, 4.18), (1.46, 4.22), (1.30, 4.28),
    (1.13, 4.39), (1.00, 4.57), (.96, 4.77), (.97, 5.42),
    (.96, 5.66), (.99, 6.01), (1.34, 6.22),
)

# Mesh creation and refresh, followed by the two surface queries.
PROFILE_SITES = (
    (0x3fdc95a, "448ba554050000", "mov r12d,[rbp+0x554]", "r14", "rbp+0x170"),
    (0x3fdd9f4, "8b8554050000", "mov eax,[rbp+0x554]", "r14", "rbp-0x40"),
    (0x434146a, "4c8ba5b0250000", "mov r12,[rbp+0x25b0]", "rdi", "rbp+0x970"),
    (0x4341c9d, "488bb578090000", "mov rsi,[rbp+0x978]", "rdi", "rbp+0x970"),
)


HALF_WIDTHS = {"volvo-ec950el": 1.113, fw30x.ID: .545, fw30x.LARGE: .785}
CONTOURS = {"volvo-ec950el": INNER_YZ, fw30x.ID: FW30X_INNER_YZ, fw30x.LARGE: FW46X_INNER_YZ}


def install_contents(base, thunk, patch, rel, rigs):
    from struct import pack
    data = []
    def contents(key, rig):
        tool = rig["pivots"]["tool"]
        profile = b"".join(pack("<2f", y-tool[1], z-tool[2]) for y, z in CONTOURS[key])
        label = "inside_" + str(len(data))
        data.append(label + ": .byte " + ",".join(map(str, profile)))
        width = int.from_bytes(pack("<f", HALF_WIDTHS[key]), "little")
        return f"lea rax,[rip+{label}]\nmov r11d,{width:#x}"

    branches = {}
    for site, signature, replay, machine, geometry in PROFILE_SITES:
        original = bytes.fromhex(signature)
        data.clear()
        mode = "cmp byte ptr [rbp+0x528],0\njne stock" if machine == "r14" else ""
        # Copy into the native vector. Its pointer and capacity must stay
        # intact because the game later frees it with its own allocator.
        branches[f"ec950el-soil-{site:x}"] = hook(thunk, patch, rel, site, original, f"""
            push rax
            push r10
            push r11
            {mode}
            cmp byte ptr [{machine}+0x616],25
            jne stock
            {machine_routes(machine, rigs, contents)}
            lea r10,[{geometry}]
            cmp qword ptr [r10+0x50],19
            jne stock
            cmp qword ptr [r10+0x48],0
            je stock
            mov dword ptr [r10+0x58],r11d
            push rsi
            push rdi
            push rcx
            mov rsi,rax
            mov rdi,[r10+0x48]
            mov ecx,19
            rep movsq
            pop rcx
            pop rdi
            pop rsi
        stock:
            pop r11
            pop r10
            pop rax
            {replay}
            jmp {base + site + len(original):#x}
            {chr(10).join(data)}
        """)
    return branches
