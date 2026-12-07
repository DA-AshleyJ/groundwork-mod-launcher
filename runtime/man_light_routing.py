"""Select the dealer MAN's lamp layout in the native beacon and work-light paths."""

import re
from struct import Struct, pack, unpack


FIXTURES = 0x1447339f0
MAN_KEY = b"hooklift-probe-truck"
CUSTOM_KIND = 0xff
CONTROL_FLAG = 0x806
LAMP_RECORD = Struct("<Q9f4B")
LAMP_KINDS = {"Headlight": 0, "WorkLight": 1, "RearLight": 2, "Beacon": 3}
LED_FIRST = 0x4D414E05
GRILLE_CELLS = 6
GRILLE_CELL_PITCH_M = 0.021
GRILLE_CELL_DEPTH_M = (0.001, 0.0004, -0.0002, -0.0009, -0.0017, -0.0025)
GRILLE_OPTIC_RISE_M = 0.005
# The centre of the rendered beacon glow is above its light origin.
GRILLE_GLOW_CENTRE_M = -0.018
LED_RIGHT_FIRST = LED_FIRST + 1 + GRILLE_CELLS
LED_COUNT = 2 * (1 + GRILLE_CELLS)
FLASH_TICKS_PER_SECOND = 16


def private_lamp_records(layout):
    """Encode the packaged MAN fixtures for the native light renderer."""
    start = layout.index(b'    "' + MAN_KEY + b'": [')
    end = layout.index(b"    ],", start)
    text = layout[start:end].decode("ascii")
    records = []
    warning_records = {}
    entries = re.finditer(r"^        \(\s*\n(.*?)^        \),", text, re.MULTILINE | re.DOTALL)
    for index, record in enumerate(entries, start=1):
        fields = dict(re.findall(r"^[ \t]*(\w+):[ \t]*(.*),[ \t]*\r?$", record[1], re.MULTILINE))
        identity = int(fields["id"])
        kind = LAMP_KINDS[fields["kind"]]
        if identity != index or fields["mount"] != "Chassis" or fields["operation"] != "On":
            raise ValueError("Unexpected MAN light fixture layout")
        if fields["hide_fixture"] not in {"true", "false"}:
            raise ValueError("Invalid MAN light fixture visibility")
        position = [float(component) for component in fields["position_m"].strip("()").split(",")]
        rotation = [float(component) for component in fields["rotation_degrees"].strip("()").split(",")]
        photometry = [float(fields[name]) for name in ("intensity_lm", "range_m", "beam_degrees")]
        if kind != LAMP_KINDS["Beacon"]:
            records.append(LAMP_RECORD.pack(identity, *position, *rotation, *photometry,
                                            0, kind, 0, fields["hide_fixture"] == "true"))
            continue
        # The package orders the roof pair before the grille pair. Assign
        # each grille module the phase of the roof beacon on the same side.
        x, y, z = position
        roof_id = LED_FIRST if x > 0 else LED_RIGHT_FIRST
        if identity in (7, 8) and 1.4 < y < 1.6:
            direction = 1 if x > 0 else -1
            for cell, depth in enumerate(GRILLE_CELL_DEPTH_M):
                offset = direction * (cell - (GRILLE_CELLS - 1) / 2) * GRILLE_CELL_PITCH_M
                led = roof_id + 1 + cell
                # Match the curved lens and centre the small native optic,
                # whose mesh rises from its fixture anchor.
                warning_records[led] = LAMP_RECORD.pack(led, x + offset, y - GRILLE_OPTIC_RISE_M, z + depth, *rotation,
                                                       110.0, 4.0, 60.0, 0, kind, 0, False)
        elif identity in (5, 6) and y > 3.0:
            warning_records[roof_id] = LAMP_RECORD.pack(roof_id, *position, *rotation,
                                                       2000.0, *photometry[1:], 0, kind, 0, False)
        else:
            raise ValueError("Unexpected MAN warning LED order")
    warning_ids = list(range(LED_FIRST, LED_FIRST + LED_COUNT))
    if len(records) != 7 or sorted(warning_records) != warning_ids:
        raise ValueError("Expected both MAN roof beacons and two six-cell grille flashers")
    return b"".join(records + [warning_records[led] for led in warning_ids])


