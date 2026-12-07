"""Relocate the checked UK trailer adapter after the MAN sections."""

from collections import defaultdict
from hashlib import sha256
from struct import iter_unpack, pack, pack_into, unpack_from

import pefile
from capstone import CS_ARCH_X86, CS_GRP_CALL, CS_GRP_JUMP, CS_GRP_RET, CS_MODE_64, Cs
from capstone.x86 import X86_OP_IMM, X86_OP_MEM, X86_REG_RIP


UK_SEED = "ea1458a1a26ba8dec6fe7e349ba8feb8e7b901c305b643d9467ada5ab1c86680"
DECODER = 0x3143ba2
PROFILE_LEAS = (0x4daa2b5, 0x4daa2cc)
BRANCHES = (
    DECODER, 0x3af2c1f, 0x3b55510, 0x3b5552b, 0x3efa640,
    0x3f6687e, 0x3f6768d, 0x3f67693, 0x3f67ba0, 0x3f67bbb, 0x3f6b8f3,
    0x43066d5, 0x44642b6, 0x4464530, 0x48546b8, 0x4857b09, 0x4885746,
    0x4b1bbb0, 0x4c16d47, 0x4c16fe1, 0x4c17f31, 0x4c3750f, 0x4c3ea80,
    0x4c3ebe0, 0x4c3ee80, 0x4c4df90, 0x4c5016b, 0x58f65f5, 0x58f66eb,
    0x646e540, 0x646e7bc, 0x646ff78, 0x7503a98, 0x7503cfb,
)
RIP_REFERENCES = (
    0x3b54cfd, 0x3b54f88, 0x4c16ad3, 0x4c16af4, 0x4c16b2e,
    0x789995b, 0x789996e, 0x7899ba4, 0x7899bb8, 0x7899c99,
)
UK_DECODER_IMPORTS = (
    (0x0ae, b"CreateFileW"),
    (0x0e4, b"GetFileInformationByHandleEx"),
    (0x140, b"ReadFile"),
    (0x195, b"GetProcessHeap"),
    (0x1b3, b"HeapAlloc"),
    (0x1f0, b"ReadFile"),
    (0x22f, b"CloseHandle"),
    (0x261, b"GetProcessHeap"),
    (0x27f, b"HeapFree"),
    (0x298, b"CloseHandle"),
    (0x3e7, b"GetProcessHeap"),
    (0x409, b"HeapFree"),
)


def align(size, boundary):
    return (size + boundary - 1) & -boundary


def branch_target(image, rva):
    source = image.get_data(rva, 5)
    if source[0] not in (0xe8, 0xe9):
        raise ValueError(f"Unexpected branch at {rva:#x}.")
    return rva + 5 + unpack_from("<i", source, 1)[0]


def functions(image):
    item = image.OPTIONAL_HEADER.DATA_DIRECTORY[3]
    return list(iter_unpack("<III", image.get_data(item.VirtualAddress, item.Size)))


def section_header(name, address, used, raw_size, raw_offset, flags):
    return pack("<8sIIIIIIHHI", name, used, address, raw_size, raw_offset, 0, 0, 0, 0, flags)


