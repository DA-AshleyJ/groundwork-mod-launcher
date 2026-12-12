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
        raise ValueError("Unexpected Dada trailer calibration or runtime")
    raw=area.PointerToRawData
    if standalone:
        image[raw+0x3e0:raw+0x3e8]=b"PTOGAME2"
    pack_into("<I",image,area.get_field_absolute_offset("Misc_VirtualSize"),12288)
    pack_into("<I",image,raw+4096+124,phase+4096+128)
    for index in range(28):
        offset=raw+4096+2048+160*index
        image[offset:offset+148]=stock
