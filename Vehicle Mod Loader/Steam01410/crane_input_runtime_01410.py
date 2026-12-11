"""Pass native input packets to the crane controls and isolate propulsion."""

from pto_equipment_runtime_01410 import RPM_DRIVER

BASE = 0x140000000
DRIVE_SITE = 0x7469D16
DRIVE_BYTES = "418b859c050000"
PARK_SITE = 0x745D8BB
PARK_BYTES = "80b80706000000"

_REGISTERS = ("rax", "rcx", "rdx", "r8", "r9", "r10", "r11")
_SAVE = "\n".join(
    [f"mov [rsp+{0x20 + i * 8}], {reg}" for i, reg in enumerate(_REGISTERS)]
    + [f"movups [rsp+{0x60 + i * 16}], xmm{i}" for i in range(6)]
)
_RESTORE = "\n".join(
    [f"mov {reg}, [rsp+{0x20 + i * 8}]" for i, reg in enumerate(_REGISTERS)]
    + [f"movups xmm{i}, [rsp+{0x60 + i * 16}]" for i in range(6)]
)


def _call(machine, jump, site, signature, pointer, arguments, replay, result=""):
    address = machine(f"""
        pushfq
        sub rsp, 0xc8
        {_SAVE}
        lea rax, [rip+export_pointer]
        mov rax, [rax]
        test rax, rax
        jz finish
        {arguments}
        call rax
        {result}
    finish:
        {_RESTORE}
        add rsp, 0xc8
        popfq
        {replay}
        jmp {BASE + site + len(bytes.fromhex(signature)):#x}
    """, {"export_pointer": pointer}, site, extra_stack=(8, 0xd0))
    jump(site, signature, address)


def install(machine, jump, route_pointer_rva, *, equipment_state):
    # Kind 20 dispatches here (kind 9's MAN block is at 0x74698F5). The
    # carrier's final steering and tip inputs have already been resolved.
    _call(machine, jump, DRIVE_SITE, DRIVE_BYTES, route_pointer_rva, """
        mov rcx, [rbp+0x7d88]
        mov rdx, r13
        mov r8, [rbp+0x7d78]
        lea r9, [rbp+0x4210]
    """, "mov eax, [r13+0x59c]", """
        test eax, eax
        jz finish
        mov qword ptr [rbp+0x4210], 0
        mov qword ptr [rbp+0x4218], 0
        mov dword ptr [rbp+0x4224], 0
    """)

    # The ordinary MAN retains its existing adjacent conditional write. The
    # crane PTO consumes driving inputs, so they cannot release its brake.
    route = machine(f"""
        pushfq
        push r11
        lea r11, [rip+crane_equipment]
        cmp qword ptr [r11+{RPM_DRIVER}], rax
        je hold_brake
        pop r11
        popfq
        cmp byte ptr [rax+0x607], 0
        jmp {BASE + PARK_SITE + len(bytes.fromhex(PARK_BYTES)):#x}
    hold_brake:
        pop r11
        popfq
        jmp {BASE + 0x745D8CE:#x}
    """, {"crane_equipment": equipment_state}, PARK_SITE, extra_stack=(3, 16))
    jump(PARK_SITE, PARK_BYTES, route)
