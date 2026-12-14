"""Insert the Liebherr operator's cab into the native camera cycle."""

from pto_equipment_runtime_01410 import BASE

CYCLE = 0x75801E8
CYCLE_STOCK = "418895b3310000"
CYCLE_RESUME = 0x75801EF
VIEW = 0x44846A5
VIEW_STOCK = "4084ff0f84b8000000"
VIEW_NATIVE_ROTATE = 0x44846AE
VIEW_NATIVE_NO_ROTATE = 0x4484766
VIEW_COMPOSED = 0x448476A

REGISTERS = ("rax", "rcx", "rdx", "r8", "r9", "r10", "r11")
SAVE = "\n".join(
    [f"mov [rsp+{0x20 + i * 8}], {reg}" for i, reg in enumerate(REGISTERS)]
    + [f"movups [rsp+{0x60 + i * 16}], xmm{i}" for i in range(6)]
)
RESTORE = "\n".join(
    [f"mov {reg}, [rsp+{0x20 + i * 8}]" for i, reg in enumerate(REGISTERS)]
    + [f"movups xmm{i}, [rsp+{0x60 + i * 16}]" for i in range(6)]
)


def install_operator_cab(machine, jump, *, cache_cycle, cache_view):
    """Use a live variant of Cabin with the normal saved camera enum."""
    # The native C action has selected the next mode in DL but has yet to
    # store it or update the vehicle's last-camera field. A crane in front
    # Cabin may stay in Cabin for one extra step to select the operator's eye.
    cycle = machine(f"""
        sub rsp,0xc0
        {SAVE}
        cmp byte ptr [rax+0x616],0
        jne resume
        lea r10,[rip+cycle_slot]
        mov r10,[r10]
        test r10,r10
        jz resume
        mov rcx,r13
        mov rdx,rax
        movzx r8d,byte ptr [r13+0x31b3]
        call r10
        test eax,eax
        jz resume
        mov byte ptr [rsp+0x30],2
    resume:
        {RESTORE}
        add rsp,0xc0
        mov [r13+0x31b3],dl
        jmp {BASE + CYCLE_RESUME:#x}
    """, {"cycle_slot": cache_cycle}, CYCLE, extra_stack=(7, 0xC0))
    jump(CYCLE, CYCLE_STOCK, cycle)

    # Native Cabin rotates eye position and look with XMM12 at the common
    # continuation. The extra cab supplies that quaternion and a local eye
    # compensated for the deck pivot. The selected, bounds-checked fleet
    # record is at original rsp+0x88 and its kind is at rsp+0x58. The optional
    # camera-context pointer at rsp+0x90 does not establish a fleet record.
    view = machine(f"""
        sub rsp,0xf0
        {SAVE}
        cmp dword ptr [rsp+0x148],0
        jne stock
        mov rdx,[rsp+0x178]
        test rdx,rdx
        jz stock
        lea r10,[rip+view_slot]
        mov r10,[r10]
        test r10,r10
        jz stock
        mov rcx,rbp
        movups [rsp+0xc0],xmm15
        lea r8,[rsp+0xc0]
        call r10
        test eax,eax
        jz stock
        movss xmm6,[rsp+0xd0]
        movq xmm13,[rsp+0xd4]
        movups xmm12,[rsp+0xdc]
        {RESTORE}
        add rsp,0xf0
        jmp {BASE + VIEW_COMPOSED:#x}
    stock:
        {RESTORE}
        add rsp,0xf0
        test dil,dil
        jz {BASE + VIEW_NATIVE_NO_ROTATE:#x}
        jmp {BASE + VIEW_NATIVE_ROTATE:#x}
    """, {"view_slot": cache_view}, VIEW, extra_stack=(7, 0xF0))
    jump(VIEW, VIEW_STOCK, view)
