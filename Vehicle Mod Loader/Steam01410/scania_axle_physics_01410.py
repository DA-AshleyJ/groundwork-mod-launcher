"""Choose the Scania's axle, tyre and chassis contacts in the vehicle solvers."""

from struct import pack, pack_into, unpack_from
from scania_wheel_binding_01410 import TYRE_RADIUS


STOCK_AXLES = 0xB3C4060
STOCK_TYRES = 0xB3C4070
STOCK_CHASSIS = 0xB3C4160
STOCK_BOXES = 0xB3C4208
STOCK_DRIVE = 0xB3C4260
DRIVE_SOLVER = 0x7989E70
DRIVE_CALLERS = ((0x7970DDD, "r13"), (0x7420DB7, "rdi"))
AXLES = (2.10, -1.05, -2.40)
# The game derives separate inner and outer angles from this centre lock,
# the front track and the mean tandem position. Keep the native input ramp
# and the TT-64's 10.88 degree limit above 12.5 m/s.
LOCK_DEGREES = 42.
FORWARD_MPS = 45 * .44704
SPEED_REDUCTION = 1 - 34. * (1 - .68) / LOCK_DEGREES
# Retain the game's 42/29/29 static load split on the shorter wheelbase.
# Leaving the stock longitudinal centre at -0.92 puts only 21% on the
# steering axle before any extra weight comes onto the fifth wheel.
CENTRE_Z = sum(z * fraction for z, fraction in zip(AXLES, (.42, .29, .29)))
REFERENCE_HEIGHT = 1.38
# Model-space limits (half width, bottom, top, rear, front). The solver
# samples the eight corners, with Y relative to the body reference height.
# TT-64's rear block used to reach -5.11, past the end of this frame.
BODY_BOXES = (
    (1.190, 1.085, 3.853, .753, 3.490),    # cab
    (1.160, .350, 1.085, .950, 3.510),      # steps and bumper
    (1.160, .640, 1.225, -3.200, .950),     # tandem and rails
)
STOCK_Z = (2.684, -2.860, -4.196)
CHASSIS_REAR_Z = (
    (6, -4.55, -2.92),   # Lower rear frame rails.
    (12, -4.60, -3.176), # Rear crossbeam corners.
)
CONTACT_HELPER = 0x7971400
CONTACT_HELPER_CALLERS = ((0x74207E7, "rdi"), (0x7469E71, "r13"))
CONTACT_PROFILE_MARKER = 0x53C4A01EA825107B


