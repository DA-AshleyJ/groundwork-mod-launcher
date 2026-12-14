"""Fit the single Scania outlet without altering the twin-stack TT-64 profile."""
from ec950_rig_01410 import float_store, hook


# Mean of the 32 vertices on the angled opening in "Exhaust interior soot".
# The top edge (Y 3.5585) sits higher and further aft than the opening centre.
OUTLET = (-.914, 3.522, .730)
ABSENT = 2  # The native exhaust selector's None tag at descriptor byte 28.

# Both paths call 0x477A680 twice, once per outlet. Hook after the existing
# Deere selectors so the two machines can share a runtime in either order.
SITES = (
    (0x3F4B338, "r13", 0x3B0, 0x418, "0f1085b0030000", "movups xmm0,[rbp+0x3b0]"),
    (0x3F4CA3E, "r15", 0x1C0, 0x2F0, "0f108dd0010000", "movups xmm1,[rbp+0x1d0]"),
)


def install(base, thunk, patch, rel, match_numbered, *, scania=True, ewr=False, q52=False):
    routes = {}
    for site, register, primary, secondary, opcode, replay in SITES:
        choices = []
        for enabled, kind, slug, outlet in (
            (scania, 18, b"-scania-xt-6x4", OUTLET),
            (ewr, 0, b"-volvo-ewr130e", (-.725, 2.707, -.854)),
            (q52, 29, b"-dunfell-q52", (.599760, 3.803490, -2.225286)),
        ):
            if not enabled:
                continue
            select = match_numbered(register, 8, 0x10, b"runtime-spawn-", slug,
                                    f"outlet_digits_{kind}", "stock_outlet")
            update = "\n".join(float_store(primary + 4*i, value) for i, value in enumerate(outlet))
            choices.append(f"""
                cmp byte ptr [{register}+0x616],{kind}
                jne next_{kind}
                {select}
                {update}
                jmp single
            next_{kind}:
            """)
        # The second path has already loaded the first four floats into XMM0.
        # Refresh them after the move, keeping direction, heat and smoke intact.
        refresh = "movups xmm0,[rbp+0x1c0]" if primary == 0x1C0 else ""
        prefix = "scania" if scania else "ewr" if ewr else "q52"
        routes[f"{prefix}-exhaust-{site:x}"] = hook(thunk, patch, rel, site, bytes.fromhex(opcode), f"""
            {"".join(choices)}
            jmp stock_outlet
        single:
            mov byte ptr [rbp+{secondary+28:#x}],{ABSENT}
            {refresh}
        stock_outlet:
            {replay}
            jmp {base+site+7:#x}
        """)
    if not scania:
        return routes
    # Follow the 50G selector at 0x3F4CDB7. The native level 1 curve retains
    # throttle response (3-14 particles/s, scale .32) instead of the TT-64's
    # level 5 (60-280, scale 1). Keep the original zero-level branch intact.
    select = match_numbered("r15", 8, 0x10, b"runtime-spawn-", b"-scania-xt-6x4",
                            "scania_smoke_digits", "stock_smoke")
    routes["scania-smoke"] = hook(thunk, patch, rel, 0x3F4CDBF, bytes.fromhex("4584e47412"), f"""
        test r12b,r12b
        jz {base+0x3F4CDD6:#x}
        cmp byte ptr [r15+0x616],18
        jne stock_smoke
        {select}
        mov r12d,1
    stock_smoke:
        jmp {base+0x3F4CDC4:#x}
    """)
    return routes