def patch_man_led_strobes(jump, stub):
    # The render pass copies each fixture to its stack. Its intensity feeds
    # the lens glow and the scene light, and the pass reads it each frame.
    def led_check(stock):
        return f"""
            cmp byte ptr [rbp + 0x2cd], 3
            jne {stock}
            cmp qword ptr [rbp + 0x2a0], {LED_FIRST}
            jb {stock}
            cmp qword ptr [rbp + 0x2a0], {LED_FIRST + LED_COUNT}
            jae {stock}
        """

    def grille_check(stock):
        return f"""
            {led_check(stock)}
            cmp qword ptr [rbp + 0x2a0], {LED_FIRST}
            je {stock}
            cmp qword ptr [rbp + 0x2a0], {LED_RIGHT_FIRST}
            je {stock}
        """

    gate = 0x144744494
    ticks, = unpack("<I", pack("<f", FLASH_TICKS_PER_SECOND))
    waveform = stub(f"""
        {led_check("preserve")}
        mov rcx, qword ptr [rbp + 0x668]
        movss xmm0, dword ptr [rcx + 0x5c]
        mov ecx, {ticks}
        movd xmm1, ecx
        mulss xmm0, xmm1
        cvttss2si ecx, xmm0
        cmp qword ptr [rbp + 0x2a0], {LED_RIGHT_FIRST}
        jb phase
        xor ecx, {FLASH_TICKS_PER_SECOND // 2}
    phase:
        and ecx, {FLASH_TICKS_PER_SECOND - 1}
        cmp ecx, 2
        jb preserve
        sub ecx, 3
        cmp ecx, 2
        jb preserve
        xorps xmm3, xmm3
        xorps xmm11, xmm11
        mov dword ptr [rbp + 0x81c], 0
        mov dword ptr [rbp + 0x2c0], 0
    preserve:
        xorps xmm0, xmm0
        cmpltss xmm0, xmm3
        jmp {gate + 8}
    """, gate)
    jump(gate, bytes.fromhex("0f57c0f30fc2c301"), waveform)

    # Replace the stock roof-beacon spill offset. Centre the rendered
    # glow on the reflector, with depth supplied by the fixture table.
    emitter = 0x1447458A2
    glow_centre, = unpack("<I", pack("<f", GRILLE_GLOW_CENTRE_M))
    grille_emitter = stub(f"""
        {grille_check("stock")}
        movd xmm3, eax
        mov eax, {glow_centre}
        movd xmm1, eax
        movd eax, xmm3
    stock:
        xorps xmm3, xmm3
        movlhps xmm3, xmm1
        jmp {emitter + 6}
    """, emitter)
    jump(emitter, bytes.fromhex("0f57db0f16d9"), grille_emitter)

    # Set the optical scale where the renderer writes both the local and
    # global mesh transforms. It rebuilds the scale after fixture setup.
    transform = 0x1447469B0
    cell_scale = [unpack("<I", pack("<f", value))[0] for value in (0.11, 0.13, 0.08)]
    grille_cells = stub(f"""
        {grille_check("stock")}
        mov dword ptr [rbp + 0x310], {cell_scale[0]}
        mov dword ptr [rbp + 0x314], {cell_scale[1]}
        mov dword ptr [rbp + 0x318], {cell_scale[2]}
    stock:
        movsd xmm0, qword ptr [rbp + 0x310]
        movss xmm1, dword ptr [rbp + 0x318]
        jmp {transform + 16}
    """, transform)
    jump(transform, bytes.fromhex("f20f108510030000f30f108d18030000"), grille_cells)

    # Retain the amber light material and steady mounting direction. The
    # three native rotation paths serve the beam, lens and reflected light.
    beam = 0x1447445D4
    steady_beam = stub(f"""
        {led_check("stock")}
        xorps xmm15, xmm15
        jmp {beam + 13}
    stock:
        mov rcx, qword ptr [rbp + 0x668]
        movss xmm15, dword ptr [rcx + 0x5c]
        jmp {beam + 13}
    """, beam)
    jump(beam, bytes.fromhex("488b8d68060000f3440f10795c"), steady_beam)

    lens = 0x144745A63
    steady_lens = stub(f"""
        {led_check("stock")}
        jmp 0x144745cf2
    stock:
        cmp byte ptr [rbp + 0x7b8], 3
        jne 0x144745cf2
        jmp {lens + 13}
    """, lens)
    jump(lens, bytes.fromhex("80bdb8070000030f8582020000"), steady_lens)

    spill = 0x1447468D6
    steady_spill = stub(f"""
        {led_check("stock")}
        jmp 0x1447469b0
    stock:
        cmp al, 3
        jne 0x1447469b0
        jmp {spill + 8}
    """, spill)
    jump(spill, bytes.fromhex("3c030f85d2000000"), steady_spill)


