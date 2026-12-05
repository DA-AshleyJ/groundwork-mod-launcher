"""Exercise the 0.1.4.8 combined dealer's generated x64 routes without launching the game.

Requires pefile and Unicorn in the test environment. Pass the prepared shared
executable containing MAN, UK Aggregate Tipper and Volvo as the first argument.
"""

from pathlib import Path
from struct import pack, unpack
import sys

import pefile
from unicorn import Uc, UC_ARCH_X86, UC_MODE_64, UC_HOOK_CODE, UC_HOOK_MEM_UNMAPPED
from unicorn.x86_const import (
    UC_X86_REG_RAX, UC_X86_REG_RBP, UC_X86_REG_RBX, UC_X86_REG_RCX,
    UC_X86_REG_RDI, UC_X86_REG_RDX, UC_X86_REG_RIP, UC_X86_REG_R8, UC_X86_REG_R9, UC_X86_REG_RSP,
)

from verify_man_body_sales import verify_trailer_fleet


image_path = Path(sys.argv[1])
image = pefile.PE(str(image_path), fast_load=True)
base = image.OPTIONAL_HEADER.ImageBase
limit = base + image.OPTIONAL_HEADER.SizeOfImage
scratch = 0x2000000000
return_address = scratch + 0x1f000
formatter = 0x140078540


def run(site, stops, registers=None, writes=(), external_calls=None,
        native_calls=None, instruction_limit=256):
    external_calls = external_calls or {}
    native_calls = native_calls or {}
    cpu = Uc(UC_ARCH_X86, UC_MODE_64)
    cpu.mem_map(scratch, 0x20000)
    cpu.mem_write(scratch + 0x800, pack("<Q", return_address))
    cpu.reg_write(UC_X86_REG_RSP, scratch + 0x800)
    for register, value in (registers or {}).items():
        cpu.reg_write(register, value)
    for address, data in writes:
        cpu.mem_write(address, data)
    reached = []
    native_call_base = scratch + 0x1e000
    mock_addresses = {native_call_base + i * 16: callback
                      for i, callback in enumerate(external_calls.values())}
    imports = dict(zip(external_calls, mock_addresses, strict=True))
    for address in mock_addresses:
        cpu.mem_write(address, b"\xc3")

    def map_image(uc, access, address, size, value, user_data):
        page = address & ~0xfff
        if base <= page < limit:
            uc.mem_map(page, 4096)
            uc.mem_write(page, image.get_data(page-base, 4096).ljust(4096, b"\0"))
            for slot, function in imports.items():
                if page <= slot < page + 4096:
                    uc.mem_write(slot, pack("<Q", function))
            return True
        return False

    def stop_at(uc, address, size, user_data):
        if address in stops:
            reached.append(address)
            uc.emu_stop()
        elif address in mock_addresses:
            mock_addresses[address](uc)
        elif address in native_calls:
            native_calls[address](uc)
            stack = uc.reg_read(UC_X86_REG_RSP)
            resumed, = unpack("<Q", uc.mem_read(stack, 8))
            uc.reg_write(UC_X86_REG_RSP, stack + 8)
            uc.reg_write(UC_X86_REG_RIP, resumed)

    cpu.hook_add(UC_HOOK_MEM_UNMAPPED, map_image)
    cpu.hook_add(UC_HOOK_CODE, stop_at)
    cpu.emu_start(site, 0, count=instruction_limit)
    if len(reached) != 1:
        raise AssertionError(f"Missing expected continuation at entry {site:#x}")
    return cpu, reached[0]


def image_data(address, size):
    return image.get_data(address-base, size)


def literal(cpu):
    address = cpu.reg_read(UC_X86_REG_RDX)
    size = image_data(address, 1)[0]
    result = image_data(address+1, size+1)
    assert result[-1] == 0
    return result[:-1]


