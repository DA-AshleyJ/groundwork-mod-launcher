
"""Attach the UK tipper walking collision and deck probes to a local 0.1.4.10 image."""
from struct import pack, pack_into

from keystone import KS_ARCH_X86, KS_MODE_64, Ks
import pefile

from uk_solver_01410 import (append_uk_section, append_unwind_table, check_native_bed_phase,
                             relative_call, section_origin)

WALK_SITE = 0x742AED6
WALK_BYTES = bytes.fromhex(
    "59c1f30f11953c090000f30f58c2f30f1186f80f0000"
    "488d86400f000048898578070000488b96580f0000488b86600f000048")
DECK_QUERY = 0x791AF10
DECK_CALLS = (0x742D82B, 0x742D897)
DECK_PREFIX = bytes.fromhex("4889f9410f28cb410f28d4")
DECK_SUFFIXES = (bytes.fromhex("a801751d4881c738020000"), bytes.fromhex("83f80175df410f28c8"))


def apply_uk_walk(image, compiled):
    pe = pefile.PE(data=image, fast_load=True)
    phase = next((s for s in pe.sections if s.Name.rstrip(b"\0") == b".ptodata"), None)
    if phase is None or not phase.Characteristics & 0x80000000 or phase.SizeOfRawData < 16:
        raise ValueError("Expected writable UK tipper phase storage")
    check_native_bed_phase(pe)
    if pe.get_data(WALK_SITE - 22, len(WALK_BYTES)) != WALK_BYTES:
        raise ValueError("Unexpected Groundwork 0.1.4.10 walking code")
    for site, suffix in zip(DECK_CALLS, DECK_SUFFIXES, strict=True):
        expected = DECK_PREFIX + relative_call(site, DECK_QUERY) + suffix
        if pe.get_data(site - len(DECK_PREFIX), len(expected)) != expected:
            raise ValueError("Unexpected Groundwork 0.1.4.10 walking deck query")

    dll = pefile.PE(data=compiled)
    if getattr(dll, "DIRECTORY_ENTRY_IMPORT", None) or getattr(dll, "DIRECTORY_ENTRY_BASERELOC", None):
        raise ValueError("The walking collision DLL must be import-free and position-independent")
    exports = {s.name: s.address for s in dll.DIRECTORY_ENTRY_EXPORT.symbols}
    origin, padding, tail = section_origin(pe, image)
    content = bytearray(dll.get_memory_mapped_image())
    asm = Ks(KS_ARCH_X86, KS_MODE_64)
    walk = origin + len(content)
    # The first flag-dependent instruction follows a native SHL after returning.
    registers = ("rcx", "rdx", "r8", "r9", "r10", "r11")
    save_regs = "\n".join(f"mov [rsp+{0x20+i*8}], {r}" for i, r in enumerate(registers))
    load_regs = "\n".join(f"mov {r}, [rsp+{0x20+i*8}]" for i, r in enumerate(registers))
    save_sse = "\n".join(f"movups [rsp+{0x50+16*i}], xmm{i}" for i in range(6))
    load_sse = "\n".join(f"movups xmm{i}, [rsp+{0x50+16*i}]" for i in range(6))
    walking = bytearray(asm.asm(f"""
        sub rsp, 0xb8
        {save_regs}
        {save_sse}
        mov rcx, rsi
        movss xmm1, [rbp+0x938]
        movss xmm2, [rbp+0x93c]
        mov eax, 0x7fc00000
        movd xmm3, eax
        cmp qword ptr [rsi+0x2a00], 1
        jne resolve
        lea rax, [rip+0x55555555]
        cmp qword ptr [rax+8], 0
        je resolve
        movss xmm3, [rax]
    resolve:
        call {origin + exports[b"TipperResolveWalk"]}
        {load_sse}
        {load_regs}
        lea rax, [rsi+0xf40]
        add rsp, 0xb8
        ret
    """, walk)[0])
    marker = pack("<I", 0x55555555)
    if walking.count(marker) != 1 or walking[:7] != bytes.fromhex("4881ecb8000000"):
        raise ValueError("Unexpected walking wrapper assembler output")
    offset = walking.index(marker)
    pack_into("<i", walking, offset, phase.VirtualAddress - walk - offset - 4)
    content.extend(walking)
    deck = origin + len(content)
    decking = bytes(asm.asm(f"""
        sub rsp, 0x58
        mov [rsp+0x20], rcx
        movaps [rsp+0x30], xmm1
        movaps [rsp+0x40], xmm2
        call {origin + exports[b"TipperUseDeckProbe"]}
        test eax, eax
        jz no_deck
        mov rcx, [rsp+0x20]
        movaps xmm1, [rsp+0x30]
        movaps xmm2, [rsp+0x40]
        call {DECK_QUERY}
        add rsp, 0x58
        ret
    no_deck:
        xor eax, eax
        add rsp, 0x58
        ret
    """, deck)[0])
    if decking[:4] != bytes.fromhex("4883ec58"):
        raise ValueError("Unexpected walking deck wrapper assembler output")
    content.extend(decking)
    content.extend(bytes(-len(content) % 4))
    walk_unwind = origin + len(content)
    content.extend(bytes.fromhex("0107020007011700"))  # UWOP_ALLOC_LARGE 0xb8
    deck_unwind = origin + len(content)
    content.extend(bytes.fromhex("0104010004a20000"))  # UWOP_ALLOC_SMALL 0x58
    unwind = append_unwind_table(pe, dll, content, origin,
                                 [(walk, walk + len(walking), walk_unwind),
                                  (deck, deck + len(decking), deck_unwind)])
    pack_into("<II", image, unwind[0], unwind[1], unwind[2])
    for site in DECK_CALLS:
        offset = pe.get_offset_from_rva(site)
        image[offset:offset + 5] = relative_call(site, deck)
    offset = pe.get_offset_from_rva(WALK_SITE)
    image[offset:offset + 7] = relative_call(WALK_SITE, walk) + b"\x90\x90"
    append_uk_section(image, pe, content, origin, padding, tail)
    return walk, deck
