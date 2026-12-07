"""Build a private per-machine model-routing probe for Steam 0.1.4.8."""

import argparse
from hashlib import file_digest
from pathlib import Path
import re
import struct
from tempfile import TemporaryDirectory

from runtime.build_volvo_override import ADDITIVE_MODEL_KEY, STEAM_0148, aligned, build, pefile
from keystone import Ks, KS_ARCH_X86, KS_MODE_64


MODEL_RESOLVER = 0x4A82DB0
STOCK_PROLOGUE = bytes.fromhex("4157415641554154")
FLEET_POINTER = 0x2E48
FLEET_COUNT = 0x2E50
RECORD_SIZE = 0x620
SPAWN_ID_POINTER = 8
SPAWN_ID_LENGTH = 0x10
RECORD_KIND = 0x616
WL19_KIND = 15
FALLBACK_UNWIND = bytes.fromhex("0108040008c006d004e002f0")
PROFILE_OFFSET = 0x3C0
ISOLATED_PROFILE = b"groundwork-vlv-probe"
STOCK_PROFILE = b"groundwork-simulator"
PROFILE_STRING = 0x9E8C4AE
PROFILE_ARGUMENTS = (0x4DAA2B5, 0x4DAA2CC)
CLOUD_APP_ENABLED = 0x93F6821
CLOUD_APP_IAT = 0x97F9F18


def assemble(source, address):
    return bytes(Ks(KS_ARCH_X86, KS_MODE_64).asm(source, address)[0])


def selector_code(address, stock_entry, spawn_id):
    """Windows x64 leaf with the original model resolver's output convention."""
    if not re.fullmatch(rb"runtime-spawn-[0-9]+-[a-z0-9-]{1,35}", spawn_id):
        raise ValueError("Expected a native dealer spawn ID")
    if len(spawn_id) > 64:
        raise ValueError("The dealer spawn ID is too long")

    comparisons = []
    for offset, value in enumerate(spawn_id):
        comparisons.append(f"cmp byte ptr [r10+{offset}], {value}\njne unchanged")
    match_spawn_id = "\n".join(comparisons)

    return assemble(f"""
        cmp r8, qword ptr [rdx+{FLEET_COUNT}]
        jae unchanged
        imul r9, r8, {RECORD_SIZE}
        add r9, qword ptr [rdx+{FLEET_POINTER}]
        cmp byte ptr [r9+{RECORD_KIND}], {WL19_KIND}
        jne unchanged
        cmp qword ptr [r9+{SPAWN_ID_LENGTH}], {len(spawn_id)}
        jne unchanged
        mov r10, qword ptr [r9+{SPAWN_ID_POINTER}]
        test r10, r10
        jz unchanged
        {match_spawn_id}
        lea rax, [rip + model_key]
        mov qword ptr [rcx], rax
        mov qword ptr [rcx+8], {len(ADDITIVE_MODEL_KEY)}
        mov dword ptr [rcx+16], 0x3f800000
        ret
    unchanged:
        jmp {stock_entry}
    model_key:
        .ascii "{ADDITIVE_MODEL_KEY}"
    """, address)


