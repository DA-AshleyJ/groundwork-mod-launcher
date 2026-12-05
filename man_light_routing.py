"""Select the dealer MAN's lamp layout in the native beacon and work-light paths."""

import re
from struct import Struct


FIXTURES = 0x1447339f0
MAN_KEY = b"hooklift-probe-truck"
CUSTOM_KIND = 0xff
CONTROL_FLAG = 0x806
LAMP_RECORD = Struct("<Q9f4B")
LAMP_KINDS = {"Headlight": 0, "WorkLight": 1, "RearLight": 2, "Beacon": 3}


def private_lamp_records(layout):
    """Encode the packaged MAN fixtures for the native light renderer."""
    start = layout.index(b'    "' + MAN_KEY + b'": [')
    end = layout.index(b"    ],", start)
    text = layout[start:end].decode("ascii")
    records = []
    beacons = 0
    for record in re.finditer(r"^        \(\s*\n(.*?)^        \),", text, re.MULTILINE | re.DOTALL):
        fields = dict(re.findall(r"^[ \t]*(\w+):[ \t]*(.*),[ \t]*\r?$", record[1], re.MULTILINE))
        identity = int(fields["id"])
        kind = LAMP_KINDS[fields["kind"]]
        if identity != len(records) + 1 or fields["mount"] != "Chassis" or fields["operation"] != "On":
            raise ValueError("Unexpected MAN light fixture layout")
        if fields["hide_fixture"] not in {"true", "false"}:
            raise ValueError("Invalid MAN light fixture visibility")
        position = [float(component) for component in fields["position_m"].strip("()").split(",")]
        rotation = [float(component) for component in fields["rotation_degrees"].strip("()").split(",")]
        photometry = [float(fields[name]) for name in ("intensity_lm", "range_m", "beam_degrees")]
        is_beacon = kind == LAMP_KINDS["Beacon"]
        beacons += is_beacon
        records.append(LAMP_RECORD.pack(identity, *position, *rotation, *photometry,
                                        0, kind, 0, fields["hide_fixture"] == "true" and not is_beacon))
    if len(records) != 11 or beacons != 4:
        raise ValueError("Expected all eleven MAN lights and four visible beacon emitters")
    return b"".join(records)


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
