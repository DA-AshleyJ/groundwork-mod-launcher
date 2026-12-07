"""Publish the checked Groundwork build's gameplay input state to Groundwork PTO."""

from struct import iter_unpack, pack, pack_into, unpack_from

import pefile

from runtime.build_volvo_additive_probe import assemble


SIGNATURE = b"PTOGAME2"
VIEW_OFFSET = 0x3E0
JOURNAL_SITE = 0x3E8B969
JOURNAL_ORIGINAL = bytes.fromhex("4c89a520020000")
SITES = (
    (0x48F7300, bytes.fromhex("8b431c488b4b10"), 0),
    (0x48F7350, bytes.fromhex("4889b5f0250000"), 1),
)

# The checked MAN menu has two equipment positions. Empty trucks historically
# used the second one for power and attached bodies used the first.
MAN_RELEASE = 0x4909D7E
EQUIPMENT_LABELS = (
    (0x3C42B7B, 0x3C431F6, "r10"),  # Title
    (0x3C42E81, 0x3C43215, "rax"),  # Help
)
EMPTY_MENU = 10
EMPTY_POWERED_MENU = 17


def align(value, padding):
    return (value + padding - 1) & -padding


def native_branch(pe, site):
    head = pe.get_data(site, 5)
    if head[:1] != b"\xe9":
        raise ValueError(f"Unexpected MAN Equipment branch at {site:#x}")
    return site + 5 + unpack_from("<i", head, 1)[0]


def stable_equipment_branches(pe):
    """Keep the first Equipment position reserved for PTO power."""
    secondary_title = native_branch(pe, EQUIPMENT_LABELS[0][1])
    if b"PTO ONPTO OFF" not in pe.get_data(secondary_title, 0x101):
        return  # Older MAN packages have no power option to move.

    for primary, secondary, menu in EQUIPMENT_LABELS:
        old_primary, old_secondary = (native_branch(pe, site) for site in (primary, secondary))
        comparison = bytes.fromhex("41807a1a05" if menu == "r10" else "80781a05")
        if any(pe.get_data(old, len(comparison)) != comparison for old in (old_primary, old_secondary)):
            raise ValueError("Unexpected MAN Equipment label table")
        for site, normal, empty in ((primary, old_primary, old_secondary),
                                    (secondary, old_secondary, old_primary)):
            yield site, pe.get_data(site, 5), f"""
                cmp byte ptr [{menu} + 0x1a], {EMPTY_MENU}
                je {empty:#x}
                cmp byte ptr [{menu} + 0x1a], {EMPTY_POWERED_MENU}
                je {empty:#x}
                jmp {normal:#x}
            """, site

    release = native_branch(pe, MAN_RELEASE)
    dispatch = pe.get_data(release, 0x500)
    choice = bytes.fromhex("80791b0175")
    empty_case = bytes((0x83, 0xFA, EMPTY_MENU))
    positions = [offset for offset in range(len(dispatch) - 9)
                 if dispatch[offset:offset + 5] == choice and dispatch[offset + 6:offset + 9] == empty_case]
    if len(positions) != 1:
        raise ValueError("Unexpected MAN Equipment selection table")
    offset, = positions
    site = release + offset
    first = site + 6
    second = first + unpack_from("<b", dispatch, offset + 5)[0]
    # Both old positions begin by checking the same empty-truck marker.
    if pe.get_data(second, len(empty_case)) != empty_case:
        raise ValueError("Unexpected MAN Equipment action routes")
    yield site, dispatch[offset:offset + 6], f"""
        cmp edx, {EMPTY_MENU}
        je empty_truck
        cmp edx, {EMPTY_POWERED_MENU}
        je empty_truck
        cmp byte ptr [rcx + 0x1b], 1
        jne {second:#x}
        jmp {first:#x}
    empty_truck:
        cmp byte ptr [rcx + 0x1b], 1
        je {second:#x}
        jmp {first:#x}
    """, MAN_RELEASE