def patch_man_lights(*, append, jump, stub, stub_with_refs, redirect_call, compare,
                     fixtures, models, spawn_id, native_kind):
    # Groundwork normalises its RON into a stock-only fixture map. Native
    # callers already consume a borrowed slice, so return our MAN slice on
    # the private selector ahead of that lookup.
    table = append(fixtures, alignment=8)
    selector = 0x144733a00
    lookup = stub_with_refs(f"""
        cmp r8b, {CUSTOM_KIND}
        jne stock
        lea rax, [rip + man_fixtures]
        mov edx, {len(fixtures) // LAMP_RECORD.size}
        jmp 0x144733aeb
    stock:
        mov eax, 8
        test rcx, rcx
        jmp 0x144733a08
    """, {"man_fixtures": table}, selector)
    jump(selector, bytes.fromhex("b8080000004885c9"), lookup)
    patch_man_led_strobes(jump, stub)

    def machine_check(record, failure):
        return f"""
            cmp qword ptr [{record} + 0x10], {len(spawn_id)}
            jne {failure}
            mov r11, qword ptr [{record} + 8]
            test r11, r11
            jz {failure}
            {compare("r11", spawn_id, failure)}
        """

    matches = "\n".join(f"""
        cmp r15, {len(model)}
        jne next_model_{index}
        {compare("r10", model, f"next_model_{index}")}
        mov r8d, {CUSTOM_KIND}
        jmp stock
    next_model_{index}:
    """ for index, model in enumerate(models))
    cache = stub(f"""
        cmp r8b, {native_kind}
        jne stock
        mov r10, qword ptr [rbp + 0x7f0]
        test r10, r10
        jz stock
        {matches}
    stock:
        jmp {FIXTURES}
    """)
    redirect_call(0x14474041b, FIXTURES, cache)
    for site, world, index in (
        (0x14474a419, "mov r10, qword ptr [rbp + 0x730]", "rsi"),
        (0x1446d6c73, "mov r10, r14", "r12"),
    ):
        current = stub(f"""
            cmp r8b, {native_kind}
            jne stock
            {world}
            test r10, r10
            jz stock
            cmp {index}, qword ptr [r10 + 0x2e50]
            jae stock
            imul r11, {index}, 0x620
            mov r10, qword ptr [r10 + 0x2e48]
            add r10, r11
            {machine_check("r10", "stock")}
            mov r8d, {CUSTOM_KIND}
        stock:
            jmp {FIXTURES}
        """)
        redirect_call(site, FIXTURES, current)

    # This byte is padding in the checked control-system frame. The adjacent
    # kind byte stays stock because other controls still read the real kind.
    dispatch = 0x144b0710d
    capture = stub(f"""
        mov byte ptr [rbp + 0x807], r8b
        mov byte ptr [rbp + {CONTROL_FLAG}], 0
        cmp r8b, {native_kind}
        jne done
        mov r10, qword ptr [r13 + 0x2e48]
        add r10, rdx
        {machine_check("r10", "done")}
        mov byte ptr [rbp + {CONTROL_FLAG}], 1
    done:
        test rdi, rdi
        jmp 0x144b07114
    """, dispatch)
    jump(dispatch, bytes.fromhex("44888507080000"), capture)
    control = stub(f"""
        cmp byte ptr [rbp + {CONTROL_FLAG}], 1
        jne stock
        mov r8d, {CUSTOM_KIND}
    stock:
        jmp {FIXTURES}
    """)
    for site in (0x144b07662, 0x144b07810, 0x144b07e38, 0x144b0907b,
                 0x144b099ab, 0x144b0a552):
        redirect_call(site, FIXTURES, control)
