"""Attach the ported UK cargo solver to a local 0.1.4.10 trailer seed.

The trailer seed supplies the existing phase field and private writable state.
The separately ported soil model and PTO panel can consume the same bed state.
"""
from struct import iter_unpack, pack, pack_into, unpack_from

from keystone import KS_ARCH_X86, KS_MODE_64, Ks
import pefile

BED_SITE = 0x740D7FE
NATIVE_SOLVER = 0x74864B0
# Surrounding instructions preserve the result, world and dt arguments.
SOLVER_PREFIX = bytes.fromhex("488d8d984f0000488b95c86c00000f2895506b0000")
SOLVER_SUFFIX = bytes.fromhex("9080bdc66c000000")
NATIVE_PHASE_STEPS = (
    (0x73EDAC7, bytes.fromhex("f30f1087e4010000f30f588570670000f30f100d11aa4a02f30f5dc1f30f1187e4010000")),
    (0x73EDB72, bytes.fromhex("f30f1087e4010000f30f5c8570670000f3410f5fc0f30f1187e4010000")),
)
BED_STATE_OFFSET = 0x80
BED_STATE_SIZE = 0x100


def relative_call(site, target):
    return b"\xe8" + pack("<i", target - site - 5)


def check_native_bed_phase(pe):
    for site, signature in NATIVE_PHASE_STEPS:
        if pe.get_data(site, len(signature)) != signature:
            raise ValueError("Unexpected Groundwork 0.1.4.10 native tipper phase")


def section_origin(pe, image):
    tail = pe.sections[-1]
    section_align = pe.OPTIONAL_HEADER.SectionAlignment
    if (tail.Name.rstrip(b"\0") == b".ukcargo"
            and tail.PointerToRawData + tail.SizeOfRawData == len(image)):
        origin = tail.VirtualAddress + tail.SizeOfRawData
        padding = -origin % section_align
        return origin + padding, padding, tail
    header = tail.get_file_offset() + 40
    if header + 40 > pe.OPTIONAL_HEADER.SizeOfHeaders:
        raise ValueError("No PE header space for the UK cargo section")
    return pe.OPTIONAL_HEADER.SizeOfImage, 0, None


def append_uk_section(image, pe, content, origin, padding, tail):
    file_align = pe.OPTIONAL_HEADER.FileAlignment
    section_align = pe.OPTIONAL_HEADER.SectionAlignment
    size = len(content) + padding
    raw = size + (-size % file_align)
    end = origin + raw - padding
    image_size = pe.OPTIONAL_HEADER.get_field_absolute_offset("SizeOfImage")
    pack_into("<I", image, image_size, end + (-end % section_align))
    size_code = pe.OPTIONAL_HEADER.get_field_absolute_offset("SizeOfCode")
    pack_into("<I", image, size_code, pe.OPTIONAL_HEADER.SizeOfCode + raw)
    if tail is None:
        header = pe.sections[-1].get_file_offset() + 40
        raw_start = len(image) + (-len(image) % file_align)
        pack_into("<8sIIIIIIHHI", image, header, b".ukcargo", size, origin,
                  raw, raw_start, 0, 0, 0, 0, 0x60000020)
        count_field = pe.FILE_HEADER.get_field_absolute_offset("NumberOfSections")
        pack_into("<H", image, count_field, pe.FILE_HEADER.NumberOfSections + 1)
        image.extend(bytes(raw_start - len(image)))
    else:
        pack_into("<I", image, tail.get_field_absolute_offset("Misc_VirtualSize"),
                  tail.SizeOfRawData + size)
        pack_into("<I", image, tail.get_field_absolute_offset("SizeOfRawData"),
                  tail.SizeOfRawData + raw)
    image.extend(bytes(padding))
    image.extend(content)
    image.extend(bytes(raw - size))


def append_unwind_table(pe, dll, content, origin, wrappers):
    exception = pe.OPTIONAL_HEADER.DATA_DIRECTORY[3]
    dll_exception = dll.OPTIONAL_HEADER.DATA_DIRECTORY[3]
    directory = bytearray(pe.get_data(exception.VirtualAddress, exception.Size))
    if len(directory) % 12 or not directory:
        raise ValueError("Invalid trailer seed unwind table")
    relocated = set()
    for start, end, unwind in iter_unpack(
            "<III", dll.get_data(dll_exception.VirtualAddress, dll_exception.Size)):
        version_flags, _, codes, _ = unpack_from("<BBBB", content, unwind)
        flags = version_flags >> 3
        if flags not in (0, 4):
            raise ValueError("The cargo routine requires an unsupported unwind handler")
        if flags == 4 and unwind not in relocated:
            chain_at = unwind + 4 + ((codes + 1) & ~1) * 2
            chain = unpack_from("<III", content, chain_at)
            pack_into("<III", content, chain_at, *(origin + rva for rva in chain))
            relocated.add(unwind)
        directory.extend(pack("<III", origin + start, origin + end, origin + unwind))
    for start, end, unwind in wrappers:
        directory.extend(pack("<III", start, end, unwind))
    records = list(iter_unpack("<III", directory))
    if records != sorted(records):
        raise ValueError("Cargo would disorder the PE unwind table")
    directory_rva = origin + len(content)
    content.extend(directory)
    return exception.get_file_offset(), directory_rva, len(directory)


