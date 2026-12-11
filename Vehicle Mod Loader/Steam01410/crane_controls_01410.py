"""Crane-only input routing for Steam 0.1.4.10."""

DRILL_TARGET = 0x74FF040
DRILL_TARGET_CALLS = (
    (0x7573BA5, bytes.fromhex("e896b4f8ff")),
    (0x7573E80, bytes.fromhex("e8bbb1f8ff")),
)


def install(base, thunk, patch, rel, match_numbered):
    """Keep the stock drill input dispatcher out of the crane's controls."""
    # RCX is the world. Both callers branch away from the drilling commands
    # when the resolver returns None. The first caller handles the mast edge
    # and its automatic parking, and the second handles analogue feed.
    identify_crane = match_numbered(
        "r9", 8, 0x10, b"runtime-spawn-", b"-liebherr-ltm1050",
        "crane_slot_digit", "stock",
    )
    address = thunk(f"""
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
        {identify_crane}
        xor eax, eax
        xor edx, edx
        ret
    stock:
        jmp {base + DRILL_TARGET:#x}
    """)
    for site, original in DRILL_TARGET_CALLS:
        patch(site, original, rel(b"\xe8", site, address))
    return {"crane-drill-input-target": address}
