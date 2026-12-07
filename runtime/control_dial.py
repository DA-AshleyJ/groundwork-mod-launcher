"""Style the native Groundwork dial and steady its controller selection."""

from math import hypot
from struct import pack
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile, ZipInfo
import json


MOD_ID = "groundwork-control-dial"
RUNTIME_ROLE = "control-dial"


def manifest():
    return {
        "format": "groundwork-mod", "version": 1, "mod_id": MOD_ID,
        "name": "Groundwork Control Dial", "category": "Scripts / Tools",
        "runtime_role": RUNTIME_ROLE, "requires": [],
    }


def read_manifest(path):
    with path.open("rb") as stream:
        return read_manifest_archive(stream)


def read_manifest_archive(stream):
    if stream.seek(0, 2) > 4096:
        raise ValueError("The Control Dial package exceeds the archive size limit.")
    stream.seek(0)
    try:
        with ZipFile(stream) as archive:
            if archive.namelist() != ["manifest.json"]:
                raise ValueError("The Control Dial package must contain only its manifest.")
            info = archive.getinfo("manifest.json")
            if not 0 < info.file_size <= 4096:
                raise ValueError("Invalid Control Dial manifest size.")
            metadata = json.loads(archive.read(info))
            if metadata != manifest() or type(metadata["version"]) is not int:
                raise ValueError("Unknown or incompatible Control Dial package.")
    except (BadZipFile, KeyError, NotImplementedError, RuntimeError) as error:
        raise ValueError("Invalid Control Dial archive.") from error
    return metadata


def write_package(path):
    entry = ZipInfo("manifest.json")
    with ZipFile(path, "x", ZIP_DEFLATED) as archive:
        archive.writestr(entry, json.dumps(manifest(), indent=2) + "\n", ZIP_DEFLATED)


SELECTOR = 0x14490BE70
CONTROLLER_SELECT = 0x1448FC96A
WEDGE_PIXEL = 0x144C96F3D
NEXT_PIXEL = 0x144C96EA0
WALK_WEDGE_ANGLE = 0x144C9592E
WALK_WEDGE_PIXEL = 0x144C95990
WALK_NEXT_PIXEL = 0x144C958D0
BUILDING_HELP = 0x143C4334E
RING_PAINT = 0x144C9582C
RING_COMPLETE = 0x144C95BFB
IMAGE_SIDE = 543
SVG_IMAGE = 0x144C97990
WEDGE_FILL = (66, 94, 112, 248)
WEDGE_RIM = (145, 185, 205, 255)

# Instruction signatures keep the new constants local to the dial. Some stock
# constants are shared with other HUD elements and controller actions.
RESTING_COLOUR = (
    (0x143C40D76, "0f283d63da1c06"),
    (0x143C41B88, "660f6f3d50cc1c06"),
)
AVAILABLE_COLOUR = (
    (0x143C40D7D, "440f2805fbbb1c06"),
    (0x143C41B80, "660f6f35f8ad1c06"),
)
CONTROLLER_HOLD = (
    (0x1448FC6A9, "0f2e05d4ff5005"),
    (0x1448FC7E5, "0f2e0598fe5005"),
)
CONTROLLER_RADIUS = ((0x1448FC962, "f30f10158af95005"),)
WEDGE_INNER_RADIUS = ((0x144C96E0E, "f3440f1015adbc1805"),)
WEDGE_OUTER_RADIUS = ((0x144C96E17, "f3440f101da8bc1805"),)
WEDGE_HALF_ANGLE = ((0x144C96E3D, "f3440f100d4abd1805"),)