def apply_uk_solver(image, compiled, *, downstream=NATIVE_SOLVER, dada=False):
    pe = pefile.PE(data=image, fast_load=True)
    phase = next((s for s in pe.sections if s.Name.rstrip(b"\0") == b".ptodata"), None)
    if (phase is None or not phase.Characteristics & 0x80000000
            or phase.SizeOfRawData < BED_STATE_OFFSET + BED_STATE_SIZE):
        raise ValueError("Expected the private 0.1.4.10 trailer seed")
    check_native_bed_phase(pe)
    call = relative_call(BED_SITE, downstream)
    if (pe.get_data(BED_SITE - len(SOLVER_PREFIX), len(SOLVER_PREFIX)) != SOLVER_PREFIX
            or pe.get_data(BED_SITE, 5) != call
            or pe.get_data(BED_SITE + 5, len(SOLVER_SUFFIX)) != SOLVER_SUFFIX):
        raise ValueError("Unexpected Groundwork 0.1.4.10 cargo solver call")
    if downstream != NATIVE_SOLVER:
        section = pe.get_section_by_rva(downstream)
        if section is None or section.Name.rstrip(b"\0") != (b".ukcargo" if dada else b".manlife"):
            raise ValueError("Expected the checked Tarwick cargo solver wrapper")
    state = phase.VirtualAddress + BED_STATE_OFFSET + (4096 if dada else 0)
    if any(pe.get_data(state, BED_STATE_SIZE)):
        raise ValueError("Cargo state already contains data")

    dll = pefile.PE(data=compiled)
    if getattr(dll, "DIRECTORY_ENTRY_IMPORT", None) or getattr(dll, "DIRECTORY_ENTRY_BASERELOC", None):
        raise ValueError("The trailer solver DLL must be import-free and position-independent")
    routine, = [x.address for x in dll.DIRECTORY_ENTRY_EXPORT.symbols if x.name == b"TipperStepBed"]
    origin, padding, tail = section_origin(pe, image)
    content = bytearray(dll.get_memory_mapped_image())
    wrapper = origin + len(content)
    asm = Ks(KS_ARCH_X86, KS_MODE_64)
    stub = bytearray(asm.asm(f"""
        sub rsp, 0x68
        mov [rsp+0x20], rdx
        movss [rsp+0x28], xmm2
        call {downstream}
        mov [rsp+0x30], rax
        movups [rsp+0x40], xmm0
        mov rcx, [rsp+0x20]
        lea rdx, [rip+0x11111111]
        mov eax, 0x7fc00000
        lea r10, [rip+0x22222222]
        cmp qword ptr [r10+8], 0
        je bed
        mov eax, dword ptr [r10]
    bed:
        movd xmm2, eax
        movss xmm3, [rsp+0x28]
        call {origin + routine}
        mov rax, [rsp+0x30]
        movups xmm0, [rsp+0x40]
        add rsp, 0x68
        ret
    """, wrapper)[0])
    for mark, target in ((0x11111111, state), (0x22222222, phase.VirtualAddress)):
        marker = pack("<I", mark)
        if stub.count(marker) != 1:
            raise ValueError("Unexpected cargo assembler output")
        offset = stub.index(marker)
        pack_into("<i", stub, offset, target - wrapper - offset - 4)
    content.extend(stub)
    content.extend(bytes(-len(content) % 4))
    wrapper_unwind = origin + len(content)
    # The only prologue instruction is sub rsp,0x68.
    if stub[:4] != bytes.fromhex("4883ec68"):
        raise ValueError("Unexpected cargo wrapper prologue")
    content.extend(bytes.fromhex("0104010004c20000"))

    directory_fields = append_unwind_table(
        pe, dll, content, origin, [(wrapper, wrapper + len(stub), wrapper_unwind)])
    directory_at, directory_rva, directory_size = directory_fields
    pack_into("<II", image, directory_at, directory_rva, directory_size)
    pack_into("<I", image, phase.get_field_absolute_offset("Misc_VirtualSize"),
              max(phase.Misc_VirtualSize, BED_STATE_OFFSET + BED_STATE_SIZE))
    offset = pe.get_offset_from_rva(BED_SITE)
    image[offset:offset + 5] = relative_call(BED_SITE, wrapper)
    append_uk_section(image, pe, content, origin, padding, tail)
    return wrapper, state