def reserve_gameplay_view(pe, image, *, size=20):
    """Initialise the gameplay view consumed by the unified PTO panel."""
    state = next(part for part in pe.sections if part.Name.rstrip(b"\0") in (b".ptodata", b".manptoi"))
    view = state.VirtualAddress + VIEW_OFFSET
    if size < len(SIGNATURE) + 12:
        raise ValueError("The PTO gameplay view is incomplete")
    view_size = size
    if (not state.Characteristics & 0x80000000 or state.SizeOfRawData < VIEW_OFFSET + view_size
            or any(pe.get_data(view, view_size))):
        raise ValueError("No space for the PTO gameplay state")
    view_at = pe.get_offset_from_rva(view)
    image[view_at:view_at + len(SIGNATURE)] = SIGNATURE
    pack_into("<I", image, state.get_field_absolute_offset("Misc_VirtualSize"),
              max(state.Misc_VirtualSize, VIEW_OFFSET + view_size))
    return view


def gameplay_publish(address, view, active):
    """Write the input state before publishing its sample sequence."""
    return (b"\xc7\x05" + pack("<iI", view + 8 - (address + 10), active)
            + b"\xff\x05" + pack("<i", view + 12 - (address + 16)))


def patch_pto_gameplay_gate(target, *, man=False):
    """Publish the native Control Dial and Field Journal states."""
    image = bytearray(target.read_bytes())
    pe = pefile.PE(data=image, fast_load=True)
    optional = pe.OPTIONAL_HEADER
    view = reserve_gameplay_view(pe, image)
    tail = pe.sections[-1]
    if tail.PointerToRawData + tail.SizeOfRawData != len(image) or not tail.Characteristics & 0x20000000:
        raise ValueError("Unexpected PTO runtime section")
    exception = optional.DATA_DIRECTORY[3]
    functions = list(iter_unpack("<III", pe.get_data(exception.VirtualAddress, exception.Size)))
    origin = tail.VirtualAddress + tail.SizeOfRawData
    content = bytearray()
    aliases = []

    def replace_branch(site, original, instructions, parent_site):
        if pe.get_data(site, len(original)) != original:
            raise ValueError(f"Unexpected PTO menu branch at {site:#x}")
        address = origin + len(content)
        content.extend(instructions)
        parents = [entry for entry in functions if entry[0] <= parent_site < entry[1]]
        if len(parents) != 1:
            raise ValueError(f"Unexpected PTO menu frame at {site:#x}")
        aliases.append((address, origin + len(content), parents[0]))
        offset = pe.get_offset_from_rva(site)
        image[offset:offset + len(original)] = (b"\xe9" + pack("<i", address - (site + 5))).ljust(
            len(original), b"\x90")

    def add_branch(site, original, publish):
        continuation = origin + len(content) + len(publish) + len(original)
        instructions = publish + original + b"\xe9" + pack("<i", site + len(original) - (continuation + 5))
        replace_branch(site, original, instructions, site)

    for site, original, active in SITES:
        address = origin + len(content)
        add_branch(site, original, gameplay_publish(address, view, active))

    # The native Field Journal renderer holds its effective open state in DL.
    address = origin + len(content)
    add_branch(JOURNAL_SITE, JOURNAL_ORIGINAL, b"\x88\x15" + pack("<i", view + 16 - (address + 6)))

    if man:
        for site, original, code, parent in stable_equipment_branches(pe):
            replace_branch(site, original, assemble(code, origin + len(content)), parent)

    content += bytes(-len(content) % 4)
    unwind_by_parent = {}
    for start, end, parent in aliases:
        if parent not in unwind_by_parent:
            unwind_by_parent[parent] = origin + len(content)
            content += b"\x21\x00\x00\x00" + pack("<III", *parent)
        functions.append((start, end, unwind_by_parent[parent]))
    table = origin + len(content)
    entries = b"".join(pack("<III", *entry) for entry in sorted(functions))
    content += entries
    virtual_size = tail.SizeOfRawData + len(content)
    raw_size = align(virtual_size, optional.FileAlignment)
    for owner, field, value in (
        (exception, "VirtualAddress", table),
        (exception, "Size", len(entries)),
        (tail, "Misc_VirtualSize", virtual_size),
        (tail, "SizeOfRawData", raw_size),
        (optional, "SizeOfImage", align(tail.VirtualAddress + raw_size, optional.SectionAlignment)),
    ):
        pack_into("<I", image, owner.get_field_absolute_offset(field), value)
    image += content.ljust(raw_size - tail.SizeOfRawData, b"\0")
    target.write_bytes(image)
