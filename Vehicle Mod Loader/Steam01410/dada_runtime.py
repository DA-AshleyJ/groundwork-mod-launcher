"""Private per-trailer slide state for the verified Steam fleet."""
from hashlib import sha256
from struct import pack_into
import pefile
from drawbar_calibration_01410 import STOCK_ROW, STOCK_ROW_SHA256

def reserve(image,phase,standalone):
    pe=pefile.PE(data=image,fast_load=True)
    pe.parse_data_directories(directories=[1])
    imports={i.name:i.address-pe.OPTIONAL_HEADER.ImageBase for m in pe.DIRECTORY_ENTRY_IMPORT for i in m.imports}
    required={b"GetAsyncKeyState":159875512,b"GetCurrentProcessId":159877664,
              b"GetForegroundWindow":159875240,b"GetWindowThreadProcessId":159875408}
    stock=pe.get_data(STOCK_ROW,148)
    area=pe.get_section_by_rva(phase)
    if (area.SizeOfRawData<12288 or area.Misc_VirtualSize>4096 or sha256(stock).hexdigest()!=STOCK_ROW_SHA256
            or any(imports.get(key)!=v for key,v in required.items())):
        raise ValueError("Unexpected Redmere trailer calibration or runtime")
    raw=area.PointerToRawData
    if standalone:
        image[raw+0x3e0:raw+0x3e8]=b"PTOGAME2"
    pack_into("<I",image,area.get_field_absolute_offset("Misc_VirtualSize"),12288)
    pack_into("<I",image,raw+4096+124,phase+4096+128)
    for index in range(28):
        offset=raw+4096+2048+160*index
        image[offset:offset+148]=stock


def append_cargo_fit(image, pe, dll, content, origin, state):
    """The HUD, candidate selection and restraint writer share this query."""
    from struct import pack, pack_into
    from keystone import Ks, KS_ARCH_X86, KS_MODE_64
    from uk_solver_01410 import relative_call

    native = 0x791A380
    callers = (0x3AF8D0F, 0x58544D3, 0x585B2C5, 0x7425592,
               0x742577C, 0x7429C61, 0x791C87F, 0x7C5E925)
    entry, = [symbol.address for symbol in dll.DIRECTORY_ENTRY_EXPORT.symbols
              if symbol.name == b"DadaCargoFit"]
    address = origin + len(content)
    asm = Ks(KS_ARCH_X86, KS_MODE_64)
    stub = bytearray(asm.asm(f"""
        sub rsp,0x38
        mov [rsp+0x20],rdx
        mov [rsp+0x28],r8
        mov [rsp+0x30],rcx
        call {native}
        mov rdx,[rsp+0x20]
        mov r8,[rsp+0x28]
        mov rcx,[rsp+0x30]
        lea r9,[rip+0x11223344]
        call {origin+entry}
        add rsp,0x38
        ret
    """, address)[0])
    patch = stub.index(pack("<I", 0x11223344))
    pack_into("<i", stub, patch, state-address-patch-4)
    for site in callers:
        offset = pe.get_offset_from_rva(site)
        if image[offset:offset+5] != relative_call(site, native):
            raise ValueError(f"Unexpected native cargo fit query at {site:#x}")
        image[offset:offset+5] = relative_call(site, address)
    content.extend(stub)
    content.extend(bytes(-len(content) % 4))
    unwind = origin + len(content)
    content.extend(bytes.fromhex("0104010004620000"))
    return address, address+len(stub), unwind
