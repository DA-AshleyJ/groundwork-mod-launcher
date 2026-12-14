"""Drive the exact hitched MAN drawbar before native nested-cargo placement."""
import argparse
import json
from pathlib import Path
from struct import pack, pack_into, iter_unpack, unpack_from
from zipfile import ZipFile

from keystone import KS_ARCH_X86, KS_MODE_64, Ks
import pefile

from runtime.man_drag_hooklift import native_track_tables
from uk_solver_01410 import append_uk_section, append_unwind_table, relative_call

BIND_TRAILER = 0x790BBF0
REMOVE_EQUIPMENT = 0x7D56310
TERRAIN_HEIGHT = 0x7A40C40
NESTED_PLACE = 0x7906370
MACHINE_PLACE = 0x791CF40
DT_NATIVE = 0x6B50
WORLD_NATIVE = 0x6CC8
STATE_OFFSET = 0x20
STATE_END = STATE_OFFSET + 0xB8
NESTED_SITES = (
    (0x73F02CE, "488b85c86c0000488b88f8290000488b90002a0000c685d76c0000014c8b85c8680000",
     "90488b85c86c0000488d90b0220000"),
    (0x74001D5, "488b85c86c0000488b88f8290000488b90002a00008b85506c00008885d76c00004c8b85c8680000",
     "90488bb5c86c00004c8bb5c0680000"),
)