def compose(stock_path, man_path, tipper_path, output):
    stock, man, tipper = (path.read_bytes() for path in (stock_path, man_path, tipper_path))
    if sha256(tipper).hexdigest() != UK_SEED:
        raise ValueError("This combined runtime needs the checked UK Aggregate Tipper release.")
    original, combined, uk = (pefile.PE(data=image, fast_load=True) for image in (stock, man, tipper))
    sections = uk.sections[6:]
    if [part.Name.rstrip(b"\0") for part in sections] != [
            b".volvo", b".gate", b".ram", b".ptocode", b".ptodata", b".tipshop"]:
        raise ValueError("Unexpected UK Aggregate Tipper section layout.")
    first, data_section, shop = (sections[index] for index in (0, 4, 5))
    origin = first.VirtualAddress
    limit = shop.VirtualAddress + shop.SizeOfRawData
    optional = combined.OPTIONAL_HEADER
    if optional.ImageBase != uk.OPTIONAL_HEADER.ImageBase:
        raise ValueError("The vehicle mods use different image bases.")
    base = optional.ImageBase
    delta = optional.SizeOfImage - origin
    private = bytearray(limit - origin)
    for part in sections:
        start = part.VirtualAddress - origin
        private[start:start + part.SizeOfRawData] = part.get_data()

    def added(rva):
        return origin <= rva < limit

    def relocate(rva):
        return rva + delta if added(rva) else rva

    def write_private(rva, value):
        if not added(rva) or rva + len(value) > limit:
            raise ValueError("UK section relocation is out of bounds.")
        index = rva - origin
        private[index:index + len(value)] = value

    # Preserve the MAN decoder as the fallback inside the UK decoder.
    original_decoder = branch_target(original, DECODER)
    man_decoder = branch_target(combined, DECODER)
    uk_decoder = branch_target(uk, DECODER)
    decode_fallbacks = 0

    engine = Cs(CS_ARCH_X86, CS_MODE_64)
    engine.detail = True
    pending = [branch_target(uk, address) for address in BRANCHES]
    uk_functions = [row for row in functions(uk) if added(row[0])]
    pending.extend(row[0] for row in uk_functions)
    seen = set()
    indirect = set()
    absolute_code_relocs = set()
    while pending:
        pc = pending.pop()
        if not added(pc) or pc in seen:
            continue
        if data_section.VirtualAddress <= pc < shop.VirtualAddress:
            raise ValueError("Control flow enters UK PTO data.")
        ins = next(engine.disasm(uk.get_data(pc, 15), base + pc, count=1), None)
        if ins is None or ins.mnemonic in ("int3", "ud2", "hlt"):
            raise ValueError(f"Invalid UK adapter instruction at {pc:#x}.")
        seen.add(pc)
        following = pc + ins.size
        direct = ins.group(CS_GRP_CALL) or ins.group(CS_GRP_JUMP)
        for operand in ins.operands:
            if operand.type == X86_OP_MEM and operand.mem.base == X86_REG_RIP:
                destination = following + operand.mem.disp
                write_private(pc + ins.disp_offset,
                              pack("<i", relocate(destination) - relocate(following)))
            elif operand.type == X86_OP_IMM and direct:
                destination = operand.imm - base
                if added(destination):
                    pending.append(destination)
                target = relocate(destination)
                if destination == original_decoder:
                    target = man_decoder
                    decode_fallbacks += 1
                write_private(pc + ins.imm_offset,
                              (target - (following + delta)).to_bytes(ins.imm_size, "little", signed=True))
            elif operand.type == X86_OP_IMM and ins.imm_size == 8 and added(operand.imm - base):
                location = pc + ins.imm_offset
                write_private(location, pack("<Q", base + relocate(operand.imm - base)))
                absolute_code_relocs.add(location)
        if ins.mnemonic == "jmp" and ins.operands[0].type != X86_OP_IMM:
            indirect.add(pc)
        if not ins.group(CS_GRP_RET) and ins.mnemonic != "jmp":
            pending.append(following)
    if decode_fallbacks == 0 or len(seen) < 100:
        raise ValueError("Incomplete UK adapter control flow.")

    combined.parse_data_directories(directories=[1])
    imports = {symbol.address - base: symbol.name
               for library in combined.DIRECTORY_ENTRY_IMPORT for symbol in library.imports}
    # These calls use an anchor in the moved decoder and a signed offset to a
    # stock IAT entry. Relocate both parts to keep the import address fixed.
    for offset, name in UK_DECODER_IMPORTS:
        site = origin + offset
        bridge = uk.get_data(site, 20)
        if (site not in seen or bridge[:3] != bytes.fromhex("4c8d1d")
                or bridge[7:10] != bytes.fromhex("49c7c2")
                or bridge[14:] != bytes.fromhex("4d01d341ff13")):
            raise ValueError(f"Unexpected UK decoder import bridge at {site:#x}.")
        anchor = site + 7 + unpack_from("<i", bridge, 3)[0]
        target = anchor + unpack_from("<i", bridge, 10)[0]
        if anchor != origin or imports.get(target) != name:
            raise ValueError(f"Unexpected UK decoder import target at {site:#x}.")
        write_private(site + 10, pack("<i", target - relocate(anchor)))

    # Retain the existing MAN imports and route both PTO adapters to one DLL.
    hooklift, = (entry for entry in combined.DIRECTORY_ENTRY_IMPORT
                 if entry.dll == b"GroundworkHookliftPTO.dll")
    new_dll = b"GroundworkPTO.dll"
    combined_bytes = bytearray(man)
    imp = combined.get_offset_from_rva(hooklift.struct.Name)
    combined_bytes[imp:imp + len(hooklift.dll) + 1] = new_dll.ljust(len(hooklift.dll) + 1, b"\0")
    uk_dll = "GroundworkTipperPTO.dll".encode("utf-16-le")
    if private.count(uk_dll) != 1:
        raise ValueError("Expected the UK adapter's single PTO library name.")
    private = bytearray(private.replace(uk_dll, new_dll.decode("ascii").encode("utf-16-le").ljust(len(uk_dll), b"\0")))

    def write_stock(rva, value):
        offset = original.get_offset_from_rva(rva)
        combined_bytes[offset:offset + len(value)] = value

    def copy_uk_changes():
        # The UK and MAN only share the asset decoder and save profile references.
        excluded = {original.get_offset_from_rva(site) + byte
                    for site in (DECODER, *PROFILE_LEAS) for byte in range(7 if site in PROFILE_LEAS else 5)}
        for section in original.sections[:2]:
            begin = section.PointerToRawData
            end = begin + section.SizeOfRawData
            for pos in range(begin, end, 4096):
                a, b, c = (image[pos:min(pos + 4096, end)] for image in (stock, man, tipper))
                if a == c:
                    continue
                for index, (before, left, right) in enumerate(zip(a, b, c, strict=True)):
                    if before == right or pos + index in excluded:
                        continue
                    if left != before and left != right:
                        raise ValueError(f"Conflicting vehicle patches at file offset {pos + index:#x}.")
                    combined_bytes[pos + index] = right

    copy_uk_changes()
    for site in BRANCHES:
        opcode = uk.get_data(site, 1)
        destination = branch_target(uk, site)
        if not added(destination):
            raise ValueError(f"Unexpected UK entry at {site:#x}.")
        write_stock(site, opcode + pack("<i", relocate(destination) - site - 5))
    for site in RIP_REFERENCES:
        ins = next(engine.disasm(uk.get_data(site, 15), base + site, count=1))
        operand, = (operand for operand in ins.operands if operand.type == X86_OP_MEM
                    and operand.mem.base == X86_REG_RIP)
        next_pc = site + ins.size
        target = next_pc + operand.mem.disp
        if not added(target):
            raise ValueError(f"Unexpected UK data reference at {site:#x}.")
        write_stock(site + ins.disp_offset, pack("<i", relocate(target) - next_pc))

    # Merge exception records and base relocations. UK data pointers retain their
    # original location relative to UK code and still follow the module base.
    merged = functions(combined)
    for begin, end, unwind in uk_functions:
        if uk.get_data(unwind, 1)[0] & 0xf8:
            raise ValueError("Unexpected chained UK unwind record.")
        merged.append((relocate(begin), relocate(end), relocate(unwind)))
    unwind_rva = limit + delta
    unwind_table = b"".join(pack("<III", *entry) for entry in sorted(merged))
    source_reloc = combined.OPTIONAL_HEADER.DATA_DIRECTORY[5]
    relocation = combined.get_data(source_reloc.VirtualAddress, source_reloc.Size)
    uk.parse_data_directories(directories=[5])
    pages = defaultdict(set)
    for block in uk.DIRECTORY_ENTRY_BASERELOC:
        for entry in block.entries:
            if not entry.type or not added(entry.rva):
                continue
            if entry.type != 10:
                raise ValueError("Unexpected UK base relocation type.")
            location = entry.rva
            if location not in absolute_code_relocs:
                value = unpack_from("<Q", uk.get_data(location, 8))[0]
                if added(value - base):
                    write_private(location, pack("<Q", base + relocate(value - base)))
            absolute_code_relocs.add(location)
    for location in absolute_code_relocs:
        address = relocate(location)
        pages[address & ~0xfff].add(0xa000 | (address & 0xfff))
    for page, entries in sorted(pages.items()):
        offsets = sorted(entries)
        if len(offsets) % 2:
            offsets.append(0)
        relocation += pack("<II", page, 8 + 2 * len(offsets)) + pack(f"<{len(offsets)}H", *offsets)
    relocation_rva = unwind_rva + len(unwind_table)

    # Extend the PE header by one file-alignment unit for the three new
    # read/execute, read/write, and read/execute sections.
    file_align = optional.FileAlignment
    old_header = optional.SizeOfHeaders
    header_size = old_header + file_align
    raw_before = len(combined_bytes) + file_align
    data_at, shop_at = data_section.VirtualAddress - origin, shop.VirtualAddress - origin
    before = bytes(private[:data_at])
    data = bytes(private[data_at:shop_at])
    tail = bytes(private[shop_at:]) + unwind_table + relocation
    raw_tail = align(len(tail), file_align)
    section_offset = combined.sections[-1].get_file_offset() + 40
    if section_offset + 120 > header_size or len(before) % file_align or len(data) % file_align:
        raise ValueError("Unexpected space for the combined vehicle section headers.")
    header = bytearray(combined_bytes[:old_header]).ljust(header_size, b"\0")
    for section in combined.sections:
        field = section.get_field_absolute_offset("PointerToRawData")
        pack_into("<I", header, field, section.PointerToRawData + file_align)
    pack_into("<H", header, combined.FILE_HEADER.get_field_absolute_offset("NumberOfSections"), len(combined.sections) + 3)
    pack_into("<I", header, optional.get_field_absolute_offset("SizeOfHeaders"), header_size)
    pack_into("<I", header, optional.get_field_absolute_offset("SizeOfCode"), optional.SizeOfCode + len(before) + raw_tail)
    pack_into("<I", header, optional.get_field_absolute_offset("SizeOfInitializedData"), optional.SizeOfInitializedData + len(data))
    pack_into("<I", header, optional.get_field_absolute_offset("SizeOfImage"),
              align(relocate(shop.VirtualAddress) + len(tail), optional.SectionAlignment))
    pack_into("<II", header, optional.DATA_DIRECTORY[3].get_file_offset(), unwind_rva, len(unwind_table))
    pack_into("<II", header, source_reloc.get_file_offset(), relocation_rva, len(relocation))
    header[section_offset:section_offset + 120] = b"".join((
        section_header(b".ukcode", relocate(origin), len(before), len(before), raw_before, 0x60000020),
        section_header(b".ptodata", relocate(data_section.VirtualAddress), data_section.Misc_VirtualSize,
                       len(data), raw_before + len(before), 0xc0000040),
        section_header(b".tipshop", relocate(shop.VirtualAddress), len(tail), raw_tail,
                       raw_before + len(before) + len(data), 0x60000020),
    ))
    result = b"".join((header, combined_bytes[old_header:], before, data, tail.ljust(raw_tail, b"\0")))
    with pefile.PE(data=result, fast_load=True) as verified:
        if (branch_target(verified, DECODER) != relocate(uk_decoder)
                or any(branch_target(verified, site) != relocate(branch_target(uk, site)) for site in BRANCHES)
                or verified.get_data(unwind_rva, len(unwind_table)) != unwind_table):
            raise ValueError("The combined runtime failed its relocated entry checks.")
    with output.open("xb") as stream:
        stream.write(result)