def add_selector(input_path, output_path, spawn_id):
    data = bytearray(input_path.read_bytes())
    pe = pefile.PE(data=data, fast_load=True)
    optional = pe.OPTIONAL_HEADER
    base = optional.ImageBase
    site = pe.get_offset_from_rva(MODEL_RESOLVER)
    if data[site:site+len(STOCK_PROLOGUE)] != STOCK_PROLOGUE:
        raise ValueError("Unexpected prototype resolver prologue")
    tail = pe.sections[-1]
    if (tail.Name.rstrip(b"\0") != b".volvo"
            or tail.PointerToRawData + tail.SizeOfRawData != len(data)):
        raise ValueError("Expected the private model reader as the final PE section")

    code_rva = tail.VirtualAddress + tail.SizeOfRawData
    fallback_rva = code_rva + 0x400
    code = selector_code(base + code_rva, base + fallback_rva, spawn_id)
    if len(code) > PROFILE_OFFSET or PROFILE_OFFSET + len(ISOLATED_PROFILE) > fallback_rva - code_rva:
        raise ValueError("The model selector exceeds the reserved range")
    if len(ISOLATED_PROFILE) != len(STOCK_PROFILE):
        raise ValueError("The private profile must fit the native path arguments")

    def patch_at(rva, original, replacement):
        position = pe.get_offset_from_rva(rva)
        if len(original) != len(replacement) or data[position:position+len(original)] != original:
            raise ValueError(f"Unexpected instruction bytes at {rva:#x}")
        data[position:position+len(original)] = replacement

    if pe.get_data(PROFILE_STRING, len(STOCK_PROFILE)) != STOCK_PROFILE:
        raise ValueError("Unexpected stock profile name")
    # The two arguments construct the app's private local and roaming paths.
    for rva in PROFILE_ARGUMENTS:
        instruction = b"\x48\x8d\x15"
        original = instruction + struct.pack("<i", PROFILE_STRING - rva - 7)
        replacement = instruction + struct.pack("<i", code_rva + PROFILE_OFFSET - rva - 7)
        patch_at(rva, original, replacement)
    # Disable the app's Cloud worker only in the probe executable.
    cloud_thunk = b"\xff\x25" + struct.pack("<i", CLOUD_APP_IAT - CLOUD_APP_ENABLED - 6)
    patch_at(CLOUD_APP_ENABLED, cloud_thunk, bytes.fromhex("31c0c3909090"))

    resume = base + MODEL_RESOLVER + len(STOCK_PROLOGUE)
    fallback = STOCK_PROLOGUE + assemble(f"jmp {resume}", base + fallback_rva + len(STOCK_PROLOGUE))
    prefix = code.ljust(PROFILE_OFFSET, b"\0") + ISOLATED_PROFILE
    prefix = prefix.ljust(fallback_rva - code_rva, b"\0") + fallback
    unwind_offset = aligned(len(prefix), 4)
    exception = optional.DATA_DIRECTORY[3]
    table = pe.get_data(exception.VirtualAddress, exception.Size)
    if not table or len(table) % 12:
        raise ValueError("Unexpected native exception table")
    table_offset = unwind_offset + len(FALLBACK_UNWIND)
    table += struct.pack("<III", fallback_rva, fallback_rva + len(fallback),
                         code_rva + unwind_offset)
    body = prefix.ljust(unwind_offset, b"\0") + FALLBACK_UNWIND + table

    raw_size = aligned(len(body), optional.FileAlignment)
    struct.pack_into("<I", data, tail.get_field_absolute_offset("Misc_VirtualSize"),
                     tail.SizeOfRawData + len(body))
    struct.pack_into("<I", data, tail.get_field_absolute_offset("SizeOfRawData"),
                     tail.SizeOfRawData + raw_size)
    struct.pack_into("<I", data, optional.get_field_absolute_offset("SizeOfImage"),
                     aligned(code_rva + len(body), optional.SectionAlignment))
    struct.pack_into("<I", data, optional.get_field_absolute_offset("SizeOfCode"),
                     optional.SizeOfCode + raw_size)
    struct.pack_into("<II", data, exception.get_file_offset(), code_rva + table_offset, len(table))
    patch = assemble(f"jmp {base+code_rva}", base+MODEL_RESOLVER)
    data[site:site+len(STOCK_PROLOGUE)] = patch.ljust(len(STOCK_PROLOGUE), b"\x90")
    data.extend(body.ljust(raw_size, b"\0"))
    with output_path.open("xb") as output:
        output.write(data)


def build_probe(stock, output, spawn_id):
    with stock.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != STEAM_0148:
            raise ValueError("The selector requires the verified Steam 0.1.4.8 executable")
    with TemporaryDirectory(dir=output.parent, ignore_cleanup_errors=True) as temp:
        base_exe = Path(temp) / "reader.exe"
        build(stock, base_exe, additive=True)
        add_selector(base_exe, output, spawn_id)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("spawn_id")
    args = parser.parse_args()
    build_probe(args.stock, args.output, args.spawn_id.encode("ascii"))


if __name__ == "__main__":
    main()
