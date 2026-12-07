"""Checked Control Dial hooks for Steam 0.1.4.10."""
from struct import pack

from runtime.control_dial import (
    DIAL_SVG_ICONS, GENERATED_DIAL_ICONS, IMAGE_SIDE, controller_selection,
    patch_dial_icons, ring_pixels, wedge_style,
)

CONTROLLER_HOOK = 0x14492b181
CONTROLLER_SELECTOR = 0x14493ae30
WALK_ANGLE = 0x144cd78ee
WALK_PIXEL = 0x144cd7950
MANUAL_PIXEL = 0x144cd8efd
BUILDING_HELP = 0x143e5b001
RING_PAINT = 0x144cd77ec

SVG_SITES = (
    (0x144cc47c3, "488d15fe5b4a05", 0x144cc47d9, 305),
    (0x144cc4911, "488d15c0194a05", 0x144cc4927, 253),
)
GENERATOR_SITES = (
    (0x144cc43da, "31d2e8ef170600"),
    (0x144cc4856, "ba0d000000e870130600"),
    (0x144cc4892, "ba11000000e834130600"),
    (0x144cc48ce, "ba13000000e8f8120600"),
)


def patch_control_dial_01410(read, write, append, stub, stub_with_refs, jump):
    constants = (
        (((0x143e58606, "0f283d03950306"),), pack("<4f", 0.98, 0.98, 0.95, 0.98), 16),
        (((0x143e5860d, "440f2805db550306"),), pack("<4f", 0.84, 0.88, 0.93, 0.88), 16),
        (((0x14492aeaa, "0f2e0597285605"), (0x14492aff1, "0f2e0550275605")),
         pack("<f", 0.24), 4),
        (((0x14492b179, "f30f101583185605"),), pack("<f", 0.32), 4),
        (((0x144cd8dce, "f3440f10151da41c05"),), pack("<f", 173.0), 4),
        (((0x144cd8dd7, "f3440f101d18a41c05"),), pack("<f", 268.0), 4),
        (((0x144cd8dfd, "f3440f100dbaa41c05"),), pack("<f", 0.312), 4),
    )
    hooks = (
        (CONTROLLER_HOOK, "0f28c6e8a7fc0000", controller_selection(
            CONTROLLER_SELECTOR, CONTROLLER_HOOK + 8, "r13",
        )),
        (MANUAL_PIXEL, "42c784b33c040000ffffffffe952ffffff",
         wedge_style(resume=0x144cd8e60)),
        (WALK_ANGLE, "0f28c1e8eacf7904", f"""
            movss dword ptr [rbp - 0x40], xmm1
            movaps xmm0, xmm1
            call 0x1494748e0
            jmp {WALK_ANGLE + 8}
        """),
        (WALK_PIXEL, "43c784a73c040000ffffffffe92fffffff",
         wedge_style(walking=True, resume=0x144cd7890)),
    )
    svg = tuple((*item, artwork[-1]) for item, artwork in zip(SVG_SITES, DIAL_SVG_ICONS, strict=True))
    generated = tuple((*item, artwork[-1])
                      for item, artwork in zip(GENERATOR_SITES, GENERATED_DIAL_ICONS, strict=True))
    ring_branch = bytes.fromhex("0f846f010000")
    building_help = bytes.fromhex("488d15ff933206")
    for site, signature in (
        [(site, bytes.fromhex(signature)) for sites, _, _ in constants for site, signature in sites]
        + [(site, bytes.fromhex(signature)) for site, signature, _ in hooks]
        + [(site, bytes.fromhex(signature)) for site, signature, _ in generated]
        + [(site, bytes.fromhex(signature)) for site, signature, _, _, _ in svg]
        + [(size, b"\x41\xb8" + pack("<I", length)) for _, _, size, length, _ in svg]
        + [(RING_PAINT, ring_branch), (BUILDING_HELP, building_help)]
    ):
        if read(site, len(signature)) != signature:
            raise ValueError(f"Unexpected Steam 0.1.4.10 Control Dial instructions at {site:#x}.")

    for sites, value, alignment in constants:
        address = append(value, alignment)
        for site, signature in sites:
            length = len(signature) // 2
            write(site + length - 4, pack("<i", address - site - length))
    for site, signature, source in hooks:
        jump(site, bytes.fromhex(signature), stub(source, site))
    patch_dial_icons(write, append, stub_with_refs, jump, svg_image=0x144cd9950,
                     svg_icons=svg, generated_icons=generated)

    help_lines = "PILE · SHEET PILE · CONE\nFENCE · BLOCKS · REMOVE\nRELEASE ".encode("utf-8")
    help_art = append(bytes((len(help_lines),)) + help_lines + b"\xc0\0", 1)
    write(BUILDING_HELP + 3, pack("<i", help_art - BUILDING_HELP - len(building_help)))
    artwork = append(ring_pixels(), 16)
    ring = stub_with_refs(f"""
        jne {RING_PAINT + len(ring_branch)}
        mov rcx, r13
        lea rdx, [rip + artwork]
        mov r8d, {IMAGE_SIDE * IMAGE_SIDE * 4}
        call 0x149474850
        jmp 0x144cd7bbb
    """, {"artwork": artwork}, RING_PAINT)
    jump(RING_PAINT, ring_branch, ring)
