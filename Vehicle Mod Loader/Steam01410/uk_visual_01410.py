
"""Apply the UK aggregate trailer's visual positions to the stock 0.1.4.10 renderer."""
from struct import iter_unpack, pack, pack_into

from keystone import KS_ARCH_X86, KS_MODE_64, Ks
import pefile

from uk_solver_01410 import append_uk_section, append_unwind_table, check_native_bed_phase, section_origin

SITE = 0x3AE1967
RESUME = 0x3AE1971
NAMED_RAMPS = 0x3AE1D9D
MERGE = 0x3AE2A57
PARENT = 0x3AE0990
STOCK = bytes.fromhex("4983f9170f842c040000")
NATIVE_NODE_DISPATCH = bytes.fromhex("0fb68630020000488d0dd0817606486304814801c84c8b8c24d8000000ffe0")
NATIVE_TRANSFORM_MERGE = bytes.fromhex("4c8b4424384c8b6c2468f3410f1045100f2ec60fb65c244f4c8b9424e8")


def apply_uk_visual(image, compiled, *, dada=False,man=False,tipper=False):
    pe = pefile.PE(data=image, fast_load=True)
    phase = next((s for s in pe.sections if s.Name.rstrip(b"\0") == b".ptodata"), None)
    if phase is None or not phase.Characteristics & 0x80000000 or phase.Misc_VirtualSize < 16:
        raise ValueError("Expected writable UK tipper phase storage")
    check_native_bed_phase(pe)
    def prior(site):
        from struct import unpack_from
        branch=pe.get_data(site,5)
        dest=site+5+unpack_from("<i",branch,1)[0]
        section=pe.get_section_by_rva(dest)
        if branch[0]!=233 or not section or section.Name.rstrip(bytes(1))!=b".ukcargo":
            raise ValueError("Expected an installed fleet visual adapter")
        return dest
    fallback=f"cmp r9, 0x17\nje {NAMED_RAMPS}\njmp {RESUME}"
    checks=[(MERGE-10,NATIVE_TRANSFORM_MERGE)]
    if dada and tipper:
        fallback=f"jmp {prior(SITE)}"
    else:
        checks.append((SITE,STOCK))
    if dada and man:
        prior(0x3AE148A)
    else:
        checks.append((0x3AE148A,NATIVE_NODE_DISPATCH))
    for address, expected in checks:
        if pe.get_data(address, len(expected)) != expected:
            raise ValueError(f"Unexpected Steam 0.1.4.10 trailer renderer at {address:#x}")

    dll = pefile.PE(data=compiled)
    if getattr(dll, "DIRECTORY_ENTRY_IMPORT", None) or getattr(dll, "DIRECTORY_ENTRY_BASERELOC", None):
        raise ValueError("The tipper visuals must be import-free and position-independent")
    body, = [symbol.address for symbol in dll.DIRECTORY_ENTRY_EXPORT.symbols
             if symbol.name == b"TipperVisualNode"]
    origin, padding, tail = section_origin(pe, image)
    content = bytearray(dll.get_memory_mapped_image())
    asm = Ks(KS_ARCH_X86, KS_MODE_64)
    bridge = origin + len(content)
    registers = ("rax", "rcx", "rdx", "r8", "r9", "r10")
    save = "\n".join(f"mov [rsp+{0x30+i*8}], {r}" for i, r in enumerate(registers))
    load = "\n".join(f"mov {r}, [rsp+{0x30+i*8}]" for i, r in enumerate(registers))
    save_sse = "\n".join(f"movups [rsp+{0x70+16*i}], xmm{i}" for i in range(6))
    load_sse = "\n".join(f"movups xmm{i}, [rsp+{0x70+16*i}]" for i in range(6))
    # A wheel returns 2 to adjust the renderer's local bind Z. The parent
    # frame starts at rsp+0x100 (return address and 0xf8 bytes of locals).
    wheel_input = """
        cmp eax, 2
        jne pose
        movss xmm0, [rsp+0xe8]
        movss [rsp+0x1a0], xmm0
        xor eax, eax
    pose:
    """ if dada else ""
    stub = bytearray(asm.asm(f"""
        sub rsp, 0xf8
        {save}
        {save_sse}
        mov rcx, rsi
        mov rdx, [rsp+0x160]
        mov r8, r9
        mov r9, [rsp+0x1c8]
        lea r10, [rip+0x55555555]
        mov [rsp+0x20], r10
        lea r10, [rsp+0xd0]
        mov [rsp+0x28], r10
        call {origin + body}
        {wheel_input}
        test eax,eax
        jz original
        movups xmm12, [rsp+0xd0]
        movq xmm6, [rsp+0xe0]
        movss xmm9, [rsp+0xe8]
    original:
        mov r11d, eax
        {load_sse}
        {load}
        add rsp, 0xf8
        ret
    """, bridge)[0])
    marker = pack("<I", 0x55555555)
    if stub.count(marker) != 1 or stub[:7] != bytes.fromhex("4881ecf8000000"):
        raise ValueError("Unexpected tipper visual assembler output")
    index = stub.index(marker)
    pack_into("<i", stub, index, phase.VirtualAddress + (4096 if dada else 0) - bridge - index - 4)
    content.extend(stub)
    trampoline = origin + len(content)
    entry = bytes(asm.asm(f"""
        call {bridge}
        test r11d,r11d
        mov r11, [rsp+0x58]
        jz stock
        mov r8, [rsp+0x38]
        mov r13, [rsp+0x68]
        jmp {MERGE}
    stock:
        {fallback}
    """, trampoline)[0])
    content.extend(entry)
    content.extend(bytes(-len(content) % 4))

    exception = pe.OPTIONAL_HEADER.DATA_DIRECTORY[3]
    parent, = (item for item in iter_unpack("<III", pe.get_data(exception.VirtualAddress, exception.Size))
               if item[0] == PARENT and item[0] < SITE < item[1])
    outer_frame = pe.get_data(parent[2], 4)[3:4]
    bridge_unwind = origin + len(content)
    content.extend(bytes.fromhex("0107020007011f00"))
    trampoline_unwind = origin + len(content)
    content.extend(bytes.fromhex("210000") + outer_frame + pack("<III", *parent))
    contacts=[]
    if dada:
        from man_flatbed_contacts_01410 import append_contacts
        from dada_runtime import append_cargo_fit
        contacts=append_contacts(image,pe,dll,content,origin,track=phase.VirtualAddress+4096+128,chain=man or tipper)
        contacts.append(append_cargo_fit(image, pe, dll, content, origin, phase.VirtualAddress+4096+128))
    fields = append_unwind_table(pe, dll, content, origin,
                                 [(bridge, bridge + len(stub), bridge_unwind),
                                  (trampoline, trampoline + len(entry), trampoline_unwind)]+contacts)
    pack_into("<II", image, *fields)
    at = pe.get_offset_from_rva(SITE)
    image[at:at + len(STOCK)] = (b"\xe9" + pack("<i", trampoline - SITE - 5)).ljust(len(STOCK), b"\x90")
    append_uk_section(image, pe, content, origin, padding, tail)
    return trampoline
