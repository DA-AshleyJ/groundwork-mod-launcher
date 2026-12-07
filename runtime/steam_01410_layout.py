"""Groundwork Steam build 27121279. Only the checked input image is accepted."""
from hashlib import file_digest, sha256
from pathlib import Path
from struct import pack, pack_into
import re

import pefile


GAME_SHA256 = "42902de1416fbb225e088c0eee89552fab25c6661b263afd94cbc5ceaf68ed7f"
GAME_VERSION = "0.1.4.10"
SAVE_ARGUMENTS = (0x4def1c5, 0x4def1dc)
STOCK_SAVE_NAME = b"groundwork-simulator"
STOCK_SAVE_NAME_RVA = 0x9f0cdc6
STOCK_RDATA_SIZE = 0x30c8de4


def fleet_save_profile(mod_ids):
    identity = "|".join([GAME_VERSION, *sorted(set(mod_ids))])
    return "gws-map-" + sha256(identity.encode("ascii")).hexdigest()[:12]


def verify_stock(path: Path) -> None:
    with path.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != GAME_SHA256:
            raise ValueError("Expected Groundwork Steam build 27121279.")


def isolate_profile(source: Path, target: Path, profile: str) -> None:
    """Give both native save directory arguments a fresh private profile."""
    if not re.fullmatch(r"gws-map-[a-f0-9]{12}", profile):
        raise ValueError("Invalid Groundwork profile.")
    verify_stock(source)
    image = bytearray(source.read_bytes())
    pe = pefile.PE(data=image, fast_load=True)
    section = next(s for s in pe.sections if s.Name.rstrip(b"\0") == b".rdata")
    length = len(STOCK_SAVE_NAME)
    dest = section.VirtualAddress + section.Misc_VirtualSize
    file_dest = section.PointerToRawData + section.Misc_VirtualSize
    if (pe.get_data(STOCK_SAVE_NAME_RVA, length) != STOCK_SAVE_NAME
            or section.Misc_VirtualSize + length > section.SizeOfRawData
            or any(image[file_dest:file_dest + length])):
        raise ValueError("Groundwork save profile storage changed.")
    for rva in SAVE_ARGUMENTS:
        pos = pe.get_offset_from_rva(rva)
        expected = b"\x48\x8d\x15" + pack("<i", STOCK_SAVE_NAME_RVA - rva - 7)
        if image[pos:pos + len(expected)] != expected:
            raise ValueError(f"Groundwork save profile reference changed at {rva:#x}.")
        pack_into("<i", image, pos + 3, dest - rva - 7)
    image[file_dest:file_dest + length] = profile.encode("ascii")
    pack_into("<I", image, section.get_field_absolute_offset("Misc_VirtualSize"),
              section.Misc_VirtualSize + length)
    with target.open("xb") as output:
        output.write(image)


def matches_stock_or_isolated(image, pe) -> bool:
    """Check the stock file or a file changed only by isolate_profile."""
    if pe.sections[0].Misc_VirtualSize != 0x98760ab:
        return False
    section = next(s for s in pe.sections if s.Name.rstrip(b"\0") == b".rdata")
    if section.Misc_VirtualSize == STOCK_RDATA_SIZE:
        return sha256(image).hexdigest() == GAME_SHA256
    length = len(STOCK_SAVE_NAME)
    if section.Misc_VirtualSize != STOCK_RDATA_SIZE + length:
        return False
    file_dest = section.PointerToRawData + STOCK_RDATA_SIZE
    data_rva = section.VirtualAddress + STOCK_RDATA_SIZE
    if not re.fullmatch(rb"gws-map-[a-f0-9]{12}", image[file_dest:file_dest + length]):
        return False
    reverted = [(file_dest, bytes(length)),
                (section.get_field_absolute_offset("Misc_VirtualSize"), pack("<I", STOCK_RDATA_SIZE))]
    for rva in SAVE_ARGUMENTS:
        offset = pe.get_offset_from_rva(rva)
        if image[offset:offset + 7] != b"\x48\x8d\x15" + pack("<i", data_rva - rva - 7):
            return False
        reverted.append((offset + 3, pack("<i", STOCK_SAVE_NAME_RVA - rva - 7)))
    pieces = memoryview(image)
    digest = sha256()
    begin = 0
    for offset, original in sorted(reverted):
        digest.update(pieces[begin:offset])
        digest.update(original)
        begin = offset + len(original)
    digest.update(pieces[begin:])
    return digest.hexdigest() == GAME_SHA256
