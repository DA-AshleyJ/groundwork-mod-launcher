"""Keep the Stock 0.1.4.10 drill HUD off the authored Liebherr crane."""

from struct import pack

from build_playthrough_models import match_numbered

BASE = 0x140000000
FIND_DRILL_CONTEXT = 0x4B37040
HUD_CALLS = (
    (0x3C5EEF6, "e84581ed00"),  # Drill rig procedure controls.
    (0x3B475BD, "e87efafe00"),  # Drill rig borehole readout.
    (0x3DE634C, "e8ef0cd500"),  # Borehole strata column.
)


def install(machine, write):
    """Return no drill context only for these overlays while operating the crane."""
    identity = match_numbered("r9", 8, 0x10, b"runtime-spawn-", b"-liebherr-ltm1050",
                              "crane_hud_digits", "stock")
    thunk = machine(f"""
        test rcx, rcx
        jz stock
        cmp byte ptr [rcx+0x100c], 0
        jne stock
        mov rax, qword ptr [rcx+0x3178]
        cmp rax, qword ptr [rcx+0x2e58]
        jae stock
        mov r9, qword ptr [rcx+0x2e50]
        test r9, r9
        jz stock
        imul rax, rax, 0x620
        add r9, rax
        cmp byte ptr [r9+0x616], 20
        jne stock
        {identity}
        xor eax, eax
        ret
    stock:
        jmp {BASE + FIND_DRILL_CONTEXT:#x}
    """, {})

    for site, original in HUD_CALLS:
        write(site, bytes.fromhex(original), b"\xe8" + pack("<i", thunk - site - 5))
