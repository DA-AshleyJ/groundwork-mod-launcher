"""Give the seated crane's right stick to its Boom hydraulics."""

from crane_input_runtime_01410 import BASE, _RESTORE, _SAVE

ORBIT_ORIGINAL = "488b87c8100000"
ORBIT_SITES = (
    (0x4481FF8, 0x4482361),
    (0x448244A, 0x4482B09),
    (0x448276D, 0x448280B),
    (0x448297A, 0x44829FA),
    (0x4482BEB, 0x4482C6A),
)


def install(machine, jump, *, cache_orbit):
    """Retain mouse and held orbit actions through the native fallback."""
    for site, _ in ORBIT_SITES:
        # RDI is the native input packet. RBP is the world, reloaded from
        # the saved third camera-system argument at 0x4481B84.
        route = machine(f"""
            pushfq
            sub rsp,0xc8
            {_SAVE}
            lea rax,[rip+crane_orbit]
            mov rax,[rax]
            test rax,rax
            jz stock
            mov rcx,rbp
            call rax
            test eax,eax
            jz stock
            xor eax,eax
            jmp resume
        stock:
            mov rax,[rdi+0x10c8]
        resume:
            mov [rsp+0x20],rax
            {_RESTORE}
            add rsp,0xc8
            popfq
            jmp {BASE+site+len(bytes.fromhex(ORBIT_ORIGINAL)):#x}
        """, {"crane_orbit": cache_orbit}, site, extra_stack=(8, 0xd0))
        jump(site, ORBIT_ORIGINAL, route)
