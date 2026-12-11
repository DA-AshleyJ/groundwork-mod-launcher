"""Expose the native Home and G lifting edges to the authored Liebherr."""

from build_playthrough_models import match_numbered

BASE = 0x140000000
CRANE_KIND = 20
STOCK_MASK = 0x3B00E03F

# Both native keyboard capture paths build the same initial two bindings.
# Stop after G for the crane so stock reel and grab controls are not added.
KEYBOARD_PATHS = (
    (0x4910B08, 0x4910B66, 0x491107C, 0x2ED8, "ecx", 0x2D80, 0x1490),
    (0x49268F3, 0x4926952, 0x4926EE7, 0x2B30, "r13d", 0x2938, 0x2978),
)


def install_lift_input(machine, jump, *, cache_solver):
    if cache_solver is None:
        return

    references = {"lift_solver": cache_solver}
    identity = match_numbered("r9", 8, 0x10, b"runtime-spawn-", b"-liebherr-ltm1050",
                              "lift_input_digits", "stock")
    restore = "pop r11; pop r10; pop r9; pop rax; popfq"

    for mask_site, reel_site, skip, world_slot, kind, kind_slot, binding in KEYBOARD_PATHS:
        guard = f"""
            pushfq
            push rax
            push r9
            push r10
            push r11
            cmp byte ptr [rbp+{kind_slot:#x}], {CRANE_KIND}
            jne stock
            lea r11, [rip+lift_solver]
            cmp qword ptr [r11], 0
            je stock
            mov r10, [rbp+{world_slot:#x}]
            test r10, r10
            jz stock
            cmp byte ptr [r10+0x100c], 0
            jne stock
            mov r11, [r10+0x3178]
            cmp r11, [r10+0x2e58]
            jae stock
            mov r9, [r10+0x2e50]
            test r9, r9
            jz stock
            imul r11, r11, 0x620
            add r9, r11
            cmp byte ptr [r9+0x616], {CRANE_KIND}
            jne stock
            {identity}
        """
        mask_route = machine(f"""
            {guard}
            cmp {kind}, {CRANE_KIND}
            jne stock
            {restore}
            mov eax, {STOCK_MASK | (1 << CRANE_KIND):#x}
            jmp {BASE + mask_site + 5:#x}
        stock:
            {restore}
            mov eax, {STOCK_MASK:#x}
            jmp {BASE + mask_site + 5:#x}
        """, references, mask_site, extra_stack=(8, 40))
        jump(mask_site, "b83fe0003b", mask_route)

        # Kind is volatile across the native registrar calls. The selected
        # fleet record is the same identity source at the continuation.
        reel_route = machine(f"""
            {guard}
            {restore}
            jmp {BASE + skip:#x}
        stock:
            {restore}
            mov dword ptr [rbp+{binding:#x}], 0x4f
            jmp {BASE + reel_site + 10:#x}
        """, references, reel_site, extra_stack=(8, 40))
        jump(reel_site, "c785" + binding.to_bytes(4, "little").hex() + "4f000000", reel_route)