# The two SVG loaders are local to the dial. Each tuple covers the asset
# pointer and its byte count so adjacent HUD icons are never redirected.
DIAL_SVG_ICONS = (
    (0x144C82803, "488d1536554605", 0x144C82819, 305,
     '<path d="M10 6H8a6 6 0 0 0 0 12h2zM14 7h7M14 12h7M14 17h7"/>'),
    (0x144C82951, "488d15f8124605", 0x144C82967, 253,
     '<path d="M3.5 20.5h9M6 20.5v-4.2L10 9l7-4.5 3.3 3.3'
     'M9.1 11.1l2.3 2.3M17 4.5v7.1M17 11.6v1.2a2 2 0 1 0 2 2"/>'
     '<circle cx="10" cy="9" r="1.65" fill="#fff" stroke="none"/>'),
)
GENERATED_DIAL_ICONS = (
    # Cancel, winch, rigging rope and set down. Redirect only these dial
    # initialisers. The shared procedural icon factory stays intact.
    (0x144C8241A, "31d2e8ef130600",
     '<path d="m6 6 12 12M18 6 6 18"/>'),
    (0x144C82896, "ba0d000000e8700f0600",
     '<path d="M5 7h11v8H5zM3 5v12M18 5v12M18 11h2a1 1 0 0 1 1 1v4'
     'M8.5 7v8M12.5 7v8"/><path d="M2 19h17"/>'),
    (0x144C828D2, "ba11000000e8340f0600",
     '<circle cx="12" cy="5" r="2.15"/><path d="M12 7.15v4.05'
     'a4.25 4.25 0 1 0 4.25 4.25v-.85l-2 1.3"/>'),
    (0x144C8290E, "ba13000000e8f80e0600",
     '<path d="M12 3.5v11m-4.25-4.25L12 14.5l4.25-4.25M5 17l1 3h12l1-3"/>'),
)


def dial_icon(path):
    """Rasterise through the game at four times the 24-unit drawing size."""
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" viewBox="0 0 24 24">'
        '<g fill="none" stroke="#fff" stroke-width="1.65" stroke-linecap="round" '
        f'stroke-linejoin="round">{path}</g></svg>'
    ).encode("ascii")


def patch_dial_icons(write, append, stub_with_refs, jump, *, svg_image=SVG_IMAGE,
                     svg_icons=DIAL_SVG_ICONS, generated_icons=GENERATED_DIAL_ICONS):
    for pointer, _, size, _, path in svg_icons:
        svg = dial_icon(path)
        address = append(svg, 1)
        write(pointer + 3, pack("<i", address - pointer - 7))
        write(size + 2, pack("<I", len(svg)))

    for site, original, path in generated_icons:
        original = bytes.fromhex(original)
        svg = dial_icon(path)
        address = append(svg, 1)
        render = stub_with_refs(f"""
            lea rdx, [rip + artwork]
            mov r8d, {len(svg)}
            mov eax, 0x3f800000
            movd xmm3, eax
            mov qword ptr [rsp + 0x20], rdx
            mov qword ptr [rsp + 0x28], 0
            call {svg_image}
            jmp {site + len(original)}
        """, {"artwork": address}, site)
        jump(site, original, render)


def controller_selection(selector=SELECTOR, resume=CONTROLLER_SELECT + 8, state_register="r14"):
    # The native selector is a leaf that preserves ECX, R8, R10 and R11.
    # It still performs all sector and availability checks. A small angular
    # margin only applies after a valid selection and never lowers the actual
    # stick radius required to choose an action.
    return f"""
        movaps xmm0, xmm6
        movd r10d, xmm0
        movd r11d, xmm1
        call {selector}
        cmp al, 6
        je done
        cmp byte ptr [{state_register} + 0x1c], 0
        je done
        xor r8d, r8d
        cmp byte ptr [{state_register} + 0x12], 0
        jne have_previous
        mov r8d, 4
        cmp byte ptr [{state_register} + 0x1b], 0
        jne have_previous
        mov r8d, 3
        cmp byte ptr [{state_register} + 0x19], 0
        jne have_previous
        mov r8d, 2
        cmp byte ptr [{state_register} + 0x17], 0
        jne have_previous
        cmp byte ptr [{state_register} + 0x15], 1
        mov r8d, 5
        jne have_previous
        mov r8d, 1
    have_previous:
        cmp al, r8b
        je done
        mov ecx, eax
        movd xmm0, r10d
        movd xmm1, r11d
        movaps xmm3, xmm0
        movaps xmm4, xmm1
        mulss xmm0, dword ptr [rip + cosine]
        mulss xmm1, dword ptr [rip + cosine]
        mulss xmm3, dword ptr [rip + sine]
        mulss xmm4, dword ptr [rip + sine]
        subss xmm0, xmm4
        addss xmm1, xmm3
        xorps xmm2, xmm2
        call {selector}
        cmp al, r8b
        je done
        movd xmm0, r10d
        movd xmm1, r11d
        movaps xmm3, xmm0
        movaps xmm4, xmm1
        mulss xmm0, dword ptr [rip + cosine]
        mulss xmm1, dword ptr [rip + cosine]
        mulss xmm3, dword ptr [rip + sine]
        mulss xmm4, dword ptr [rip + sine]
        addss xmm0, xmm4
        subss xmm1, xmm3
        xorps xmm2, xmm2
        call {selector}
        cmp al, r8b
        cmovne eax, ecx
    done:
        jmp {resume}
    cosine: .float 0.994521895
    sine: .float 0.104528463
    """


