"""Use the MAN hook's pickup distance after the manual latch has closed."""

from runtime.man_body_identity import BODY_ID_PREFIX


def patch_man_pickup(jump, stub_with_refs, compare, *, spawn_id, native_kind):
    # Native loading measures the gap between the deck and gooseneck ends.
    # The MAN's hook finder admits a body within two metres of its pickup bar.
    # Keep the stock gap on ordinary low-loaders and keep the native release
    # and rollover checks for every vehicle.
    for site, original, body, fleet, count in (
        (0x147380B57, "f30f100d15336b02", "rdi", "[rbp + 0x6b40]", "[rbp + 0x6b10]"),
        (0x14789B535, "f30f100d37891902", "r15", "r12", "[rbp + 0x1a0]"),
    ):
        load_fleet = f"add r10, qword ptr {fleet}" if fleet.startswith("[") else f"add r10, {fleet}"
        code = stub_with_refs(f"""
            cmp dword ptr [{body}], 1
            jne stock
            cmp byte ptr [{body} + 0x230], 0
            jne stock
            cmp byte ptr [{body} + 0x232], 5
            jne stock
            cmp qword ptr [{body} + 0x50], {len(BODY_ID_PREFIX) + 1}
            jne stock
            mov r8, qword ptr [{body} + 0x48]
            test r8, r8
            jz stock
            {compare("r8", BODY_ID_PREFIX, "stock")}
            movzx r10d, byte ptr [r8 + {len(BODY_ID_PREFIX)}]
            sub r10d, '0'
            cmp r10d, 1
            jbe check_owner
            sub r10d, 'A' - '0'
            cmp r10d, 'Z' - 'A'
            ja stock
        check_owner:
            mov r10, qword ptr [{body} + 8]
            cmp r10, qword ptr {count}
            jae stock
            imul r10, r10, 0x620
            {load_fleet}
            cmp byte ptr [r10 + 0x616], {native_kind}
            jne stock
            cmp qword ptr [r10 + 0x10], {len(spawn_id)}
            jne stock
            mov r8, qword ptr [r10 + 8]
            test r8, r8
            jz stock
            {compare("r8", spawn_id, "stock")}
            movss xmm1, dword ptr [rip + pickup_distance]
            jmp {site + 8}
        stock:
            lea r11, [rip + stock_distance]
            movss xmm1, dword ptr [r11]
            jmp {site + 8}
        pickup_distance:
            .float 2.0
        """, {"stock_distance": 0x149A33E74}, site)
        jump(site, bytes.fromhex(original), code)
