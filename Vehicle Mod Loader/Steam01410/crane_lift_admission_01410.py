"""Admit the exact authored Liebherr to five stock lifting rigging checks."""

from build_playthrough_models import match_numbered

BASE = 0x140000000
CRANE_KIND = 20

# Replay only the mask load. The following stock BT and branch keep their
# existing control flow, including every other machine's original eligibility.
LIFT_GATES = (
    (0x757F5FF, "b83fe0003b", "eax", 0x3B00E03F, "esi",
     "r13", "[r13+0x3178]"),
    (0x757F9FC, "41b83fe0003b", "r8d", 0x3B00E03F, "edx",
     "[rbp+0x3290]", "rcx"),
    (0x757FAD0, "ba3fe0003b", "edx", 0x3B00E03F, "eax",
     "r8", "rcx"),
    (0x7498D6B, "ba03e0002a", "edx", 0x2A00E003, "ecx",
     None, "rbx"),
    (0x7498DF0, "41b83fe0003b", "r8d", 0x3B00E03F, "ecx",
     "rsi", "rax"),
)


def install_lift_admission(machine, jump, *, cache_solver=None):
    refs = {} if cache_solver is None else {"lift_solver": cache_solver}
    require_solver = "" if cache_solver is None else """
        lea r11, [rip+lift_solver]
        cmp qword ptr [r11], 0
        je stock
    """
    identity = match_numbered("r9", 8, 0x10, b"runtime-spawn-", b"-liebherr-ltm1050",
                              "crane_lift_digits", "stock")
    restore = "pop r11; pop r10; pop r9; pop rax; popfq"
    for site, original, output, mask, kind, world, selection in LIFT_GATES:
        if world is None:
            find_record = f"mov r9, {selection}"
        else:
            find_record = f"""
                mov r10, {world}
                test r10, r10
                jz stock
                mov r11, {selection}
                cmp r11, qword ptr [r10+0x2e58]
                jae stock
                mov r9, qword ptr [r10+0x2e50]
                test r9, r9
                jz stock
                imul r11, r11, 0x620
                add r9, r11
            """
        resume = BASE + site + len(bytes.fromhex(original))
        route = machine(f"""
            pushfq
            push rax
            push r9
            push r10
            push r11
            cmp {kind}, {CRANE_KIND}
            jne stock
            {require_solver}
            {find_record}
            test r9, r9
            jz stock
            cmp byte ptr [r9+0x616], {CRANE_KIND}
            jne stock
            {identity}
            {restore}
            mov {output}, {mask | (1 << CRANE_KIND):#x}
            jmp {resume:#x}
        stock:
            {restore}
            mov {output}, {mask:#x}
            jmp {resume:#x}
        """, refs, site, extra_stack=(8, 40))
        jump(site, original, route)