def wedge_style(*, walking=False, resume=None):
    # The native loop admits an extra pixel around the sector. Convert the
    # distance to the nearest edge to alpha so the curves stay smooth when
    # the HUD is scaled. Keep white icons legible over the slate fill.
    horizontal, vertical_squared, pixels, next_pixel = (
        ("r12", "xmm15", "r15 + r12*4", WALK_NEXT_PIXEL) if walking else
        ("r14", "xmm8", "rbx + r14*4", NEXT_PIXEL)
    )
    angular_distance = """
        movss xmm5, dword ptr [rbp - 0x40]
        subss xmm5, xmm0
        movd eax, xmm5
        and eax, 0x7fffffff
        movd xmm5, eax
        mulss xmm5, xmm12
    """ if walking else "movaps xmm5, xmm2"
    fill, rim = (int.from_bytes(bytes(colour), "little") for colour in (WEDGE_FILL, WEDGE_RIM))
    return f"""
        xorps xmm3, xmm3
        cvtsi2ss xmm3, {horizontal}
        mulss xmm3, xmm3
        addss xmm3, {vertical_squared}
        sqrtss xmm3, xmm3
        movaps xmm4, xmm3
        subss xmm4, dword ptr [rip + inner_radius]
        movss xmm5, dword ptr [rip + outer_radius]
        subss xmm5, xmm3
        minss xmm4, xmm5
        {angular_distance}
        subss xmm5, dword ptr [rip + half_angle]
        mulss xmm5, xmm3
        xorps xmm3, xmm3
        subss xmm3, xmm5
        minss xmm4, xmm3
        mov eax, {fill:#x}
        ucomiss xmm4, dword ptr [rip + rim_width]
        ja draw
        mov eax, {rim:#x}
        addss xmm4, dword ptr [rip + feather]
        mulss xmm4, dword ptr [rip + inverse_feather_span]
        xorps xmm5, xmm5
        maxss xmm4, xmm5
        minss xmm4, dword ptr [rip + full_coverage]
        mulss xmm4, dword ptr [rip + alpha_scale]
        cvtss2si edx, xmm4
        shl edx, 24
        and eax, 0xffffff
        or eax, edx
    draw:
        mov dword ptr [{pixels} + 0x43c], eax
        jmp {next_pixel if resume is None else resume}
    inner_radius: .float 174.0
    outer_radius: .float 267.0
    half_angle: .float {0.299 if walking else 0.306}
    rim_width: .float 2.5
    feather: .float 0.8
    inverse_feather_span: .float 0.625
    full_coverage: .float 1.0
    alpha_scale: .float 255.0
    """


def ring_pixels():
    """Build the idle ring and the backing for its centre label in RGBA8."""
    centre = IMAGE_SIDE // 2
    image = bytearray(IMAGE_SIDE * IMAGE_SIDE * 4)
    for y in range(IMAGE_SIDE):
        for x in range(IMAGE_SIDE):
            distance = hypot(x - centre, y - centre)
            offset = (y * IMAGE_SIDE + x) * 4
            if distance < 130:
                colour = (22, 29, 36, 242) if distance < 128 else (79, 94, 106, 218)
                alpha = round(colour[3] * min(1, 130 - distance))
            elif 168 < distance < 270:
                if distance < 170 or distance > 268:
                    colour = (100, 119, 133, 225)
                elif 261 < distance < 263:
                    colour = (47, 62, 75, 236)
                else:
                    shade = round((distance - 168) / 102 * 8)
                    colour = (19 + shade, 27 + shade, 35 + shade, 231)
                alpha = round(colour[3] * min(1, distance - 168, 270 - distance))
            else:
                continue
            image[offset:offset + 4] = bytes((*colour[:3], alpha))
    return image


