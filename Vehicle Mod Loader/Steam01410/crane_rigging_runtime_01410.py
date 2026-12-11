"""Connect the modelled Liebherr geometry to native Steam lifting."""

from crane_input_runtime_01410 import BASE, _RESTORE, _SAVE

SOLVER_TIP_SITE = 0x749907B
SOLVER_TIP_CALL = "e8906f4c00"
STOCK_LIFT_TIP = 0x7960010
STOCK_CARRIER_POSE = 0x784D450
DEPLOY_SITE = 0x75803FB
DEPLOY_CALL = "e8702c3500"
STOCK_DEPLOY_LINE = 0x78D3070
SELECTOR_HOOK_SITE = 0x78D1B9D
SELECTOR_HOOK_LOAD = "f2440f108a04130000f3440f10920c130000"
STOCK_ROPE_LIMIT = 0x992E8A8
PRESS_SITES = (
    (0x757F4B9, "4885c00f84ad070000", 0x2D, "mov rcx,r13", 0x757F524),
    (0x757F7AF, "4885c00f84b7040000", 0x2E, "mov rcx,[rbp+0x3290]", 0x757F824),
)
NO_NATIVE_PRESSES = 0x757FC6F

# Keep the stock maximum in the shared lifecycle helper. Override only the
# reel write and the attached-line clamps for the crane's current solver step.
# The last element selects which crane length export feeds each site: the
# rope span, or (for the direct-lift sling write) the calibrated sling span.
# In direct mode the native refresh recomputes the sling from lug geometry
# and never reads the rope span, so payout must be applied there instead.
LINE_SITES = (
    (0x78D526E, "f3440f11a6fc010000", "rsi", "xmm12", "movss [rsi+0x1fc],xmm12",
     "movss [rsi+0x1fc],xmm12", "length"),
    (0x78D5BC6, "f30f5d05da8c0502", "rdx", "xmm0", "minss xmm0,[r11]", "", "length"),
    (0x78D5CE5, "f30f100dbb8b0502", "rsi", "xmm1", "movss xmm1,[r11]", "", "length"),
    (0x78D5CF3, "f30f5d05ad8b0502", "rsi", "xmm0", "minss xmm0,[r11]", "", "length"),
    (0x78D5314, "f3440f11a638020000", "rsi", "xmm12", "movss [rsi+0x238],xmm12",
     "movss [rsi+0x238],xmm12", "sling"),
)


def install_lift_deploy(machine, jump, *, cache_tip, cache_length):
    # The stock deploy action has already admitted the machine in RDI and
    # is about to initialise its rope. RCX is RiggingState, RDX its anchor.
    route = machine(f"""
        pushfq
        sub rsp,0xe8
        {_SAVE}
        lea rax,[rip+crane_tip]
        mov rax,[rax]
        test rax,rax
        jz stock
        cmp rdi,[r13+0x2e58]
        jae stock
        mov rdx,[r13+0x2e50]
        test rdx,rdx
        jz stock
        imul r10,rdi,0x620
        add rdx,r10
        mov [rsp+0xd0],rdx
        mov rcx,r13
        lea r8,[rsp+0xc0]
        lea r9,[rip+carrier_pose]
        call rax
        test eax,eax
        jz stock
        lea rax,[rip+crane_length]
        mov rax,[rax]
        test rax,rax
        jz stock
        mov rcx,r13
        mov rdx,[rsp+0xd0]
        call rax
        xorps xmm1,xmm1
        ucomiss xmm0,xmm1
        jbe stock
        movss [rsp+0xd8],xmm0
        {_RESTORE}
        movss xmm0,[rsp+0xd8]
        movss [rcx+0x1fc],xmm0
        lea rdx,[rsp+0xc4]
        call {BASE + STOCK_DEPLOY_LINE:#x}
        lea rsp,[rsp+0xf0]
        jmp {BASE + DEPLOY_SITE + 5:#x}
    stock:
        {_RESTORE}
        add rsp,0xe8
        popfq
        call {BASE + STOCK_DEPLOY_LINE:#x}
        jmp {BASE + DEPLOY_SITE + 5:#x}
    """, {"crane_tip": cache_tip, "crane_length": cache_length, "carrier_pose": STOCK_CARRIER_POSE},
        DEPLOY_SITE, extra_stack=(8, 0xf0))
    jump(DEPLOY_SITE, DEPLOY_CALL, route)