def apply_man_drag_actuator(image, compiled, track, *, hook_track=None, volume_refs=None):
    pe = pefile.PE(data=image, fast_load=True)
    equipment, = [item for item in pe.sections if item.Name.rstrip(b"\0") == b".gdstate"]
    if (not equipment.Characteristics & 0x80000000 or equipment.Misc_VirtualSize < STATE_END
            or any(pe.get_data(equipment.VirtualAddress + STATE_OFFSET + 0xA8, 16))):
        raise ValueError("Expected the Steam 0.1.4.10 Equipment state with drawbar reservation")
    state = equipment.VirtualAddress + STATE_OFFSET
    for site, before, after in NESTED_SITES:
        prefix, suffix = bytes.fromhex(before), bytes.fromhex(after)
        expected = prefix + relative_call(site, NESTED_PLACE) + suffix
        if pe.get_data(site - len(prefix), len(expected)) != expected:
            raise ValueError(f"Unexpected ground trailer placement call at {site:#x}")
    exe, = [s for s in pe.sections if s.contains_rva(NESTED_PLACE)]
    if not exe.contains_rva(MACHINE_PLACE):
        raise ValueError("Expected native trailer and vehicle cargo placement in .text")
    for site, expected in ((NESTED_PLACE, "5541574156415541545657534881ec78020000"),
                           (MACHINE_PLACE, "4157415641554154565755534881ec18020000"),
                           (0x73EAEBE, "0f298d506b0000"),
                           (0x7411B3A, "48898a68310000")):
        data = bytes.fromhex(expected)
        if pe.get_data(site, len(data)) != data:
            raise ValueError(f"Unexpected Steam drawbar solver instructions at {site:#x}")

    tail = pe.sections[-1]
    if (tail.Name.rstrip(b"\0") not in (b".gdealer", b".gwdial")
            or not tail.Characteristics & 0x20000000
            or tail.PointerToRawData + tail.SizeOfRawData != len(image)):
        raise ValueError("Apply after the Equipment menu and before appending another PE section")
    end = tail.VirtualAddress + tail.SizeOfRawData
    padding = -end % pe.OPTIONAL_HEADER.SectionAlignment
    origin = end + padding
    dll = pefile.PE(data=compiled)
    if getattr(dll, "DIRECTORY_ENTRY_IMPORT", None) or getattr(dll, "DIRECTORY_ENTRY_BASERELOC", None):
        raise ValueError("The drawbar actuator DLL must be import-free and position-independent")
    step, = [symbol.address for symbol in dll.DIRECTORY_ENTRY_EXPORT.symbols
             if symbol.name == b"ManDragStep"]
    content = bytearray(dll.get_memory_mapped_image())
    content.extend(bytes(-len(content) % 16))
    table_rva = origin + len(content)
    _, physical = native_track_tables(track)
    content.extend(physical)
    for row in iter_unpack("<8f", physical):
        if not (.5 <= sum(v * v for v in row[:4]) <= 1.5
                and all(-20 <= component <= 20 for component in row[4:7])):
            raise ValueError("Invalid local restraint pose in drawbar motion table")

    hook_exchange = cargo_finish = ""
    symbols = {0x11111111: state, 0x22222222: table_rva}
    if hook_track is not None:
        from vehicle_man import validate_hook_motion
        validate_hook_motion(hook_track)
        for site, signature in (
                (BIND_TRAILER, "4157415641554154565755534881ecc8000000"),
                (BIND_TRAILER+0x26, "4c8b79784c8ba180000000"),
                (REMOVE_EQUIPMENT, "5541574156415541545657534883ec58"),
                (REMOVE_EQUIPMENT+0xd9, "4638242f75f14a395c2f18"),
                (TERRAIN_HEIGHT, "4156565755534883ec60440f")):
            if pe.get_data(site,len(signature)//2).hex()!=signature:
                raise ValueError(f"Unexpected MAN drawbar exchange routine at {site:#x}")
        exchange, = [symbol.address for symbol in dll.DIRECTORY_ENTRY_EXPORT.symbols
                     if symbol.name == b"ManEquipmentTick"]
        tub, = [s.address for s in dll.DIRECTORY_ENTRY_EXPORT.symbols if s.name == b"ManTubStep"]
        if equipment.Misc_VirtualSize < STATE_OFFSET+0x1c8:
            raise ValueError("Missing Tarwick body exchange state")
        content.extend(bytes(-len(content) % 16))
        symbols[0x33333333] = origin + len(content)
        content.extend(hook_track)
        # Reuse the cargo pose scratch space before ManCargoBegin.
        symbols.update({0x11112222: table_rva, 0x11113333: BIND_TRAILER,
                        0x11114444: REMOVE_EQUIPMENT, 0x11115555: TERRAIN_HEIGHT})
        hook_exchange = f"""
        lea rax, [rip+0x11112222]
        mov [rsp+0x60],rax
        lea rax, [rip+0x11113333]
        mov [rsp+0x68],rax
        lea rax, [rip+0x11114444]
        mov [rsp+0x70],rax
        lea rax, [rip+0x11115555]
        mov [rsp+0x78],rax
        lea r9, [rsp+0x60]
        mov rcx, [rbp+{WORLD_NATIVE}]
        lea rdx, [rip+0x44444444]
        lea r8, [rip+0x33333333]
        call {origin+exchange}
        """
        symbols[0x44444444] = state
        begin, = [s.address for s in dll.DIRECTORY_ENTRY_EXPORT.symbols if s.name == b"ManCargoBegin"]
        symbols[0x55555555] = symbols[0x33333333]
        hook_exchange += f"""
        mov rcx,[rbp+{WORLD_NATIVE}]
        lea rdx,[rip+0x55555555]
        lea r8,[rsp+0x60]
        call {origin+begin}
        mov [rsp+0x80],rax
        """
        cargo_finish = f"""
        mov rcx,[rsp+0x80]
        test rcx,rcx
        jz cargo_done
        mov [rsp+0x48],rax
        movups [rsp+0x50],xmm0
        mov rax,[rbp+{WORLD_NATIVE}]
        mov rdx,[rax+0x2e50]
        mov r8,[rax+0x2e58]
        call {MACHINE_PLACE}
        mov rcx,[rsp+0x80]
        movups xmm0,[rsp+0x60]
        movups [rcx+0x178],xmm0
        mov rax,[rsp+0x70]
        mov [rcx+0x188],rax
        mov eax,[rsp+0x78]
        mov [rcx+0x190],eax
        mov rax,[rsp+0x48]
        movups xmm0,[rsp+0x50]
    cargo_done:
        """
    wrapper = origin + len(content)
    asm = Ks(KS_ARCH_X86, KS_MODE_64)
    code = bytearray(asm.asm(f"""
        sub rsp, 0x88
        mov [rsp+0x20], rcx
        mov [rsp+0x28], rdx
        mov [rsp+0x30], r8
        mov [rsp+0x38], r9
        mov rcx, [rbp+{WORLD_NATIVE}]
        lea rdx, [rip+0x11111111]
        lea r8, [rip+0x22222222]
        movss xmm3, [rbp+{DT_NATIVE}]
        call {origin + step}
        mov [rsp+0x40], rax
        {hook_exchange}
        mov rcx, [rsp+0x20]
        mov rdx, [rsp+0x28]
        mov r8, [rsp+0x30]
        mov r9, [rsp+0x38]
        call {NESTED_PLACE}
        mov rcx, [rsp+0x40]
        test rcx, rcx
        jz native_result
        mov [rsp+0x48], rax
        movups [rsp+0x50], xmm0
        mov rax, [rbp+{WORLD_NATIVE}]
        mov rdx, [rax+0x2e50]
        mov r8, [rax+0x2e58]
        call {MACHINE_PLACE}
        mov rax, [rsp+0x48]
        movups xmm0, [rsp+0x50]
    native_result:
        {cargo_finish}
        add rsp, 0x88
        ret
    """, wrapper)[0])
    if code[:7] != bytes.fromhex("4881ec88000000"):
        raise ValueError("Unexpected drawbar wrapper prologue")
    for signature, rva in symbols.items():
        offset = code.index(pack("<I", signature))
        pack_into("<i", code, offset, rva - (wrapper + offset + 4))
    content.extend(code)
    content.extend(bytes(-len(content) % 4))
    unwind = origin + len(content)
    content.extend(bytes.fromhex("0107020007011100"))
    entries = [(wrapper, wrapper + len(code), unwind)]
    if hook_track is not None:
        if volume_refs is not None:
            ref, = volume_refs
            offset = pe.get_offset_from_rva(ref)
            if image[offset-2:offset+4] != bytes.fromhex("8b0559586b4a"):
                raise ValueError("Unexpected Tarwick surface volume reference")
            pack_into("<i",image,offset,state+0x1c4-(ref+4))
        # Publish the volume after the native and optional UK soil solvers.
        # Earlier writes are reset by the stock bucket and bed totals.
        from uk_solver_01410 import BED_SITE, NATIVE_SOLVER, SOLVER_PREFIX, SOLVER_SUFFIX
        downstream = BED_SITE + 5 + unpack_from("<i",pe.get_data(BED_SITE+1,4))[0]
        signature = SOLVER_PREFIX + relative_call(BED_SITE,downstream) + SOLVER_SUFFIX[:1]  # PTO owns the next branch
        if pe.get_data(BED_SITE-len(SOLVER_PREFIX),len(signature)) != signature:
            raise ValueError("Unexpected native cargo dispatch")
        if downstream != NATIVE_SOLVER:
            section = pe.get_section_by_rva(downstream)
            if section is None or section.Name.rstrip(bytes(1)) != b".ukcargo":
                raise ValueError("Unknown cargo solver")
        post = origin + len(content)
        final = bytearray(asm.asm(f"""
            sub rsp,0x68
            mov [rsp+0x20],rdx
            movss [rsp+0x28],xmm2
            call {downstream}
            mov [rsp+0x30],rax
            movups [rsp+0x40],xmm0
            mov rcx,[rsp+0x20]
            lea rdx,[rip+0x66666666]
            lea r8,[rip+0x77777777]
            movss xmm3,[rsp+0x28]
            call {origin+tub}
            mov rax,[rsp+0x30]
            movups xmm0,[rsp+0x40]
            add rsp,0x68
            ret
        """,post)[0])
        for marker, dest in ((0x66666666,state),(0x77777777,symbols[0x33333333])):
            offset = final.index(pack("<I",marker))
            pack_into("<i",final,offset,dest-(post+offset+4))
        content.extend(final)
        content.extend(bytes(-len(content)%4))
        entries.append((post,post+len(final),origin+len(content)))
        content.extend(bytes.fromhex("0104010004c20000"))
        offset = pe.get_offset_from_rva(BED_SITE)
        image[offset:offset+5] = relative_call(BED_SITE,post)
    directory = append_unwind_table(pe, dll, content, origin, entries)
    pack_into("<II", image, *directory)
    for site, _, _ in NESTED_SITES:
        offset = pe.get_offset_from_rva(site)
        image[offset:offset + 5] = relative_call(site, wrapper)
    append_uk_section(image, pe, content, origin, padding, tail)
    return wrapper


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("candidate", type=Path)
    parser.add_argument("package", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with ZipFile(args.package) as package:
        track = json.loads(package.read("drawbar/motion.json"))
    image = bytearray(args.candidate.read_bytes())
    wrapper = apply_man_drag_actuator(
        image, Path(__file__).with_name("man_drag_actuator.dll").read_bytes(), track)
    args.output.write_bytes(image)
    print(f"Drawbar physical actuator at {wrapper:#x}")


if __name__ == "__main__":
    main()