def articulation_boxes():
    """The hitch's overlap solver uses its own 22 detailed model-space boxes."""
    shapes = []
    def box(x, width, bottom, top, rear, front):
        shapes.append(pack("<10fI", x, (bottom+top)/2, (rear+front)/2,
                           width, (top-bottom)/2, (front-rear)/2, 0,0,0,1,0))
    # Cab, tapered roof, grille and bumper.
    box(0, 1.232, 1.085, 2.9, .753, 3.51)
    box(0, 1.19, 2.9, 3.5, .828, 3.27)
    box(0, 1.149, 3.5, 3.853, .96, 2.906)
    box(0, 1.244, .515, 1.085, 2.8, 3.40)
    box(0, 1.144, .638, 1.085, 3.40, 3.472)
    # Central frame. The fifth wheel itself is the hitch anchor, not an
    # obstacle to the kingpin above it.
    box(0, .48, .64, 1.065, -3.0, .95)
    box(0, .48, .56, 1.085, .95, 2.8)
    box(0, 1.20, .395, .857, -3.20, -3.0)
    for side in (-1,1):
        box(side*.96, .265, .456, 1.075, -.20, .74)
        box(side*.97, .268, .368, 1.085, .74, 1.52)
        box(side*1.062, .19, .46, 1.20, 1.52, 2.80)
        box(side*.8885, .34, .395, 1.195, -3.0, -1.80)
        box(side*.8885, .34, .395, 1.195, -1.80, -.40)
        box(side*.8885, .34, .558, .96, -.40, -.20)
    # One shield and one narrow pipe on the same side of the cab.
    # The stock pair obstructed the trailer even on the empty side.
    box(-.910, .087, 1.160, 2.851, .710, .867)
    box(-.912, .057, 2.851, 3.559, .681, .848)
    return b"".join(shapes)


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
    steering = pack("<6f",1,34,1.9,1.9,.68,.82)
    if (read(STOCK_DRIVE+0x180,24) != steering
            or read(0xB265AA0,16)+read(0xB265A90,8) != steering
            or read(0xB265AB0,16) != pack("<4f", REFERENCE_HEIGHT,-.92,1.9,1)
            or read(0xB265B20,16) != pack("<4f",14000,.57,.57,.57)
            or read(0xB3C4300,16) != pack("<4f",.42,.29,.29,0)):
        raise ValueError("The native TT-64 load or suspension profile changed.")
    boxes = b"".join(pack("<6fI", 0, (bottom+top)/2-REFERENCE_HEIGHT, (front+rear)/2,
                         width, (top-bottom)/2, (front-rear)/2, 0)
                     for width, bottom, top, rear, front in BODY_BOXES)
    profile = pack("<14f", REFERENCE_HEIGHT, CENTRE_Z, 1.9, 1, 14000, *([TYRE_RADIUS]*3),
                   1, LOCK_DEGREES, 1.9, 1.9, SPEED_REDUCTION, .82)
    force_refs = {**refs, "scania_tow": embed(pack("<f", plate_z)), "stock_tow": 0xB265B40,
                  "scania_boxes": embed(boxes), "stock_boxes": STOCK_BOXES,
                  "scania_profile": embed(profile)}
    sites = (
        # Active machine's movement solver. R13 is the checked machine record.
        (0x746A946, "4c8d0d1397f5034c8d151c97f50341be0a000000488d35ff97f503"
                    "bb0e000000488d3d9b98f503b80300000041bb01000000f3440f103dbfb1df03",
         "r13", "", "r9", "r10", "rsi", "r14d", "xmm15", "rdi", "xmm6", "xmm13", """
            mov ebx, 14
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
        """, "r8", "r9", "r10", "r15d", "xmm1", "r14", "xmm5", "xmm15", """
            mov r11d, 14
            mov eax, 3
        """),
    )
    result = {}
    # Keep the gearbox and torque curve. The native speed comparison runs
    # after the downhill allowance and any lower cruise target. Limit the
    # horizontal vector there, leaving vertical travel and reverse untouched.
    # RSI has already been reused, so read the solver's saved profile.
    site = 0x7980679
    original = bytes.fromhex("0f2ec17628")
    entry = thunk(f"""
        cmp byte ptr [rdi+0x3f9], 0
        js compare_speed
        mov rax, [rbp+0x1070]
        mov rax, [rax+0x60]
        lea r10, [rip+scania_axles]
        cmp rax, r10
        jne compare_speed
        lea rax, [rip+road_limit]
        minss xmm1, [rax]
        minss xmm7, [rax]
    compare_speed:
        ucomiss xmm0, xmm1
        jbe {base+0x79806a6:#x}
        jmp {base+site+5:#x}
    """, hook_inside=site, refs={"scania_axles": axle_table, "road_limit": embed(pack("<f", FORWARD_MPS))})
    patch(site, original, rel(b"\xe9",site,entry))
    result["scania-forward-limit"] = entry
    # Kind 18 normally takes a dedicated TT-64 branch, bypassing the generic
    # profile builders below. The active branch goes through 0x7970cf0, which
    # retains the caller's machine in R13. The fleet step calls directly.
    # Copy the already relocated profile into this call's own stack frame
    # so the stock gear pointers remain valid even with a rebased image.
    for offset, table, count in ((0x60, STOCK_AXLES, 3), (0x70, STOCK_TYRES, 10),
                                 (0x80, STOCK_CHASSIS, 14), (0x90, STOCK_BOXES, 3)):
        if read(STOCK_DRIVE+offset,16) != pack("<QQ",base+table,count):
            raise ValueError("The TT-64 dedicated driving profile changed.")
    if (read(0x7469C04,5) != rel(b"\xe8",0x7469C04,0x7970CF0)
            or read(0x7469B50,4) != bytes.fromhex("498d4d50")):
        raise ValueError("The TT-64 driving wrapper changed.")
    # Stack arguments through +0x80, then a 0x1c0-byte private profile.
    # Incoming RSP is 8 mod 16. UWOP_ALLOC_LARGE describes the 0x248 bytes.
    drive = thunk(f"""
        sub rsp, 0x248
        mov eax, 0x20
    arguments:
        mov r10, [rsp+rax+0x250]
        mov [rsp+rax], r10
        add eax, 8
        cmp eax, 0x88
        jb arguments
        xor eax, eax
    profile_copy:
        movups xmm4, [rcx+rax]
        movups [rsp+rax+0x88], xmm4
        add eax, 16
        cmp eax, 0x1c0
        jb profile_copy
        lea rcx, [rsp+0x88]
        lea r10, [rip+scania_axles]
        mov [rcx+0x60], r10
        lea r10, [rip+scania_tyres]
        mov [rcx+0x70], r10
        lea r10, [rip+scania_chassis]
        mov [rcx+0x80], r10
        lea r10, [rip+scania_boxes]
        mov [rcx+0x90], r10
        lea r10, [rip+scania_profile]
        movups xmm4, [r10]
        movups [rcx+0x170], xmm4
        movups xmm4, [r10+16]
        movups [rcx+0x100], xmm4
        movups xmm4, [r10+32]
        movups [rcx+0x180], xmm4
        mov r10, [r10+48]
        mov [rcx+0x190], r10
        mov dword ptr [rcx+0x198], {int.from_bytes(pack("<f",plate_z),"little")}
        call {base+DRIVE_SOLVER:#x}
        add rsp, 0x248
        ret
    """, unwind=bytes.fromhex("0107020007014900"),
        refs={key: value for key, value in force_refs.items()
              if key.startswith("scania_") and key != "scania_tow"})
    for site, record in DRIVE_CALLERS:
        select = match_numbered(record,8,0x10,b"runtime-spawn-",b"-scania-xt-6x4",
                                "scan_digits","stock")
        entry = thunk(f"""
            cmp byte ptr [{record}+0x616], 18
            jne stock
            {select}
            jmp {base+drive:#x}
        stock:
            jmp {base+DRIVE_SOLVER:#x}
        """)
        patch(site,rel(b"\xe8",site,DRIVE_SOLVER),rel(b"\xe8",site,entry))
        result[f"scania-driving-solver-{site:x}"] = entry
    for (site, signature, record, setup, axle_reg, tyre_reg, chassis_reg,
         count_reg, tow_reg, boxes_reg, centre_reg, radii_reg, native) in sites:
        original = bytes.fromhex(signature)
        select = match_numbered(record, 8, 0x10, b"runtime-spawn-", b"-scania-xt-6x4",
                                "scan_digits", "stock")
        steering_load = ("movups xmm5, [rax+32]\nmovsd xmm4, [rax+48]" if site == 0x746A946
                         else "movups xmm4, [rax+32]\nmov rax, [rax+48]\nmov [rbp+0x1480], rax")
        code = f"""
            {setup}
            cmp byte ptr [{record}+0x616], 18
            jne stock
            {select}
            lea {axle_reg}, [rip+scania_axles]
            lea {tyre_reg}, [rip+scania_tyres]
            lea {chassis_reg}, [rip+scania_chassis]
            lea {boxes_reg}, [rip+scania_boxes]
            lea rax, [rip+scania_profile]
            movups {centre_reg}, [rax]
            movups {radii_reg}, [rax+16]
            {steering_load}
            lea rax, [rip+scania_tow]
            jmp resume
        stock:
            lea {axle_reg}, [rip+stock_axles]
            lea {tyre_reg}, [rip+stock_tyres]
            lea {chassis_reg}, [rip+stock_chassis]
            lea {boxes_reg}, [rip+stock_boxes]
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
        mov dword ptr [rbp+0x6ae0], {int.from_bytes(pack("<f", TYRE_RADIUS),"little")}
        mov dword ptr [rbp+0x6be0], {int.from_bytes(pack("<f", TYRE_RADIUS),"little")}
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
        lea rbx, [rip+scania_boxes]
        lea rax, [rip+scania_profile]
        movups xmm5, [rax]
        movups xmm12, [rax+16]
        movups xmm4, [rax+32]
        movsd xmm2, [rax+48]
        lea rax, [rip+scania_tow]
        jmp resume
    stock:
        lea r10, [rip+stock_axles]
        lea r11, [rip+stock_tyres]
        lea rsi, [rip+stock_chassis]
        lea rbx, [rip+stock_boxes]
        lea rax, [rip+stock_tow]
    resume:
        movss xmm14, [rax]
        xor eax, eax
        mov r15d, 10
        mov edi, 14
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
    # The solid pass keeps a second radius in the (half width, radius)
    # vector. Select both from the same table identity as the axle layout.
    site = 0x79850A0
    original = bytes.fromhex("f3440f100d87e05002")
    if read(0x798507F,8) != bytes.fromhex("f20f1035b9f98d03"):
        raise ValueError("The TT-64 solid tyre dimensions changed.")
    entry = thunk(f"""
        lea r10, [rip+scania_tyres]
        cmp r15, r10
        jne stock
        movsd xmm6, [rip+dimensions]
    stock:
        movaps xmm9, xmm6
        psrldq xmm9, 4
        jmp {base+site+len(original):#x}
    dimensions:
        .byte {','.join(map(str,pack("<2f",.19,TYRE_RADIUS)))}
    """, hook_inside=site, refs={"scania_tyres":tyre_table})
    patch(site, original, rel(b"\xe9",site,entry).ljust(len(original), b"\x90"))
    result["scania-solid-radius"] = entry
    # The articulated collision pass (including the native 0x791b930
    # trailer helper) builds solids from the detailed table, independently
    # of the chassis support profile above. Preserve the native allocation
    # and byte count and override just this record's table pointer.
    site = 0x77D2F15
    original = bytes.fromhex("488b2cc8488d8c2450020000")
    detail = articulation_boxes()
    if read(0xB3D7EC8+18*8,8) != pack("<Q",len(detail)):
        raise ValueError("The native TT-64 solid count changed.")
    select = match_numbered("rdi",8,0x10,b"runtime-spawn-",b"-scania-xt-6x4",
                            "scan_digits","resume")
    entry = thunk(f"""
        mov rbp, [rax+rcx*8]
        cmp ebx,18
        jne resume
        {select}
        lea rbp, [rip+fitted]
    resume:
        lea rcx, [rsp+0x250]
        jmp {base+site+len(original):#x}
    """, hook_inside=site, refs={"fitted":embed(detail)})
    patch(site,original,rel(b"\xe9",site,entry).ljust(len(original),b"\x90"))
    result["scania-articulated-solids"] = entry
    return result
