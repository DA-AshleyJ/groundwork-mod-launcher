"""Port the instance-scoped MAN lighting fixtures and flash timing to Steam 0.1.4.10."""
import fw30x

import re

from runtime.man_light_routing import LAMP_RECORD, patch_man_led_strobes, private_lamp_records

FIXTURE_NATIVE = 0x4757CB0
SELECTOR = 0x4757CC0
SELECTOR_STOCK = bytes.fromhex("b8080000004885c9")
SELECTOR_RETURN = 0x4757DAB
CACHE = 0x47646DB
CURRENT = ((0x476E6D9, "mov r10, qword ptr [rbp+0x730]", "rsi"),
           (0x46FB333, "mov r10, r14", "r12"))
CONTROL_DISPATCH = 0x4B4090D
CONTROL_STOCK = bytes.fromhex("44888507080000")
CONTROL_FIXTURES = (0x4B40E62, 0x4B41010, 0x4B41638, 0x4B4287B, 0x4B431AB, 0x4B43D52)
STROBE_GATE = 0x4768754
STROBE_STOCK = bytes.fromhex("0f57c0f30fc2c301")
SELECTED_MAN_CONTROL_FLAG = 0x806
NATIVE_LIGHT_TAG = 0xFF
_RENDER_REBASE = 0x242C0
_OLD_RENDER_BASE = 0x14473F3A0
_OLD_RENDER_END = 0x14474B000


