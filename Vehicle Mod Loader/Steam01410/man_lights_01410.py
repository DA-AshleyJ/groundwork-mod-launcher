"""Port the instance-scoped MAN lighting fixtures and flash timing to Steam 0.1.4.10."""

import re

from man_light_routing import LAMP_RECORD, patch_man_led_strobes, private_lamp_records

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
            *, volvo=None, match_numbered=None):
    fixtures = None
    volvo_fixtures = None
    extra_lookup = extra_cache = ""
    man_lookup = man_cache = ""
    refs = {}
    supported_kinds = "cmp r8b, 9\njne {fallback}"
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
        refs["volvo_fixtures"] = volvo_fixtures
        supported_kinds = ("cmp r8b, 9\nje supported\ncmp r8b, 15\njne {fallback}\nsupported:"
                           if fixtures is not None else "cmp r8b, 15\njne {fallback}")
        extra_lookup = f"""
            cmp r8b, {TAG}
            jne stock
            lea rax, [rip+volvo_fixtures]
            mov edx, {len(volvo_records)//LAMP_RECORD.size}
            jmp {base+SELECTOR_RETURN}
        """
        extra_cache = f"""
            cmp r8b, 15
            jne stock
            cmp r15, {len(volvo_key)}
            jne stock
            mov r10, qword ptr [rbp+0x7f0]
            test r10, r10
            jz stock
            {compare('r10', volvo_key, 'stock')}
            mov r8d, {TAG}
        """

    def select_identity(fallback, assign):
        tail = ""
        if volvo is not None:
            trial = match_numbered("r10", 8, 0x10, b"runtime-spawn-", b"-volvo-l120h",
                                   "volvo_id_digit", fallback)
            tail = f"next_machine:\n{trial}\n{assign(TAG)}"
        man_identity = f"""
            cmp r8b, 9
            jne {"next_machine" if tail else fallback}
            {match("r10", 8, 0x10, "r11", identity, fallback)}
            {assign(NATIVE_LIGHT_TAG)}
            jmp {fallback}
        """ if fixtures is not None else ""
        return man_identity + tail

    def jump(site, original, target):
        patch(site, original, rel(b"\xe9", site, target).ljust(len(original), b"\x90"))

    def redirect(site, target):
        patch(site, rel(b"\xe8", site, FIXTURE_NATIVE), rel(b"\xe8", site, target))

    def first_lookup(compiler):
        return compiler(f"""
            {man_lookup}
            {extra_lookup}
            stock:
            mov eax, 8
            test rcx, rcx
            jmp {base+SELECTOR+len(SELECTOR_STOCK)}
        """, hook_inside=SELECTOR, refs=refs)

    jump(SELECTOR, SELECTOR_STOCK, first_lookup(thunk))
    cache = thunk(f"""
        {man_cache}
        {extra_cache}
        stock:
        jmp {base+FIXTURE_NATIVE}
    """)
    redirect(CACHE, cache)

    for site, load_world, index in CURRENT:
        current = thunk(f"""
            {supported_kinds.format(fallback="stock")}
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
        value = tag if volvo is not None else 1
        return f"mov byte ptr [rbp+{SELECTED_MAN_CONTROL_FLAG}], {value}"

    capture = thunk(f"""
        mov byte ptr [rbp+0x807], r8b
        mov byte ptr [rbp+{SELECTED_MAN_CONTROL_FLAG}], 0
        {supported_kinds.format(fallback="done")}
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
    known_control = (f"""
            cmp byte ptr [rbp+{SELECTED_MAN_CONTROL_FLAG}], 0
            je stock
            movzx r8d, byte ptr [rbp+{SELECTED_MAN_CONTROL_FLAG}]
        """ if volvo is not None else f"""
            cmp byte ptr [rbp+{SELECTED_MAN_CONTROL_FLAG}], 1
            jne stock
            mov r8d, {NATIVE_LIGHT_TAG}
        """)
    control = thunk(f"""
        {known_control}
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
    return fixtures, volvo_fixtures
