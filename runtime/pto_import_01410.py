"""Link the local shared Groundwork PTO runtime to a Steam 0.1.4.10 build."""

from struct import pack_into

import pefile

from runtime.pto_gameplay_gate import reserve_gameplay_view


PTO_DLL = b"GroundworkPTO.dll"
PTO_EXPORTS = (b"GroundworkHookliftPtoView", b"GroundworkTipperPhaseWithCargoView",
               b"GroundworkTipperRadialPto", b"GroundworkTipperStick")


def align(value, alignment):
    return (value + alignment - 1) & -alignment


def install_pto_imports(image, *, hooklift=True, tipper=True):
    """Use reserved PTO data for the import table and preserve the native IAT."""
    exports = (PTO_EXPORTS[:1] if hooklift else ()) + (PTO_EXPORTS[1:] if tipper else ())
    if not exports:
        raise ValueError("No PTO features are selected")
    pe = pefile.PE(data=image, fast_load=True)
    pe.parse_data_directories(directories=[1])
    optional = pe.OPTIONAL_HEADER
    state = next(section for section in pe.sections if section.Name.rstrip(b"\0") == b".ptodata")
    data_offset = 0x420
    if (not state.Characteristics & 0x80000000
            or state.SizeOfRawData < data_offset
            or state.Misc_VirtualSize > data_offset
            or optional.DATA_DIRECTORY[11].Size
            or any(entry.dll.lower() == PTO_DLL.lower() for entry in pe.DIRECTORY_ENTRY_IMPORT)):
        raise ValueError("Unexpected Groundwork import layout")

    descriptors = b"".join(entry.struct.__pack__() for entry in pe.DIRECTORY_ENTRY_IMPORT)
    directory_size = len(descriptors) + 40
    lookup = align(directory_size, 8)
    table_size = 8 * (len(exports) + 1)
    iat = lookup + table_size
    dll_name = iat + table_size
    data = bytearray(dll_name)
    data.extend(PTO_DLL + b"\0")
    origin = state.VirtualAddress + data_offset
    data[:len(descriptors)] = descriptors
    pack_into("<5I", data, len(descriptors), origin + lookup, 0, 0, origin + dll_name,
              origin + iat)
    symbols = {}
    for index, symbol in enumerate(exports):
        data.extend(bytes(len(data) % 2))
        hint_name = origin + len(data)
        data.extend(b"\0\0" + symbol + b"\0")
        pack_into("<Q", data, lookup + index * 8, hint_name)
        pack_into("<Q", data, iat + index * 8, hint_name)
        symbols[symbol.decode("ascii")] = origin + iat + index * 8

    limit = data_offset + len(data)
    raw = state.PointerToRawData + data_offset
    if (limit > state.SizeOfRawData or limit > optional.SectionAlignment
            or raw + len(data) > len(image) or any(image[raw:raw + len(data)])):
        raise ValueError("No room for the Groundwork PTO import table")
    view = reserve_gameplay_view(pe, image)
    imports = optional.DATA_DIRECTORY[1]
    pack_into("<II", image, imports.get_file_offset(), origin, directory_size)
    pack_into("<I", image, state.get_field_absolute_offset("Misc_VirtualSize"), limit)
    image[raw:raw + len(data)] = data
    return symbols, view