def patch_control_dial(read, write, append, stub, stub_with_refs, jump):
    changes = (
        (RESTING_COLOUR, pack("<4f", 0.98, 0.98, 0.95, 0.98), 16),
        (AVAILABLE_COLOUR, pack("<4f", 0.84, 0.88, 0.93, 0.88), 16),
        (CONTROLLER_HOLD, pack("<f", 0.24), 4),
        (CONTROLLER_RADIUS, pack("<f", 0.32), 4),
        (WEDGE_INNER_RADIUS, pack("<f", 173.0), 4),
        (WEDGE_OUTER_RADIUS, pack("<f", 268.0), 4),
        (WEDGE_HALF_ANGLE, pack("<f", 0.312), 4),
    )
    hooks = (
        (CONTROLLER_SELECT, bytes.fromhex("0f28c6e8fef40000"), controller_selection()),
        (WEDGE_PIXEL, bytes.fromhex("42c784b33c040000ffffffffe952ffffff"), wedge_style()),
        (WALK_WEDGE_ANGLE, bytes.fromhex("0f28c1e85a207604"), f"""
            movss dword ptr [rbp - 0x40], xmm1
            movaps xmm0, xmm1
            call 0x1493f7990
            jmp {WALK_WEDGE_ANGLE + 8}
        """),
        (WALK_WEDGE_PIXEL, bytes.fromhex("43c784a73c040000ffffffffe92fffffff"), wedge_style(walking=True)),
    )
    signatures = [(site, bytes.fromhex(original)) for sites, _, _ in changes for site, original in sites]
    signatures += [(site, original) for site, original, _ in hooks]
    for pointer, original, size, length, _ in DIAL_SVG_ICONS:
        signatures.extend(((pointer, bytes.fromhex(original)), (size, b"\x41\xb8" + pack("<I", length))))
    signatures += [(site, bytes.fromhex(original)) for site, original, _ in GENERATED_DIAL_ICONS]
    ring_branch = bytes.fromhex("0f846f010000")
    signatures.append((RING_PAINT, ring_branch))
    building_help_instruction = bytes.fromhex("488d15bae94b06")
    signatures.append((BUILDING_HELP, building_help_instruction))
    for site, original in signatures:
        if read(site, len(original)) != original:
            raise ValueError(f"Unexpected native Control Dial instructions at {site:#x}")

    for sites, value, alignment in changes:
        address = append(value, alignment)
        for site, original in sites:
            length = len(bytes.fromhex(original))
            write(site + length - 4, pack("<i", address - site - length))
    for site, original, source in hooks:
        jump(site, original, stub(source, site))
    patch_dial_icons(write, append, stub_with_refs, jump)
    help_lines = "PILE · SHEET PILE · CONE\nFENCE · BLOCKS · REMOVE\nRELEASE ".encode("utf-8")
    # The native format descriptor takes the byte count and the existing view binding.
    building_help = append(bytes((len(help_lines),)) + help_lines + b"\xc0\0", 1)
    write(BUILDING_HELP + 3, pack("<i", building_help - BUILDING_HELP - len(building_help_instruction)))
    artwork = append(ring_pixels(), 16)
    ring = stub_with_refs(f"""
        jne {RING_PAINT + len(ring_branch)}
        mov rcx, r13
        lea rdx, [rip + artwork]
        mov r8d, {IMAGE_SIDE * IMAGE_SIDE * 4}
        call 0x1493f7900
        jmp {RING_COMPLETE}
    """, {"artwork": artwork}, RING_PAINT)
    jump(RING_PAINT, ring_branch, ring)


