"""Choose the Scania's axle, tyre and chassis contacts in the vehicle solvers."""

from struct import pack, pack_into, unpack_from


STOCK_AXLES = 0xB3C4060
STOCK_TYRES = 0xB3C4070
STOCK_CHASSIS = 0xB3C4160
AXLES = (2.10, -1.05, -2.40)
STOCK_Z = (2.684, -2.860, -4.196)
CHASSIS_REAR_Z = (
    (6, -4.55, -2.92),   # Lower rear frame rails.
    (12, -4.60, -3.176), # Rear crossbeam corners.
)
CONTACT_HELPER = 0x7971400
CONTACT_HELPER_CALLERS = ((0x74207E7, "rdi"), (0x7469E71, "r13"))
CONTACT_PROFILE_MARKER = 0x53C4A01EA825107B


def install(base, read, embed, thunk, patch, rel, match_numbered, *, wheel_half_track, plate_z):
    if read(STOCK_AXLES, 12) != pack('<3f', *STOCK_Z):
        raise ValueError("The stock TT-64 axle table changed.")
    tyres = bytearray(read(STOCK_TYRES, 240))
    for index in range(10):
        axle, _, x, z, _, _ = unpack_from("<IIffII", tyres, index * 24)
        if axle > 2 or abs(z - STOCK_Z[axle]) > 1e-5:
            raise ValueError("The stock TT-64 contact table changed.")
        lateral = wheel_half_track if abs(x) >= 1.0 else wheel_half_track - 0.347
        pack_into("<2f", tyres, index * 24 + 8, lateral if x > 0 else -lateral, AXLES[axle])

    axle_table = embed(pack("<3f", *AXLES))
    tyre_table = embed(tyres)
    chassis = bytearray(read(STOCK_CHASSIS, 14 * 12))
    for first, stock_z, scania_z in CHASSIS_REAR_Z:
        for index in (first, first + 1):
            offset = index * 12 + 8
            if chassis[offset:offset+4] != pack("<f", stock_z):
                raise ValueError("The stock TT-64 chassis contact table changed.")
            pack_into("<f", chassis, offset, scania_z)
    refs = {"scania_axles": axle_table, "scania_tyres": tyre_table,
            "scania_chassis": embed(chassis), "stock_axles": STOCK_AXLES,
            "stock_tyres": STOCK_TYRES, "stock_chassis": STOCK_CHASSIS}
    force_refs = {**refs, "scania_tow": embed(pack("<f", plate_z)), "stock_tow": 0xB265B40,
                  "stock_support_parameters": 0xB3C4208}
    sites = (
        # Active machine's movement solver. R13 is the checked machine record.
        (0x746A946, "4c8d0d1397f5034c8d151c97f50341be0a000000488d35ff97f503"
                    "bb0e000000488d3d9b98f503b80300000041bb01000000f3440f103dbfb1df03",
         "r13", "", "r9", "r10", "rsi", "r14d", "xmm15", """
            mov ebx, 14
            lea rdi, [rip+stock_support_parameters]
            mov eax, 3
            mov r11d, 1
        """),
        # Winch vehicle solver. RDI is the world and RSI the active slot.
        (0x7566131, "4c8d0528dfe5034c8d0d31dfe50341bf0a0000004c8d1514e0e503"
                    "41bb0e0000004c8d35afe0e503b803000000f30f100ddaf9cf03",
         "r8", """
            test rdi, rdi
            jz stock
            cmp rsi, [rdi+0x2e58]
            jae stock
            mov r8, [rdi+0x2e50]
            test r8, r8
            jz stock
            imul r9, rsi, 0x620
            add r8, r9
        """, "r8", "r9", "r10", "r15d", "xmm1", """
            mov r11d, 14
            lea r14, [rip+stock_support_parameters]
            mov eax, 3
        """),
    )
    result = {}
    for site, signature, record, setup, axle_reg, tyre_reg, chassis_reg, count_reg, tow_reg, native in sites:
        original = bytes.fromhex(signature)
        select = match_numbered(record, 8, 0x10, b"runtime-spawn-", b"-scania-xt-6x4",
                                "scan_digits", "stock")
        code = f"""
            {setup}
            cmp byte ptr [{record}+0x616], 18
            jne stock
            {select}
            lea {axle_reg}, [rip+scania_axles]
            lea {tyre_reg}, [rip+scania_tyres]
            lea {chassis_reg}, [rip+scania_chassis]
            lea rax, [rip+scania_tow]
            jmp resume
        stock:
            lea {axle_reg}, [rip+stock_axles]
            lea {tyre_reg}, [rip+stock_tyres]
            lea {chassis_reg}, [rip+stock_chassis]
            lea rax, [rip+stock_tow]
        resume:
            movss {tow_reg}, [rax]
            mov {count_reg}, 10
            {native}
            jmp {base+site+len(original):#x}
        """
        entry = thunk(code, hook_inside=site, refs=force_refs)
        patch(site, original, rel(b"\xe9", site, entry).ljust(len(original), b"\x90"))
        result[f"scania-contact-tables-{site:x}"] = entry

    # The world surface pass checks the whole fleet before the movement solver.
    # The dispatch stores the current machine record at [RBP+0x6b30].
    site = 0x73F537E
    original = bytes.fromhex("4c8d3ddbedfc034c8d35e4ecfc03")
    select = match_numbered("r8", 8, 0x10, b"runtime-spawn-", b"-scania-xt-6x4",
                            "scan_digits", "stock")
    entry = thunk(f"""
        mov r8, [rbp+0x6b30]
        cmp byte ptr [r8+0x616], 18
        jne stock
        {select}
        lea r15, [rip+scania_chassis]
        lea r14, [rip+scania_tyres]
        jmp {base+site+len(original):#x}
    stock:
        lea r15, [rip+stock_chassis]
        lea r14, [rip+stock_tyres]
        jmp {base+site+len(original):#x}
    """, hook_inside=site, refs={key: value for key, value in refs.items()
                                if not key.endswith("_axles")})
    patch(site, original, rel(b"\xe9", site, entry).ljust(len(original), b"\x90"))
    result["scania-world-surface-contacts"] = entry

    # The shared contact helper is also called with the machine record already
    # resolved. Pass the profile from the caller, before the helper reuses
    # those registers. R10 is volatile and is not one of its arguments.
    for site, record in CONTACT_HELPER_CALLERS:
        select = match_numbered(record, 8, 0x10, b"runtime-spawn-", b"-scania-xt-6x4",
                                "scan_digits", "stock")
        entry = thunk(f"""
            cmp byte ptr [{record}+0x616], 18
            jne stock
            {select}
            movabs r10, {CONTACT_PROFILE_MARKER:#x}
            jmp {base+CONTACT_HELPER:#x}
        stock:
            xor r10d, r10d
            jmp {base+CONTACT_HELPER:#x}
        """)
        patch(site, rel(b"\xe8", site, CONTACT_HELPER), rel(b"\xe8", site, entry))
        result[f"scania-contact-caller-{site:x}"] = entry

    # This unused Windows x64 home slot belongs to the current call, so nested
    # or concurrent queries keep independent profiles.
    site = 0x797147E
    original = bytes.fromhex("0fb6c183c0f7")
    entry = thunk(f"""
        mov [rsp+0x3e0], r10
        movzx eax, cl
        add eax, -9
        jmp {base+site+len(original):#x}
    """, hook_inside=site)
    patch(site, original, rel(b"\xe9", site, entry).ljust(len(original), b"\x90"))
    result["scania-contact-helper-profile"] = entry

    site = 0x7972CB9
    original = bytes.fromhex("4c8d15a013a5034c8d1da913a50341bf0a000000488d358c14a503"
                             "bf0e000000488d1d2815a50341bc03000000f3440f1035512e8f03")
    entry = thunk(f"""
        movabs rax, {CONTACT_PROFILE_MARKER:#x}
        cmp [rsp+0x3e0], rax
        jne stock
        lea r10, [rip+scania_axles]
        lea r11, [rip+scania_tyres]
        lea rsi, [rip+scania_chassis]
        lea rax, [rip+scania_tow]
        jmp resume
    stock:
        lea r10, [rip+stock_axles]
        lea r11, [rip+stock_tyres]
        lea rsi, [rip+stock_chassis]
        lea rax, [rip+stock_tow]
    resume:
        movss xmm14, [rax]
        xor eax, eax
        mov r15d, 10
        mov edi, 14
        lea rbx, [rip+stock_support_parameters]
        mov r12d, 3
        jmp {base+site+len(original):#x}
    """, hook_inside=site, refs=force_refs)
    patch(site, original, rel(b"\xe9", site, entry).ljust(len(original), b"\x90"))
    result["scania-contact-helper-tables"] = entry
    # Solid tyre contacts and individual tyre queries use separate native
    # dispatches. They must share the same axle positions as the ground solver.
    for site, signature, record, target in (
        (0x7984681, "4c8d05e8f9a303", "rcx", "r8"),
        (0x7985087, "4c8d3de2efa303", "rdi", "r15"),
    ):
        original = bytes.fromhex(signature)
        select = match_numbered(record, 8, 0x10, b"runtime-spawn-", b"-scania-xt-6x4",
                                "scan_digits", "stock")
        entry = thunk(f"""
            cmp byte ptr [{record}+0x616], 18
            jne stock
            {select}
            lea {target}, [rip+scania_tyres]
            jmp {base+site+len(original):#x}
        stock:
            lea {target}, [rip+stock_tyres]
            jmp {base+site+len(original):#x}
        """, hook_inside=site, refs={"scania_tyres":tyre_table,"stock_tyres":STOCK_TYRES})
        patch(site, original, rel(b"\xe9", site, entry).ljust(len(original), b"\x90"))
        result[f"scania-solid-tyres-{site:x}"] = entry
    return result