def install(base, ron_layout, model_key, identity, embed, thunk, patch, rel, compare, match,
            *, volvo=None, ec530el=None, ec950el=None, crawler_lamps=None, jd50g=None, scania=None, ewr=None, q52=None,
            match_numbered=None):
    fixtures = None
    volvo_fixtures = None
    numbered_lights = []
    man_lookup = man_cache = ""
    refs = {}
    if ron_layout is not None:
        data = private_lamp_records(ron_layout)
        fixtures = embed(data)
        refs["man_fixtures"] = fixtures
        man_lookup = f"""
            cmp r8b, {NATIVE_LIGHT_TAG}
            jne next_fixture
            lea rax, [rip+man_fixtures]
            mov edx, {len(data)//LAMP_RECORD.size}
            jmp {base+SELECTOR_RETURN}
        next_fixture:
        """
        man_cache = f"""
            cmp r8b, 9
            jne next_cache
            cmp r15, {len(model_key)}
            jne stock
            mov r10, qword ptr [rbp+0x7f0]
            test r10, r10
            jz stock
            {compare("r10", model_key, "stock")}
            mov r8d, {NATIVE_LIGHT_TAG}
            jmp stock
        next_cache:
        """
    if volvo is not None:
        from volvo_lights_01410 import TAG
        volvo_key, volvo_records = volvo
        volvo_fixtures = embed(volvo_records)
        numbered_lights.append(("volvo", 15, TAG, volvo_key, b"-volvo-l120h", volvo_records, volvo_fixtures))
    ec530el_fixtures = None
    if ec530el is not None:
        key, records = ec530el
        ec530el_fixtures = embed(records)
        numbered_lights.append(("ec530el", 25, 0xFD, key, b"-volvo-ec530el", records, ec530el_fixtures))
    ec950el_fixtures = None
    if ec950el is not None:
        key, records = ec950el
        ec950el_fixtures = embed(records)
        numbered_lights.append(("ec950el", 25, 0xFC, key, b"-volvo-ec950el", records, ec950el_fixtures))
    for slug, tag in ((fw30x.ID, 0xF7), (fw30x.LARGE, 0xF6)):
        if slug in (crawler_lamps or {}):
            key, records = crawler_lamps[slug]
            numbered_lights.append((fw30x.MODELS[slug], 25, tag, key,
                                    ("-" + slug).encode("ascii"), records, embed(records)))

    jd50g_fixtures = None
    if jd50g is not None:
        key, records = jd50g
        jd50g_fixtures = embed(records)
        numbered_lights.append(("jd50g", 13, 0xFB, key, b"-johndeere50g", records, jd50g_fixtures))

    if scania is not None:
        key, records, address = scania
        numbered_lights.append(("scania", 18, 0xFA, key, b"-scania-xt-6x4", records, address))

    if ewr is not None:
        key, records, address = ewr
        numbered_lights.append(("ewr", 0, 0xF9, key, b"-volvo-ewr130e", records, address))

    if q52 is not None:
        key, records, address = q52
        numbered_lights.append(("q52", 29, 0xF8, key, b"-dunfell-q52", records, address))

    extra_lookup, extra_cache = [], []
    for name, kind, tag, key, _, records, address in numbered_lights:
        label = f"{name}_fixtures"
        refs[label] = address
        extra_lookup.append(f"""
            cmp r8b, {tag}
            jne next_fixture_{name}
            lea rax, [rip+{label}]
            mov edx, {len(records)//LAMP_RECORD.size}
            jmp {base+SELECTOR_RETURN}
        next_fixture_{name}:
        """)
        extra_cache.append(f"""
            cmp r8b, {kind}
            jne next_cache_{name}
            cmp r15, {len(key)}
            jne next_cache_{name}
            mov r10, qword ptr [rbp+0x7f0]
            test r10, r10
            jz next_cache_{name}
            {compare('r10', key, f'next_cache_{name}')}
            mov r8d, {tag}
            jmp stock
        next_cache_{name}:
        """)

    def supported_kinds(fallback):
        kinds = ([9] if fixtures is not None else []) + [row[1] for row in numbered_lights]
        return ("".join(f"cmp r8b,{kind}\nje supported\n" for kind in kinds)
                + f"jmp {fallback}\nsupported:")

    def select_identity(fallback, assign):
        tail = []
        # match_numbered advances r10. Each candidate sharing a kind needs the original record.
        for name, kind, tag, _, slug, _, _ in numbered_lights:
            trial = match_numbered("r10", 8, 0x10, b"runtime-spawn-", slug,
                                   f"{name}_id_digit", f"miss_machine_{name}")
            tail.append(f"""
                cmp r8b,{kind}
                jne next_machine_{name}
                push r10
                {trial}
                pop r10
                {assign(tag)}
                jmp {fallback}
            miss_machine_{name}:
                pop r10
            next_machine_{name}:
            """)
        man_identity = f"""
            cmp r8b, 9
            jne next_man_identity
            {match("r10", 8, 0x10, "r11", identity, fallback)}
            {assign(NATIVE_LIGHT_TAG)}
            jmp {fallback}
        next_man_identity:
        """ if fixtures is not None else ""
        return man_identity + "".join(tail)

    def jump(site, original, target):
        patch(site, original, rel(b"\xe9", site, target).ljust(len(original), b"\x90"))

    def redirect(site, target):
        patch(site, rel(b"\xe8", site, FIXTURE_NATIVE), rel(b"\xe8", site, target))

    def first_lookup(compiler):
        return compiler(f"""
            {man_lookup}
            {''.join(extra_lookup)}
            stock:
            mov eax, 8
            test rcx, rcx
            jmp {base+SELECTOR+len(SELECTOR_STOCK)}
        """, hook_inside=SELECTOR, refs=refs)

    jump(SELECTOR, SELECTOR_STOCK, first_lookup(thunk))
    cache = thunk(f"""
        {man_cache}
        {''.join(extra_cache)}
        stock:
        jmp {base+FIXTURE_NATIVE}
    """)
    redirect(CACHE, cache)

    for site, load_world, index in CURRENT:
        current = thunk(f"""
            {supported_kinds("stock")}
            {load_world}
            test r10, r10
            jz stock
            cmp {index}, qword ptr [r10+0x2e58]
            jae stock
            imul r11, {index}, 0x620
            mov r10, qword ptr [r10+0x2e50]
            test r10, r10
            jz stock
            add r10, r11
            {select_identity("stock", lambda tag: f"mov r8d, {tag}")}
            stock:
            jmp {base+FIXTURE_NATIVE}
        """)
        redirect(site, current)

    def remember(tag):
        return f"mov byte ptr [rbp+{SELECTED_MAN_CONTROL_FLAG}], {tag}"

    capture = thunk(f"""
        mov byte ptr [rbp+0x807], r8b
        mov byte ptr [rbp+{SELECTED_MAN_CONTROL_FLAG}], 0
        {supported_kinds("done")}
        mov r10, qword ptr [r13+0x2e50]
        test r10, r10
        jz done
        add r10, rdx
        {select_identity("done", remember)}
        done:
        test rdi, rdi
        jmp {base+CONTROL_DISPATCH+len(CONTROL_STOCK)}
    """, hook_inside=CONTROL_DISPATCH)
    jump(CONTROL_DISPATCH, CONTROL_STOCK, capture)
    control = thunk(f"""
        cmp byte ptr [rbp+{SELECTED_MAN_CONTROL_FLAG}], 0
        je stock
        movzx r8d, byte ptr [rbp+{SELECTED_MAN_CONTROL_FLAG}]
        stock:
        jmp {base+FIXTURE_NATIVE}
    """)
    for site in CONTROL_FIXTURES:
        redirect(site, control)

    def relocate(source):
        def convert(match):
            text = match[0]
            value = int(text, 16 if text.startswith("0x") else 10)
            return str(base + (value - 0x140000000) + _RENDER_REBASE) if (
                _OLD_RENDER_BASE <= value < _OLD_RENDER_END) else text

        return re.sub(r"\b(?:0x[0-9a-fA-F]+|[0-9]+)\b", convert, source)

    def translated(va):
        return va - 0x140000000 + _RENDER_REBASE

    if fixtures is not None:
        patch_man_led_strobes(
            lambda site, original, target: jump(translated(site), original, target),
            lambda source, site: thunk(relocate(source), hook_inside=translated(site)),
        )
    return fixtures, volvo_fixtures, ec530el_fixtures, ec950el_fixtures, jd50g_fixtures