def build_dial(source, target, *, patch=None):
    """Compile the dial into a new copy of a compatible game image."""
    from struct import iter_unpack, pack_into, unpack_from

    from runtime.build_volvo_additive_probe import assemble
    from runtime.build_volvo_override import aligned, pefile
    from runtime.steam_01410_layout import matches_stock_or_isolated

    image = bytearray(source.read_bytes())
    pe = pefile.PE(data=image, fast_load=True)
    if patch is None:
        patch = patch_control_dial
        if matches_stock_or_isolated(image, pe):
            from runtime.control_dial_01410 import patch_control_dial_01410

            patch = patch_control_dial_01410
    optional = pe.OPTIONAL_HEADER
    base = optional.ImageBase
    tail = pe.sections[-1]
    header = tail.get_file_offset() + 40
    raw_end = tail.PointerToRawData + tail.SizeOfRawData
    signature = optional.DATA_DIRECTORY[4]
    can_add_section = header + 40 <= optional.SizeOfHeaders and not any(image[header:header + 40])
    extend_tail = (not can_add_section and tail.Name.rstrip(b"\0") == b".gdealer"
                   and tail.Characteristics == 0x60000020 and tail.Misc_VirtualSize <= tail.SizeOfRawData)
    if (not (can_add_section or extend_tail) or raw_end > len(image)
            or (raw_end != len(image) and (signature.VirtualAddress != raw_end
                                          or raw_end + signature.Size != len(image)))):
        raise ValueError("The Control Dial could not extend this Groundwork executable.")
    origin = base + (tail.VirtualAddress + tail.SizeOfRawData if extend_tail else optional.SizeOfImage)
    content = bytearray()
    exception = optional.DATA_DIRECTORY[3]
    functions = list(iter_unpack("<III", pe.get_data(exception.VirtualAddress, exception.Size)))
    parents = tuple(functions)

    def read(address, size):
        offset = pe.get_offset_from_rva(address - base)
        return bytes(image[offset:offset + size])

    def write(address, data):
        offset = pe.get_offset_from_rva(address - base)
        image[offset:offset + len(data)] = data

    def append(data, alignment):
        content.extend(bytes(-len(content) % alignment))
        address = origin + len(content)
        content.extend(data)
        return address

    def stub(code, site):
        address = origin + aligned(len(content), 16)
        data = assemble(code, address)
        append(data, 16)
        parent, = (entry for entry in parents if entry[0] <= site - base < entry[1])
        flags = pe.get_data(parent[2], 4)[3:4]
        unwind = append(b"\x21\x00\x00" + flags + pack("<III", *parent), 4)
        functions.append((address - base, address + len(data) - base, unwind - base))
        return address

    def stub_with_refs(code, refs, site):
        label, target_address = next(iter(refs.items()))
        marker = b"DialArt!"
        address = stub(code + "\n" + label + ": .byte " + ",".join(map(str, marker)), site)
        start = address - origin
        data = content.index(marker, start)
        reference, = (index for index in range(start, data - 6)
                      if content[index:index + 3] == b"\x48\x8d\x15"
                      and index + 7 + unpack_from("<i", content, index + 3)[0] == data)
        pack_into("<i", content, reference + 3, target_address - origin - reference - 7)
        return address

    def jump(site, original, address):
        write(site, (b"\xe9" + pack("<i", address - site - 5)).ljust(len(original), b"\x90"))

    patch(read, write, append, stub, stub_with_refs, jump)
    table = b"".join(pack("<III", *entry) for entry in sorted(functions))
    table_address = append(table, 4) - base
    code_rva = origin - base
    raw_size = aligned(len(content), optional.FileAlignment)
    if extend_tail:
        pack_into("<I", image, tail.get_field_absolute_offset("Misc_VirtualSize"),
                  tail.SizeOfRawData + len(content))
        pack_into("<I", image, tail.get_field_absolute_offset("SizeOfRawData"), tail.SizeOfRawData + raw_size)
    else:
        pack_into("<8sIIIIIIHHI", image, header, b".gwdial", len(content), code_rva,
                  raw_size, raw_end, 0, 0, 0, 0, 0x60000020)
        pack_into("<H", image, pe.FILE_HEADER.get_field_absolute_offset("NumberOfSections"), len(pe.sections) + 1)
    for field, value in (
        ("SizeOfImage", aligned(code_rva + len(content), optional.SectionAlignment)),
        ("SizeOfCode", optional.SizeOfCode + raw_size), ("CheckSum", 0),
    ):
        pack_into("<I", image, optional.get_field_absolute_offset(field), value)
    pack_into("<II", image, signature.get_file_offset(), 0, 0)
    pack_into("<II", image, exception.get_file_offset(), table_address, len(table))
    with target.open("xb") as output:
        output.write(memoryview(image)[:raw_end])
        output.write(content.ljust(raw_size, b"\x00"))


def main():
    from argparse import ArgumentParser
    from pathlib import Path

    parser = ArgumentParser(description="Pack the Groundwork Control Dial mod.")
    parser.add_argument("output", type=Path)
    write_package(parser.parse_args().output)


if __name__ == "__main__":
    main()
