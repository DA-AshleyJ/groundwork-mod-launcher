"""Present crane-owned measurements alongside the native 0.1.4.10 simulation."""
from pto_equipment_runtime_01410 import BASE, WORLDFRAME

DLL = "GroundworkCranePanel.dll"
EXPORT = b"GroundworkCranePanelTick"
ROUTE_INPUT_EXPORT = b"GroundworkCraneRouteInput"
LUFF_EXPORT = b"GroundworkCraneReadLuff"
BIND_VISUALS_EXPORT = b"GroundworkCraneBindVisuals"
RENDER_VISUALS_EXPORT = b"GroundworkCraneRenderLiftVisuals"
OPERATOR_CYCLE_EXPORT = b"GroundworkCraneCycleOperatorCab"
OPERATOR_VIEW_EXPORT = b"GroundworkCraneReadOperatorView"
ORBIT_EXPORT = b"GroundworkCraneSuppressOrbit"
LIFT_TIP_EXPORT = b"GroundworkCraneReadLiftTip"
LIFT_HOOK_EXPORT = b"GroundworkCraneReadLiftHook"
LIFT_LENGTH_EXPORT = b"GroundworkCraneReadLiftLength"
LIFT_SOLVER_EXPORT = b"GroundworkCraneSolveLiftTip"
LIFT_OWNED_LENGTH_EXPORT = b"GroundworkCraneOwnedLiftLength"
LIFT_PRESSED_EXPORT = b"GroundworkCraneLiftPressed"
LIFT_OWNED_SLING_EXPORT = b"GroundworkCraneOwnedSlingLength"
READINGS_SIZE = 48
FUNCTION_OFFSET = 0
ROUTE_INPUT_OFFSET = 16
LUFF_OFFSET = 24
READINGS_OFFSET = 32
BIND_VISUALS_OFFSET = READINGS_OFFSET + READINGS_SIZE
RENDER_VISUALS_OFFSET = BIND_VISUALS_OFFSET + 8
OPERATOR_CYCLE_OFFSET = RENDER_VISUALS_OFFSET + 8
OPERATOR_VIEW_OFFSET = OPERATOR_CYCLE_OFFSET + 8
ORBIT_OFFSET = OPERATOR_VIEW_OFFSET + 8
LIFT_TIP_OFFSET = ORBIT_OFFSET + 8
LIFT_HOOK_OFFSET = LIFT_TIP_OFFSET + 8
LIFT_LENGTH_OFFSET = LIFT_HOOK_OFFSET + 8
LIFT_SOLVER_OFFSET = LIFT_LENGTH_OFFSET + 8
LIFT_OWNED_LENGTH_OFFSET = LIFT_SOLVER_OFFSET + 8
LIFT_PRESSED_OFFSET = LIFT_OWNED_LENGTH_OFFSET + 8
LIFT_OWNED_SLING_OFFSET = LIFT_PRESSED_OFFSET + 8
STATE_SIZE = LIFT_OWNED_SLING_OFFSET + 8
OPTIONAL_EXPORTS = (
    ("route_input_name", ROUTE_INPUT_EXPORT, ROUTE_INPUT_OFFSET),
    ("luff_name", LUFF_EXPORT, LUFF_OFFSET),
    ("bind_visuals_name", BIND_VISUALS_EXPORT, BIND_VISUALS_OFFSET),
    ("render_visuals_name", RENDER_VISUALS_EXPORT, RENDER_VISUALS_OFFSET),
    ("operator_cycle_name", OPERATOR_CYCLE_EXPORT, OPERATOR_CYCLE_OFFSET),
    ("operator_view_name", OPERATOR_VIEW_EXPORT, OPERATOR_VIEW_OFFSET),
    ("orbit_name", ORBIT_EXPORT, ORBIT_OFFSET),
    ("lift_tip_name", LIFT_TIP_EXPORT, LIFT_TIP_OFFSET),
    ("lift_hook_name", LIFT_HOOK_EXPORT, LIFT_HOOK_OFFSET),
    ("lift_length_name", LIFT_LENGTH_EXPORT, LIFT_LENGTH_OFFSET),
    ("lift_solver_name", LIFT_SOLVER_EXPORT, LIFT_SOLVER_OFFSET),
    ("lift_owned_length_name", LIFT_OWNED_LENGTH_EXPORT, LIFT_OWNED_LENGTH_OFFSET),
    ("lift_pressed_name", LIFT_PRESSED_EXPORT, LIFT_PRESSED_OFFSET),
    ("lift_owned_sling_name", LIFT_OWNED_SLING_EXPORT, LIFT_OWNED_SLING_OFFSET),
)