def install_solver_tip(machine, jump, *, cache_tip):
    # RSI is the simulation snapshot. R15 is the live owner record validated
    # by the solver. The native tip resolver receives a temporary record copy
    # instead, which is replayed verbatim for other vehicles.
    route = machine(f"""
        pushfq
        sub rsp,0xc8
        {_SAVE}
        lea rax,[rip+crane_tip]
        mov rax,[rax]
        test rax,rax
        jz stock
        mov r8,rcx
        mov rcx,rsi
        mov rdx,r15
        lea r9,[rip+carrier_pose]
        call rax
        test eax,eax
        jz stock
        {_RESTORE}
        add rsp,0xc8
        popfq
        mov rax,rcx
        jmp {BASE + SOLVER_TIP_SITE + 5:#x}
    stock:
        {_RESTORE}
        add rsp,0xc8
        popfq
        call {BASE + STOCK_LIFT_TIP:#x}
        jmp {BASE + SOLVER_TIP_SITE + 5:#x}
    """, {"crane_tip": cache_tip, "carrier_pose": STOCK_CARRIER_POSE},
        SOLVER_TIP_SITE, extra_stack=(8, 0xd0))
    jump(SOLVER_TIP_SITE, SOLVER_TIP_CALL, route)


def install_hook_selector(machine, jump, *, cache_hook):
    # RDX is the world. Deliver the visible hook's load point to native target
    # selection. The native solver still owns its own rope-node state.
    route = machine(f"""
        pushfq
        sub rsp,0xd8
        {_SAVE}
        lea rax,[rip+crane_hook]
        mov rax,[rax]
        test rax,rax
        jz stock
        cmp byte ptr [rdx+0x100c],0
        jne stock
        cmp byte ptr [rdx+0x1464],1
        jne stock
        mov r10,[rdx+0x3178]
        cmp r10,[rdx+0x2e58]
        jae stock
        mov rcx,rdx
        mov rdx,[rdx+0x2e50]
        test rdx,rdx
        jz stock
        imul r10,r10,0x620
        add rdx,r10
        lea r8,[rsp+0xc0]
        lea r9,[rip+carrier_pose]
        call rax
        test eax,eax
        jz stock
        movsd xmm9,[rsp+0xc4]
        movss xmm10,[rsp+0xcc]
        jmp resume
    stock:
        mov rdx,[rsp+0x30]
        movsd xmm9,[rdx+0x1304]
        movss xmm10,[rdx+0x130c]
    resume:
        {_RESTORE}
        add rsp,0xd8
        popfq
        jmp {BASE + SELECTOR_HOOK_SITE + len(bytes.fromhex(SELECTOR_HOOK_LOAD)):#x}
    """, {"crane_hook": cache_hook, "carrier_pose": STOCK_CARRIER_POSE},
        SELECTOR_HOOK_SITE, extra_stack=(8, 0xe0))
    jump(SELECTOR_HOOK_SITE, SELECTOR_HOOK_LOAD, route)


def install_owned_line(machine, jump, *, cache_length, cache_sling):
    for site, original, state, result, replay, crane_write, kind in LINE_SITES:
        references = {"crane_length": cache_length if kind == "length" else cache_sling}
        stock_replay = replay
        if "[r11]" in replay:
            references["stock_limit"] = STOCK_ROPE_LIMIT
            stock_replay = f"lea r11,[rip+stock_limit]\n{replay}\nmov r11,[rsp+0x50]"
        route = machine(f"""
            pushfq
            sub rsp,0xd8
            {_SAVE}
            lea rax,[rip+crane_length]
            mov rax,[rax]
            test rax,rax
            jz stock
            mov rcx,{state}
            call rax
            xorps xmm1,xmm1
            ucomiss xmm0,xmm1
            jbe stock
            movss [rsp+0xc0],xmm0
            {_RESTORE}
            movss {result},[rsp+0xc0]
            add rsp,0xd8
            popfq
            {crane_write}
            jmp {BASE + site + len(bytes.fromhex(original)):#x}
        stock:
            {_RESTORE}
            {stock_replay}
            add rsp,0xd8
            popfq
            jmp {BASE + site + len(bytes.fromhex(original)):#x}
        """, references, site, extra_stack=(8, 0xe0))
        jump(site, original, route)


def install_lift_press(machine, jump, *, cache_pressed):
    for site, original, action, world, pressed in PRESS_SITES:
        already_deployed = ""
        hook = ""
        if action == 0x2D:
            # With an empty native input map stock skips both action queries.
            # A fresh press with the rope already out enters hook directly.
            already_deployed = "cmp eax,2\nje hook"
            hook = f"""
        hook:
            {_RESTORE}
            add rsp,0xc8
            popfq
            jmp {BASE + 0x757F824:#x}
            """
        route = machine(f"""
            pushfq
            sub rsp,0xc8
            {_SAVE}
            lea rax,[rip+crane_pressed]
            mov rax,[rax]
            test rax,rax
            jz stock
            {world}
            mov edx,{action}
            call rax
            {already_deployed}
            test eax,eax
            jz stock
            {_RESTORE}
            add rsp,0xc8
            popfq
            jmp {BASE + pressed:#x}
        {hook}
        stock:
            {_RESTORE}
            add rsp,0xc8
            popfq
            test rax,rax
            jz {BASE + NO_NATIVE_PRESSES:#x}
            jmp {BASE + site + len(bytes.fromhex(original)):#x}
        """, {"crane_pressed": cache_pressed}, site, extra_stack=(8, 0xd0))
        jump(site, original, route)
