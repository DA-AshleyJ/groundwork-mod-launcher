"""Publish the checked Groundwork build's gameplay input state to Groundwork PTO."""

from struct import iter_unpack, pack, pack_into

import pefile


SIGNATURE = b"PTOGAME1"
VIEW_OFFSET = 0x3E0
SITES = (
    (0x48F7300, bytes.fromhex("8b431c488b4b10"), 0),
    (0x48F7350, bytes.fromhex("4889b5f0250000"), 1),
)


def align(value, padding):
    return (value + padding - 1) & -padding


def patch_pto_gameplay_gate(target):
    """Use the native Control Dial's blocked and gameplay branches."""
    image = bytearray(target.read_bytes())
    pe = pefile.PE(data=image, fast_load=True)
    optional = pe.OPTIONAL_HEADER
    state = next(part for part in pe.sections if part.Name.rstrip(b"\0") in (b".ptodata", b".manptoi"))
    view = state.VirtualAddress + VIEW_OFFSET
    view_size = len(SIGNATURE) + 8
    if (not state.Characteristics & 0x80000000 or state.SizeOfRawData < VIEW_OFFSET + view_size
            or any(pe.get_data(view, view_size))):
        raise ValueError("No space for the PTO gameplay state")
    view_at = pe.get_offset_from_rva(view)
    image[view_at:view_at + len(SIGNATURE)] = SIGNATURE
    pack_into("<I", image, state.get_field_absolute_offset("Misc_VirtualSize"),
              max(state.Misc_VirtualSize, VIEW_OFFSET + view_size))

    tail = pe.sections[-1]
    if tail.PointerToRawData + tail.SizeOfRawData != len(image) or not tail.Characteristics & 0x20000000:
        raise ValueError("Unexpected PTO runtime section")
    exception = optional.DATA_DIRECTORY[3]
    functions = list(iter_unpack("<III", pe.get_data(exception.VirtualAddress, exception.Size)))
    parents = [entry for entry in functions if all(entry[0] <= site < entry[1] for site, _, _ in SITES)]
    if len(parents) != 1:
        raise ValueError("Unexpected PTO gameplay frame")
    origin = tail.VirtualAddress + tail.SizeOfRawData
    content = bytearray()
    aliases = []
    for site, original, active in SITES:
        if pe.get_data(site, len(original)) != original:
            raise ValueError(f"Unexpected control dial branch at {site:#x}")
        address = origin + len(content)
        # Write the state before publishing the sample sequence.
        content += b"\xc7\x05" + pack("<iI", view + 8 - (address + 10), active)
        content += b"\xff\x05" + pack("<i", view + 12 - (address + 16))
        content += original
        continuation = origin + len(content)
        content += b"\xe9" + pack("<i", site + len(original) - (continuation + 5))
        aliases.append((address, origin + len(content)))
        offset = pe.get_offset_from_rva(site)
        image[offset:offset + len(original)] = (b"\xe9" + pack("<i", address - (site + 5))).ljust(
            len(original), b"\x90")

    content += bytes(-len(content) % 4)
    unwind = origin + len(content)
    content += b"\x21\x00\x00\x00" + pack("<III", *parents[0])
    table = origin + len(content)
    functions.extend((start, end, unwind) for start, end in aliases)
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