# The conditional branch after the shared equipment tick. This site retains
# both continuations even when the Equipment dial also hooks the compare.
SITE = 0x740D80B
ORIGINAL = "0f84e2060000"
TAKEN = 0x740DEF3
FALLTHROUGH = 0x740D811
FRAME = 0xE0
# The native simulation step passed in XMM1 to the drill tick at 0x740C458.
ELAPSED_SECONDS = 0x6B50


def install(machine, jump, append, state, imports, *, equipment_state=None):
    """Call the read-only panel worker with the active world and crane sample."""
    registers = ("rax", "rcx", "rdx", "r8", "r9", "r10", "r11")
    vectors = tuple(f"xmm{index}" for index in range(6))
    save = [f"mov [rsp+{32 + index * 8}],{reg}" for index, reg in enumerate(registers)]
    save += [f"movups [rsp+{96 + index * 16}],{reg}" for index, reg in enumerate(vectors)]
    restore = [f"movups {reg},[rsp+{96 + index * 16}]" for index, reg in enumerate(vectors)]
    restore += [f"mov {reg},[rsp+{32 + index * 8}]" for index, reg in enumerate(registers)]
    dll = append(DLL.encode("utf-16le") + b"\0\0", 2)
    entry = append(EXPORT + b"\0", 1)
    optional_refs = {}
    resolve_optional = ""
    equipment_parameter = "xor r8d,r8d"
    if equipment_state is not None:
        optional_refs = {name: append(export + b"\0", 1) for name, export, _ in OPTIONAL_EXPORTS}
        optional_refs["equipment_state"] = equipment_state
        resolve_optional = "\n".join(f"""
            mov rcx,[rsp+192]
            lea rdx,[rip+{name}]
            mov rax,[rsp+200]
            call qword ptr [rax]
            mov r10,[rsp+88]
            mov [r10+{offset}],rax
        """ for name, _, offset in OPTIONAL_EXPORTS) + "\nmov rax,[r10]"
        equipment_parameter = "lea r8,[rip+equipment_state]"
    route = machine(f"""
        pushfq
        sub rsp,{FRAME - 8}
        {chr(10).join(save)}
        lea r10,[rip+resolver]
        mov [rsp+88],r10
        mov rax,[r10]
        cmp rax,-1
        je resume
        test rax,rax
        jnz update
        lea rcx,[rip+library_name]
        xor edx,edx
        mov r8d,0xa00
        lea rax,[rip+load_library]
        call qword ptr [rax]
        test rax,rax
        jz load_failed
        mov rcx,rax
        mov [rsp+192],rax
        lea rdx,[rip+entry_name]
        lea rax,[rip+lookup]
        mov [rsp+200],rax
        call qword ptr [rax]
        test rax,rax
        jz load_failed
        mov r10,[rsp+88]
        mov [r10],rax
        {resolve_optional}
    update:
        mov rcx,[rbp+{WORLDFRAME}]
        lea rdx,[rip+readings]
        {equipment_parameter}
        movss xmm3,[rbp+{ELAPSED_SECONDS}]
        call rax
        jmp resume
    load_failed:
        mov r10,[rsp+88]
        mov qword ptr [r10],-1
    resume:
        {chr(10).join(restore)}
        add rsp,{FRAME - 8}
        popfq
        je {BASE + TAKEN}
        jmp {BASE + FALLTHROUGH}
    """, {
        "resolver": state + FUNCTION_OFFSET,
        "library_name": dll,
        "entry_name": entry,
        "load_library": imports[b"LoadLibraryExW"],
        "lookup": imports[b"GetProcAddress"],
        "readings": state + READINGS_OFFSET,
    } | optional_refs, SITE, extra_stack=(8, FRAME))
    jump(SITE, ORIGINAL, route)
    return state + READINGS_OFFSET