catalogue_site = 0x144c16ad3
catalogue_rva = catalogue_site+7+unpack("<i", image_data(catalogue_site+3, 4))[0]-base
catalogue_size, = unpack("<I", image_data(0x144c16c14, 4))
assert catalogue_size % 56 == 0
offer_rows = {}
for n in range(catalogue_size // 56):
    row = image.get_data(catalogue_rva+56*n, 56)
    offer_rows[(row[52], row[53])] = n

for kind, token, expected, photo in (
    (0xfd, 0x90, b"runtime-low-loader-0", "man-tipper-dealer.png"),
    (0xfc, 0x91, b"runtime-low-loader-1", "man-flatbed-dealer.png"),
):
    frame, order = scratch + 0x3000, scratch + 0x8000
    cpu, _ = run(0x144c3750f, [0x144c37515],
                 {UC_X86_REG_RCX: 1, UC_X86_REG_RBP: frame, UC_X86_REG_RDI: order},
                 [(frame + 0x19d7, bytes([kind]))])
    assert cpu.mem_read(order+0x11f0, 1) == bytes([token]), f"Wrong purchase subtype for {kind:#x}"

    if kind == 0xfd:
        cpu, _ = run(0x144b89a00, [formatter],
                     {UC_X86_REG_RCX: order, UC_X86_REG_R8: 2, UC_X86_REG_R9: kind})
        assert literal(cpu) == expected and cpu.reg_read(UC_X86_REG_RCX) == order
        cpu, _ = run(0x147503a92, [formatter], {UC_X86_REG_RCX: order, UC_X86_REG_R8: token})
        assert literal(cpu) == expected and cpu.reg_read(UC_X86_REG_RCX) == order

    cpu, _ = run(0x147503a98, [0x147503a9f], {UC_X86_REG_RBX: token})
    assert cpu.reg_read(UC_X86_REG_RBX) == 0, f"Wrong physics subtype for {kind:#x}"
    assert cpu.reg_read(UC_X86_REG_RAX) == 0x14B353078

    row = offer_rows[(2, kind)]
    descriptor = scratch+0xc000
    cpu, _ = run(0x143b55510, [0x143b55563],
                 {UC_X86_REG_R9: descriptor}, [(descriptor+1, bytes([kind]))])
    assert cpu.reg_read(UC_X86_REG_R9) == row, f"Wrong first texture binding for {kind:#x}"
    cpu, _ = run(0x143b5552b, [0x143b555b1], {UC_X86_REG_RBP: frame},
                 [(frame+0x38, pack("<Q", descriptor)), (descriptor+0x227, bytes([kind]))])
    assert cpu.reg_read(UC_X86_REG_R9) == row, f"Wrong second texture binding for {kind:#x}"
    if len(sys.argv) > 2:
        embedded = (Path(sys.argv[2]) / photo).read_bytes()
        assert image.__data__.find(embedded) >= 0, f"Missing embedded thumbnail: {photo}"
    print(f"{kind:#x} {expected.decode()}: same identity through purchase and delivery, physics subtype 0, texture row {row}")

cpu, _ = run(0x147503a98, [0x147503a9f], {UC_X86_REG_RBX: 0x81})
assert cpu.reg_read(UC_X86_REG_RBX) == 1, "UK Aggregate Tipper physics fallback changed"

# The MAN order gateway must leave the installed UK and stock platform selection
# intact, including the UK adapter's distinct subtype.
for kind, token in ((0xfe, 0x81), (0, 1)):
    cpu, _ = run(0x144c3750f, [0x144c37515],
                 {UC_X86_REG_RCX: 1, UC_X86_REG_RBP: frame, UC_X86_REG_RDI: order},
                 [(frame + 0x19d7, bytes([kind]))])
    assert cpu.mem_read(order + 0x11f0, 1) == bytes([token]), f"Purchase changed for subtype {kind:#x}"

# Exercise native collision searches for both pending and delivered IDs.
world_pointer = scratch + 0xa000
body_record = scratch + 0x12000
body_id = scratch + 0x18000
world = scratch + 0xc000
image.parse_data_directories(directories=[1])
iat = {imp.name: imp.address for dll in image.DIRECTORY_ENTRY_IMPORT for imp in dll.imports}


def body_fixtures(identities):
    values = [(world + 0x29f0, pack("<QQ", body_record, len(identities)))]
    for i, identity in enumerate(identities):
        address = body_id + 24 * i
        values += [(body_record + i * 0x238 + 0x48, pack("<QQ", address, len(identity))),
                   (address, identity)]
    return values


def rust_format(cpu):
    assert cpu.reg_read(UC_X86_REG_R8) == 0
    value = literal(cpu)
    result = cpu.reg_read(UC_X86_REG_RCX)
    temporary = scratch + 0x10000
    cpu.mem_write(temporary, value)
    cpu.mem_write(result, pack("<QQQ", len(value), temporary, len(value)))


def rust_compare(cpu):
    count = cpu.reg_read(UC_X86_REG_R8)
    left = bytes(cpu.mem_read(cpu.reg_read(UC_X86_REG_RCX), count))
    right = bytes(cpu.mem_read(cpu.reg_read(UC_X86_REG_RDX), count))
    cpu.reg_write(UC_X86_REG_RAX, ((left > right) - (left < right)) & 0xffff_ffff)


for kind, token, other, legacy, first, second in (
    (0xfc, 0x91, b"runtime-low-loader-0", b"runtime-low-loader-1",
     b"runtime-low-loader-A", b"runtime-low-loader-B"),
):
    for owned, expected in (
        ((), legacy),
        ((other, b"runtime-low-loader-2", b"runtime-platform-trailer-0"), legacy),
        ((other, legacy, b"runtime-platform-trailer-0"), first),
        ((other, legacy, first), second),
        ((other, first, second), legacy),
    ):
        pending_registers = {UC_X86_REG_RCX: order, UC_X86_REG_RDX: world,
                             UC_X86_REG_R8: 2, UC_X86_REG_R9: kind}
        delivery_registers = {UC_X86_REG_RCX: order, UC_X86_REG_RDX: world + 0x29e8,
                              UC_X86_REG_R8: token, UC_X86_REG_R9: world + 0x2878}
        for site, regs, stop in ((0x144b89a00, pending_registers, return_address),
                                 (0x147503a92, delivery_registers, 0x147503a97)):
            cpu, _ = run(
                site, [stop], regs, body_fixtures(owned),
                external_calls={iat[b"GetProcessHeap"]: lambda cpu: None,
                                iat[b"HeapFree"]: lambda cpu: None},
                native_calls={formatter: rust_format, 0x1493f790c: rust_compare},
                instruction_limit=1800,
            )
            _, address, count = unpack("<QQQ", cpu.mem_read(order, 24))
            assert bytes(cpu.mem_read(address, count)) == expected
    print(f"{kind:#x} preserves legacy and allocates two distinct additional body IDs in both routes")

for kind, category, existing, rejected in (
    (0xfd, 2, (), False),
    (0xfd, 2, (b"runtime-low-loader-1",), False),
    (0xfd, 2, (b"runtime-low-loader-0",), True),
    (0xfc, 2, (b"runtime-low-loader-1",), False),
    (0xfc, 2, tuple(b"runtime-low-loader-" + bytes([n]) for n in b"1ABCDEFGHIJKLMNOPQRSTUVWXYZ"), True),
    (0xfe, 2, (), False),
    (0xfd, 0, (), False),
):
    cpu, continuation = run(
        0x144c373ce, [0x144c373d3, 0x144b1b7e0],
        {UC_X86_REG_RCX: order, UC_X86_REG_RDX: category, UC_X86_REG_R8: kind,
         UC_X86_REG_RBP: frame, UC_X86_REG_R9: 45000},
        [(frame + 0x19d8, pack("<Q", world_pointer)), (world_pointer, pack("<Q", world)),
         *body_fixtures(existing)], instruction_limit=1800,
    )
    assert (continuation == 0x144c373d3) == rejected
    if rejected:
        assert cpu.reg_read(UC_X86_REG_RAX) == 0
    else:
        assert cpu.reg_read(UC_X86_REG_RCX) == order
        assert cpu.reg_read(UC_X86_REG_RDX) == category
        assert cpu.reg_read(UC_X86_REG_R8) == kind
        assert cpu.reg_read(UC_X86_REG_R9) == 45000

world = scratch + 0xc000
for offer, native in ((2, 9), (28, 15), (9, 9), (15, 15)):
    cpu, _ = run(0x147507798, [0x14750779e], {UC_X86_REG_RAX: order, UC_X86_REG_RBP: frame},
                 [(order + 0x11c8, bytes([offer])), (frame + 0x3290, pack("<Q", world)),
                  (world + 0x2e50, pack("<Q", 0))])
    assert cpu.reg_read(UC_X86_REG_RBX) & 0xff == native

assert (2, 0xfe) in offer_rows and (0, 28) in offer_rows and (0, 2) in offer_rows
print("Verified the MAN, Volvo, UK tipper and stock purchase routes in the same runtime")

if len(sys.argv) > 2:
    artwork = Path(sys.argv[2])
    assert image.__data__.find((artwork / "volvo-l120h-dealer.png").read_bytes()) >= 0
    cpu, _ = run(0x144c16c88, [0x144c16d6c], {UC_X86_REG_RBX: 28, UC_X86_REG_RDI: 0})
    assert cpu.reg_read(UC_X86_REG_RAX) == offer_rows[(0, 28)], "The Volvo card uses the wrong photo slot"
    print("The Volvo card selects its embedded dealer image")

# Execute the relocated UK pack bridge through the import table. Checking only
# the outgoing trailer kind misses a stale base-plus-offset Win32 import.
def verify_uk_pack_bridge(short_payload):
    calls = []
    glb = b"glTF" + pack("<II", 2, 20) + bytes(8)
    header = b"VOLVO001" + pack("<II", 16, len(glb))
    file_handle, heap_handle = 0x5112, 0x5113
    heap_buffer, result = scratch + 0x18000, scratch + 0x17000
    create_size = len(header + glb)

    def open_file(cpu):
        path = cpu.reg_read(UC_X86_REG_RCX)
        wide = bytearray()
        for offset in range(0, 128, 2):
            unit = cpu.mem_read(path + offset, 2)
            if unit == b"\0\0":
                break
            wide.extend(unit)
        assert wide.decode("utf-16-le").replace("\\", "/") == "assets/tipper-preview.pak"
        cpu.reg_write(UC_X86_REG_RAX, file_handle)

    def get_file_size(cpu):
        assert cpu.reg_read(UC_X86_REG_RCX) == file_handle
        info = cpu.reg_read(UC_X86_REG_R8)
        cpu.mem_write(info, pack("<QQII", create_size, create_size, 1, 0))
        cpu.reg_write(UC_X86_REG_RAX, 1)

    def read_file(cpu):
        assert cpu.reg_read(UC_X86_REG_RCX) == file_handle
        length = cpu.reg_read(UC_X86_REG_R8)
        current = header if length == len(header) else glb
        returned = len(current) - int(short_payload and length == len(glb))
        cpu.mem_write(cpu.reg_read(UC_X86_REG_RDX), current[:returned])
        cpu.mem_write(cpu.reg_read(UC_X86_REG_R9), pack("<I", returned))
        cpu.reg_write(UC_X86_REG_RAX, 1)

    def allocate(cpu):
        assert cpu.reg_read(UC_X86_REG_RCX) == heap_handle
        assert cpu.reg_read(UC_X86_REG_R8) == len(glb)
        cpu.reg_write(UC_X86_REG_RAX, heap_buffer)

    def free(cpu):
        assert cpu.reg_read(UC_X86_REG_RCX) == heap_handle
        assert cpu.reg_read(UC_X86_REG_R8) == heap_buffer
        cpu.reg_write(UC_X86_REG_RAX, 1)

    def close_file(cpu):
        assert cpu.reg_read(UC_X86_REG_RCX) == file_handle
        cpu.reg_write(UC_X86_REG_RAX, 1)

    handlers = {
        b"CreateFileW": open_file,
        b"GetFileInformationByHandleEx": get_file_size,
        b"ReadFile": read_file,
        b"CloseHandle": close_file,
        b"GetProcessHeap": lambda cpu: cpu.reg_write(UC_X86_REG_RAX, heap_handle),
        b"HeapAlloc": allocate,
        b"HeapFree": free,
    }
    image.parse_data_directories(directories=[1])
    iat = {entry.name: entry.address for dll in image.DIRECTORY_ENTRY_IMPORT for entry in dll.imports}

    def tracked(name, callback):
        def invoke(cpu):
            calls.append(name)
            callback(cpu)
        return invoke

    uk_code, = (part for part in image.sections if part.Name.rstrip(b"\x00") == b".ukcode")
    entry = bytes.fromhex("41bb010000004883ec7844885c2474")
    code = uk_code.get_data()
    assert code.count(entry) == 1, "Unable to identify the relocated UK file reader"
    address = base + uk_code.VirtualAddress + code.index(entry)
    cpu, _ = run(address, [return_address], {UC_X86_REG_RCX: result},
                 external_calls={iat[name]: tracked(name, callback) for name, callback in handlers.items()})
    expected = [b"CreateFileW", b"GetFileInformationByHandleEx", b"ReadFile",
                b"GetProcessHeap", b"HeapAlloc", b"ReadFile"]
    if short_payload:
        expected += [b"GetProcessHeap", b"HeapFree"]
        assert cpu.reg_read(UC_X86_REG_RAX) == 0
    else:
        assert cpu.mem_read(heap_buffer, len(glb)) == glb
        assert unpack("<QQQ", cpu.mem_read(result, 24)) == (len(glb), heap_buffer, len(glb))
    assert calls == expected + [b"CloseHandle"]


verify_uk_pack_bridge(short_payload=False)
verify_uk_pack_bridge(short_payload=True)
print("The UK tipper reads its pack through the relocated Win32 imports and cleans up a short read")
verify_trailer_fleet(run, scratch)
