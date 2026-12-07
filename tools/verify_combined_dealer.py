"""Exercise the 0.1.4.8 combined dealer's generated x64 routes without launching the game.

Requires pefile and Unicorn in the test environment. Pass the prepared shared
executable containing MAN, UK Aggregate Tipper and Volvo as the first argument.
"""

from pathlib import Path
from struct import iter_unpack, pack, unpack
import sys

import pefile
from unicorn import Uc, UC_ARCH_X86, UC_MODE_64, UC_HOOK_CODE, UC_HOOK_MEM_UNMAPPED
from unicorn.x86_const import (
    UC_X86_REG_RAX, UC_X86_REG_RBP, UC_X86_REG_RBX, UC_X86_REG_RCX,
    UC_X86_REG_RDI, UC_X86_REG_RDX, UC_X86_REG_RIP, UC_X86_REG_RSI, UC_X86_REG_R8, UC_X86_REG_R9,
    UC_X86_REG_R12, UC_X86_REG_R14, UC_X86_REG_R15, UC_X86_REG_RSP,
    UC_X86_REG_XMM0, UC_X86_REG_XMM1, UC_X86_REG_XMM3, UC_X86_REG_XMM11, UC_X86_REG_XMM15,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from runtime.build_man_body_orders import DRAWBAR_TOKEN
from runtime.man_wagon_drag import DRAWBAR_ID
from runtime.man_light_routing import GRILLE_CELLS, LAMP_RECORD, LED_COUNT, LED_FIRST, LED_RIGHT_FIRST, private_lamp_records
from runtime.pto_gameplay_gate import SIGNATURE as PTO_GAMEPLAY_SIGNATURE, SITES as PTO_GAMEPLAY_SITES, VIEW_OFFSET
from runtime.vehicle_dealer_ids import MAN_DRAWBAR_DEALER_ID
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
    mapped_pages = set()
    for address, data in writes:
        if base <= address < limit:
            for page in range(address & ~0xfff, (address + len(data) + 4095) & ~0xfff, 4096):
                if page not in mapped_pages:
                    map_image(cpu, None, page, 4096, None, None)
                    mapped_pages.add(page)
        cpu.mem_write(address, data)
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


def verify_man_pickup():
    frame, fleet, body = scratch + 0x3000, scratch + 0xc000, scratch + 0x14000
    name, owner = scratch + 0x15000, scratch + 0x15100
    settings = [
        (frame + 0x6b40, pack("<Q", fleet)),
        (frame + 0x6b10, pack("<Q", 1)),
        (frame + 0x1a0, pack("<Q", 1)),
        (fleet + 0x616, b"\x09"),
        (body + 0x48, pack("<QQ", name, 20)),
        (body + 0x230, b"\x00"),
    ]
    for site, enter, wait in (
        (0x147380b57, 0x147380c32, 0x147380b6f),
        (0x14789b535, 0x14789b542, 0x14789b5b0),
    ):
        for body_id, owner_id, coupled, mode, gap, advance in (
            (b"runtime-low-loader-0", b"hooklift-probe-truck", 1, 5, .89, True),
            (b"runtime-low-loader-A", b"hooklift-probe-truck", 1, 5, 1.26, True),
            (b"runtime-low-loader-1", b"hooklift-probe-truck", 1, 5, 2.01, False),
            (b"runtime-low-loader-0", b"hooklift-probe-truck", 0, 5, .89, False),
            (b"runtime-low-loader-0", b"hooklift-probe-truck", 1, 4, .89, False),
            (b"runtime-low-loader-0", b"runtime-spawn-8-k440", 1, 5, .89, False),
            (b"runtime-low-loader-2", b"hooklift-probe-truck", 1, 5, .89, False),
            (b"runtime-low-loader-2", b"hooklift-probe-truck", 1, 5, .59, True),
        ):
            _, reached = run(site, [enter, wait], {
                UC_X86_REG_RBP: frame, UC_X86_REG_R12: fleet, UC_X86_REG_RDI: body,
                UC_X86_REG_R15: body, UC_X86_REG_XMM0: unpack("<I", pack("<f", gap))[0],
            }, settings + [
                (body, pack("<QQ", coupled, 0)),
                (body + 0x232, bytes([mode])),
                (name, body_id), (owner, owner_id),
                (fleet + 8, pack("<QQ", owner, len(owner_id))),
            ])
            assert (reached == enter) == advance, (site, body_id, owner_id, mode, gap)
    print("Both MAN loading steps accept the reported offset and preserve stock trailer limits")


def verify_man_lamps():
    fixture_map = scratch + 0x1b000
    stock_config = scratch + 0x1d000
    identity = b"hooklift-probe-truck"
    configured = private_lamp_records((image_path.parent / "assets/vehicle-lights.ron").read_bytes())
    beacons = [fixture for fixture in LAMP_RECORD.iter_unpack(configured) if fixture[-3] == 3]
    assert len(beacons) == LED_COUNT and all(fixture[-1] == 0 for fixture in beacons)
    beacon_slice = b"".join(LAMP_RECORD.pack(*fixture) for fixture in beacons)
    for mode, expected in ((0, b"OFF"), (3, b"BEACONS")):
        cpu, _ = run(0x144759e80, [return_address], {
            UC_X86_REG_RCX: mode, UC_X86_REG_RDX: stock_config, UC_X86_REG_R8: len(beacons),
        }, [(stock_config, beacon_slice)], instruction_limit=1024)
        assert image_data(cpu.reg_read(UC_X86_REG_RAX), cpu.reg_read(UC_X86_REG_RDX)) == expected
    # The engine normalises recognised vehicle names when loading the RON.
    # Reproduce that catalogue without an entry for the private MAN identity.
    text_pointer = fixture_map + 0x300
    setup = [
        (fixture_map + 0x21a, pack("<H", 1)),
        (text_pointer, b"k440"),
        (fixture_map + 8, pack("<QQQ", 4, text_pointer, 4)),
        (fixture_map + 0x118, pack("<QQ", stock_config, 6)),
    ]
    frame, world = scratch + 0x3000, scratch + 0xc000
    record, name, model = scratch + 0x11000, scratch + 0x12000, scratch + 0x13000
    for is_man, path in (
        (True, b"models/manhl.glb"),
        (True, b"models/manhl.bc7.glb"),
        (False, b"models/dt-88.glb"),
        (False, b"models/dt-88.bc7.glb"),
    ):
        spawn = identity if is_man else b"runtime-spawn-8-k440"
        values = setup + [
            (model, path), (frame + 0x7f0, pack("<Q", model)),
            (frame + 0x730, pack("<Q", world)),
            (frame + 0x806, bytes([is_man])),
            (world + 0x2e48, pack("<QQ", record, 1)),
            (record + 8, pack("<QQ", name, len(spawn))),
            (name, spawn),
        ]
        registers = {UC_X86_REG_RCX: fixture_map, UC_X86_REG_RDX: 0, UC_X86_REG_R8: 9,
                     UC_X86_REG_RBP: frame, UC_X86_REG_R15: len(path),
                     UC_X86_REG_R12: 0, UC_X86_REG_R14: world, UC_X86_REG_RSI: 0}
        for site in (0x14474041b, 0x14474a419, 0x1446d6c73, 0x144b07662):
            cpu, _ = run(site, [site + 5], registers, values,
                         native_calls={0x1493f790c: rust_compare}, instruction_limit=1000)
            pointer = cpu.reg_read(UC_X86_REG_RAX)
            if is_man:
                assert image_data(pointer, len(configured)) == configured
            else:
                assert pointer == stock_config
            assert cpu.reg_read(UC_X86_REG_RDX) == (len(configured) // LAMP_RECORD.size if is_man else 6)
    print("MAN lamp rendering and input select its own fixtures; stock K440 retains its lights")
    verify_man_led_strobes(beacons)


def verify_man_led_strobes(beacons):
    frame = scratch + 0x3000
    clock = scratch + 0x9000
    assert [record[0] for record in beacons] == list(range(LED_FIRST, LED_FIRST + LED_COUNT))
    for roof in (0, 1 + GRILLE_CELLS):
        beacon = beacons[roof]
        cells = beacons[roof + 1:roof + 1 + GRILLE_CELLS]
        assert abs(abs(beacon[1]) - 0.82728) < 1e-5 and abs(beacon[2] - 3.077) < 1e-5
        assert all(abs(abs(b[1] - a[1]) - 0.021) < 1e-6 for a, b in zip(cells, cells[1:]))
        assert all(beacon[1] * cell[1] > 0 and abs(cell[2] - 1.465) < 1e-5 for cell in cells)
        assert abs(abs((cells[0][1] + cells[-1][1]) / 2) - 0.55) < 1e-5
        assert all(a[3] > b[3] for a, b in zip(cells, cells[1:]))
    for identity in (5, LED_FIRST, LED_FIRST + 1, LED_RIGHT_FIRST, LED_RIGHT_FIRST + GRILLE_CELLS):
        grille = identity not in (5, LED_FIRST, LED_RIGHT_FIRST)
        fixture = [(frame + 0x2a0, pack("<Q", identity)), (frame + 0x2cd, b"\x03")]
        stock_offset, = unpack("<Q", pack("<ff", 0.04993, 0.04013))
        cpu, _ = run(0x1447458a2, [0x1447458a8], {
            UC_X86_REG_RBP: frame, UC_X86_REG_RAX: 3, UC_X86_REG_XMM1: stock_offset,
        }, fixture)
        y, z = unpack("<ff", pack("<Q", cpu.reg_read(UC_X86_REG_XMM3) >> 64))
        assert abs(y - (-0.018 if grille else 0.04993)) < 1e-6
        assert abs(z - (0.0 if grille else 0.04013)) < 1e-6
        assert cpu.reg_read(UC_X86_REG_RAX) == 3
        cpu, _ = run(0x1447469b0, [0x1447469c0], {UC_X86_REG_RBP: frame}, [
            *fixture,
            (frame + 0x310, pack("<fff", 1.0, 1.0, 1.0)),
        ])
        expected = (0.11, 0.13, 0.08) if grille else (1.0, 1.0, 1.0)
        assert bytes(cpu.mem_read(frame + 0x310, 12)) == pack("<fff", *expected)
    enabled = unpack("<I", pack("<f", 0.75))[0]
    full_intensity = unpack("<I", pack("<f", 2600.0))[0]
    for index in range(LED_COUNT):
        for tick in range(16):
            phase = (tick + (8 if beacons[index][0] >= LED_RIGHT_FIRST else 0)) % 16
            emitting = phase in (0, 1, 3, 4)
            values = [
                (frame + 0x2a0, LAMP_RECORD.pack(*beacons[index])),
                (frame + 0x668, pack("<Q", clock)),
                (frame + 0x81c, pack("<I", enabled)),
                (clock + 0x5c, pack("<f", 23.0 + (tick + 0.5) / 16)),
            ]
            raw_intensity = pack("<f", beacons[index][7])
            for native_enabled in (0, enabled):
                cpu, _ = run(0x144744494, [0x14474449c], {
                    UC_X86_REG_RBP: frame, UC_X86_REG_XMM3: native_enabled,
                    UC_X86_REG_XMM11: full_intensity,
                }, values)
                assert cpu.reg_read(UC_X86_REG_XMM3) == (native_enabled if emitting else 0)
                assert cpu.mem_read(frame + 0x2c0, 4) == (raw_intensity if emitting else bytes(4))
    stock = [(frame + 0x2a0, pack("<Q", 5)), (frame + 0x2cd, bytes([3])),
             (frame + 0x668, pack("<Q", clock)), (clock + 0x5c, pack("<f", 23.5))]
    cpu, _ = run(0x144744494, [0x14474449c], {
        UC_X86_REG_RBP: frame, UC_X86_REG_XMM3: enabled, UC_X86_REG_XMM11: full_intensity,
    }, stock)
    assert cpu.reg_read(UC_X86_REG_XMM3) == enabled
    assert cpu.reg_read(UC_X86_REG_XMM11) == full_intensity
    for light_data, steady in ((beacons[0], True), ((5, *beacons[0][1:]), False)):
        values = [(frame + 0x2a0, LAMP_RECORD.pack(*light_data)),
                  (frame + 0x7b8, bytes([3])), (frame + 0x668, pack("<Q", clock)),
                  (clock + 0x5c, pack("<f", 23.5))]
        cpu, _ = run(0x1447445d4, [0x1447445e1], {UC_X86_REG_RBP: frame}, values)
        timestamp = unpack("<I", pack("<f", 23.5))[0]
        assert cpu.reg_read(UC_X86_REG_XMM15) == (0 if steady else timestamp)
        for site, end in ((0x144745a63, 0x144745cf2 if steady else 0x144745a70),
                          (0x1447468d6, 0x1447469b0 if steady else 0x1447468de)):
            run(site, [end], {UC_X86_REG_RBP: frame, UC_X86_REG_RAX: 3}, values)
    print("MAN roof and grille LEDs share two flashes per side and alternate, with stock beacons unchanged")


catalogue_site = 0x144c16ad3
catalogue_rva = catalogue_site+7+unpack("<i", image_data(catalogue_site+3, 4))[0]-base
catalogue_size, = unpack("<I", image_data(0x144c16c14, 4))
assert catalogue_size % 56 == 0
offer_rows = {}
for n in range(catalogue_size // 56):
    row = image.get_data(catalogue_rva+56*n, 56)
    offer_rows[(row[52], row[53])] = n

drawbar = (2, MAN_DRAWBAR_DEALER_ID) in offer_rows
trailer_offers = (
    (0xfd, 0x90, b"runtime-low-loader-0", "man-tipper-dealer.png"),
    (0xfc, 0x91, b"runtime-low-loader-1", "man-flatbed-dealer.png"),
)
if drawbar:
    trailer_offers += ((MAN_DRAWBAR_DEALER_ID, DRAWBAR_TOKEN, DRAWBAR_ID, "man-drawbar-dealer.png"),)
for kind, token, expected, photo in trailer_offers:
    frame, order = scratch + 0x3000, scratch + 0x8000
    cpu, _ = run(0x144c3750f, [0x144c37515],
                 {UC_X86_REG_RCX: 1, UC_X86_REG_RBP: frame, UC_X86_REG_RDI: order},
                 [(frame + 0x19d6, bytes([2, kind]))])
    assert cpu.mem_read(order+0x11f0, 1) == bytes([token]), f"Wrong purchase subtype for {kind:#x}"
    cpu, _ = run(0x144c37fa0, [0x144c37fa6],
                 {UC_X86_REG_RCX: order, UC_X86_REG_R12: 2, UC_X86_REG_RBX: kind, UC_X86_REG_RAX: 0})
    assert cpu.mem_read(order+0x11f0, 1) == bytes([token]), f"Wrong hire subtype for {kind:#x}"

    if kind in (0xfd, MAN_DRAWBAR_DEALER_ID):
        cpu, _ = run(0x144b89a00, [formatter],
                     {UC_X86_REG_RCX: order, UC_X86_REG_R8: 2, UC_X86_REG_R9: kind})
        assert literal(cpu) == expected and cpu.reg_read(UC_X86_REG_RCX) == order
        cpu, _ = run(0x147503a92, [formatter], {UC_X86_REG_RCX: order, UC_X86_REG_R8: token})
        assert literal(cpu) == expected and cpu.reg_read(UC_X86_REG_RCX) == order

    cpu, _ = run(0x147503a98, [0x147503a9f], {UC_X86_REG_RBX: token})
    physics = int(kind == MAN_DRAWBAR_DEALER_ID)
    assert cpu.reg_read(UC_X86_REG_RBX) == physics, f"Wrong physics subtype for {kind:#x}"
    assert cpu.reg_read(UC_X86_REG_RAX) == 0x14B353078

    row = offer_rows[(2, kind)]
    descriptor = scratch+0xc000
    cpu, _ = run(0x143b55510, [0x143b55563],
                 {UC_X86_REG_R9: descriptor}, [(descriptor+1, bytes([kind]))])
    assert cpu.reg_read(UC_X86_REG_R9) == row, f"Wrong first texture binding for {kind:#x}"
    cpu, _ = run(0x143b5552b, [0x143b555b1], {UC_X86_REG_RBP: frame},
                 [(frame+0x38, pack("<Q", descriptor)), (descriptor+0x227, bytes([kind]))])
    assert cpu.reg_read(UC_X86_REG_R9) == row, f"Wrong second texture binding for {kind:#x}"
    if photo and len(sys.argv) > 2:
        embedded = (Path(sys.argv[2]) / photo).read_bytes()
        assert image.__data__.find(embedded) >= 0, f"Missing embedded thumbnail: {photo}"
        cpu, _ = run(0x144C3EBE0, [return_address], {UC_X86_REG_RCX: 2, UC_X86_REG_RDX: kind})
        assert cpu.reg_read(UC_X86_REG_RDX) == 5
        assert image_data(cpu.reg_read(UC_X86_REG_RAX), 5).startswith(b"gwm")
    print(f"{kind:#x} {expected.decode()}: same identity through purchase and delivery, physics subtype {physics}, texture row {row}")

cpu, _ = run(0x147503a98, [0x147503a9f], {UC_X86_REG_RBX: 0x81})
assert cpu.reg_read(UC_X86_REG_RBX) == 1, "UK Aggregate Tipper physics fallback changed"

# The MAN order gateway must leave the installed UK and stock platform selection
# intact, including the UK adapter's distinct subtype.
for kind, token in ((0xfe, 0x81), (0, 1)):
    cpu, _ = run(0x144c3750f, [0x144c37515],
                 {UC_X86_REG_RCX: 1, UC_X86_REG_RBP: frame, UC_X86_REG_RDI: order},
                 [(frame + 0x19d6, bytes([2, kind]))])
    assert cpu.mem_read(order + 0x11f0, 1) == bytes([token]), f"Purchase changed for subtype {kind:#x}"

cpu, _ = run(0x144c37fa0, [0x144c37fa6],
             {UC_X86_REG_RCX: order, UC_X86_REG_R12: 2, UC_X86_REG_RBX: 0xfe, UC_X86_REG_RAX: 1})
assert cpu.mem_read(order + 0x11f0, 1) == b"\x81", "UK Aggregate Tipper hire lost its subtype"

cpu, _ = run(0x144c37fa0, [0x144c37fa6],
             {UC_X86_REG_RCX: order, UC_X86_REG_R12: 2, UC_X86_REG_RBX: 0, UC_X86_REG_RAX: 0})
assert cpu.mem_read(order + 0x11f0, 1) == b"\0", "The stock low-loader hire was redirected"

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
        address = body_id + 40 * i
        values += [(body_record + i * 0x238 + 0x48, pack("<QQ", address, len(identity))),
                   (address, identity)]
    return values


def rust_format(cpu):
    arguments = cpu.reg_read(UC_X86_REG_R8)
    if arguments:
        slug_arg, _, ordinal_arg, _ = unpack("<QQQQ", cpu.mem_read(arguments, 32))
        slug_address, slug_length = unpack("<QQ", cpu.mem_read(slug_arg, 16))
        assert 0 < slug_length < 32
        slug = image_data(slug_address, slug_length)
        ordinal, = unpack("<Q", cpu.mem_read(ordinal_arg, 8))
        value = b"runtime-" + slug + b"-" + str(ordinal).encode("ascii")
    else:
        value = literal(cpu)
    result = cpu.reg_read(UC_X86_REG_RCX)
    temporary = scratch + 0x10000
    cpu.mem_write(temporary, value)
    cpu.mem_write(result, pack("<QQQ", len(value), temporary, len(value)))


def rust_compare(cpu):
    count = cpu.reg_read(UC_X86_REG_R8)
    def read(register):
        address = cpu.reg_read(register)
        if base <= address < limit:
            return image_data(address, count)
        return bytes(cpu.mem_read(address, count))

    left, right = read(UC_X86_REG_RCX), read(UC_X86_REG_RDX)
    cpu.reg_write(UC_X86_REG_RAX, ((left > right) - (left < right)) & 0xffff_ffff)


def verify_drawbar_checkout():
    cases = (
        ((), None, True),
        ((b"runtime-platform-trailer-0", b"runtime-low-loader-0", b"runtime-aggregate-tipper-0"), None, True),
        ((DRAWBAR_ID,), None, False),
        ((), DRAWBAR_ID, False),
        ((), b"runtime-aggregate-tipper-0", True),
    )
    heap = 0x238
    node = scratch + 0x1c000
    calls = {
        iat[b"GetProcessHeap"]: lambda cpu: cpu.reg_write(UC_X86_REG_RAX, heap),
        iat[b"HeapFree"]: lambda cpu: cpu.reg_write(UC_X86_REG_RAX, 1),
    }
    for owned, reserved, available in cases:
        writes = [(frame + 0x19d8, pack("<Q", world_pointer)), (world_pointer, pack("<Q", world)),
                  *body_fixtures(owned)]
        if reserved:
            writes += [(world + 0x2878, pack("<QQ", node, 0)), (node + 0x112, pack("<H", 1)),
                       (node + 0x10, pack("<QQ", node + 0x200, len(reserved))), (node + 0x200, reserved)]
        for site, native, registers, stack_args in (
            (0x144C373CE, 0x144B1B7E0, {UC_X86_REG_RDX: 2, UC_X86_REG_R8: MAN_DRAWBAR_DEALER_ID,
                                       UC_X86_REG_R9: 45000}, pack("<QQ", 11, 12)),
            (0x144C3707B, 0x144B161F0, {UC_X86_REG_RDX: world, UC_X86_REG_R8: 45000, UC_X86_REG_R9: 2},
             pack("<4Q", MAN_DRAWBAR_DEALER_ID, 13, 14, 15)),
        ):
            registers |= {UC_X86_REG_RCX: order, UC_X86_REG_RBP: frame}
            cpu, continuation = run(site, [site + 5, native], registers,
                                    writes + [(scratch + 0x820, stack_args)], external_calls=calls,
                                    native_calls={formatter: rust_format, 0x1493f790c: rust_compare},
                                    instruction_limit=6000)
            assert (continuation == native) == available, (hex(site), owned, reserved, available)
            if available:
                for register, value in registers.items():
                    assert cpu.reg_read(register) == value
                assert cpu.mem_read(scratch + 0x820, len(stack_args)) == stack_args
            else:
                assert cpu.reg_read(UC_X86_REG_RAX) == 0
    print("Both drawbar order routes reject existing deliveries and pending reservations before payment")


if drawbar:
    verify_drawbar_checkout()


for kind, token, cases in (
    (0xfc, 0x91, (
        ((), b"runtime-low-loader-1"),
        ((b"runtime-low-loader-0", b"runtime-low-loader-2", b"runtime-platform-trailer-0"), b"runtime-low-loader-1"),
        ((b"runtime-low-loader-0", b"runtime-low-loader-1", b"runtime-platform-trailer-0"), b"runtime-low-loader-A"),
        ((b"runtime-low-loader-0", b"runtime-low-loader-1", b"runtime-low-loader-A"), b"runtime-low-loader-B"),
        ((b"runtime-low-loader-0", b"runtime-low-loader-A", b"runtime-low-loader-B"), b"runtime-low-loader-1"),
    )),
    (0xfe, 0x81, (
        ((), b"runtime-aggregate-tipper-0"),
        ((b"runtime-platform-trailer-0", b"runtime-low-loader-0"), b"runtime-aggregate-tipper-2"),
        ((b"runtime-aggregate-tipper-0",), b"runtime-aggregate-tipper-1"),
    )),
):
    for owned, expected in cases:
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
    print(f"{kind:#x} predicts the same persistent ID at checkout and delivery")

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


def verify_flatbed_reservations(used_letters, reserved, expected):
    node = scratch + 0x1c000
    occupied = tuple(b"runtime-low-loader-" + bytes([suffix]) for suffix in used_letters)
    args = (1, 0x123456789abcdef0)
    free_sites = []
    formatted = []
    temporary = scratch + 0x10000
    heap = 0x5289

    def format_candidate(cpu):
        state = cpu.reg_read(UC_X86_REG_R8)
        if state:
            ordinal_pointer, = unpack("<Q", cpu.mem_read(state + 0x10, 8))
            ordinal, = unpack("<Q", cpu.mem_read(ordinal_pointer, 8))
            value = f"runtime-low-loader-{ordinal}".encode()
        else:
            value = literal(cpu)
        formatted.append(value)
        cpu.mem_write(temporary, value)
        cpu.mem_write(cpu.reg_read(UC_X86_REG_RCX), pack("<QQQ", len(value), temporary, len(value)))

    def get_heap(cpu):
        cpu.reg_write(UC_X86_REG_RAX, heap)

    def free_candidate(cpu):
        assert (cpu.reg_read(UC_X86_REG_RCX), cpu.reg_read(UC_X86_REG_RDX),
                cpu.reg_read(UC_X86_REG_R8)) == (heap, 0, temporary)
        return_pc, = unpack("<Q", cpu.mem_read(cpu.reg_read(UC_X86_REG_RSP), 8))
        free_sites.append(return_pc)
        cpu.reg_write(UC_X86_REG_RAX, 1)

    checkout_args = {UC_X86_REG_RCX: order, UC_X86_REG_RDX: 2, UC_X86_REG_R8: 0xfc,
                     UC_X86_REG_RBP: frame, UC_X86_REG_R9: 45000}
    cpu, continuation = run(
        0x144c373ce, [0x144c373d3, 0x144b1b7e0], checkout_args,
        [(frame + 0x19d8, pack("<Q", world_pointer)), (world_pointer, pack("<Q", world)),
         (world + 0x2878, pack("<QQ", node, 0)), (node + 0x112, pack("<H", 1)),
         (node + 0x10, pack("<QQ", node + 0x200, len(reserved))), (node + 0x200, reserved),
         (scratch + 0x820, pack("<QQ", *args)), *body_fixtures(occupied)],
        external_calls={iat[b"GetProcessHeap"]: get_heap, iat[b"HeapFree"]: free_candidate},
        native_calls={formatter: format_candidate, 0x1493f790c: rust_compare},
        instruction_limit=30000,
    )
    assert len(free_sites) == len(formatted) > 0, "Checkout leaked a temporary native ID"
    if expected is None:
        assert continuation == 0x144c373d3 and cpu.reg_read(UC_X86_REG_RAX) == 0
        assert formatted[-1] == b"runtime-low-loader-27"
    else:
        assert continuation == 0x144b1b7e0 and formatted[-1] == expected
        assert all(cpu.reg_read(reg) == value for reg, value in checkout_args.items())
        assert cpu.mem_read(cpu.reg_read(UC_X86_REG_RSP) + 0x28, 16) == pack("<QQ", *args)

    table = image.OPTIONAL_HEADER.DATA_DIRECTORY[3]
    rva = free_sites[-1] - base - 1
    unwind, = [unwind for start, end, unwind in iter_unpack(
        "<III", image.get_data(table.VirtualAddress, table.Size)) if start <= rva < end]
    assert image.get_data(unwind, 8) == bytes.fromhex("0104010004e20000")


verify_flatbed_reservations(b"", b"runtime-low-loader-1", b"runtime-low-loader-A")
verify_flatbed_reservations(b"ABCDEFGHIJKLMNOPQRSTUVWXY", b"runtime-low-loader-1", b"runtime-low-loader-Z")
verify_flatbed_reservations(b"ABCDEFGHIJKLMNOPQRSTUVWXYZ", b"runtime-low-loader-1", None)
print("Flatbed checkout honours native reservations before debit and preserves the six-argument checkout ABI")


world = scratch + 0xc000
for offer, native in ((2, 9), (28, 15), (9, 9), (15, 15)):
    cpu, _ = run(0x147507798, [0x14750779e], {UC_X86_REG_RAX: order, UC_X86_REG_RBP: frame},
                 [(order + 0x11c8, bytes([offer])), (frame + 0x3290, pack("<Q", world)),
                  (world + 0x2e50, pack("<Q", 0))])
    assert cpu.reg_read(UC_X86_REG_RBX) & 0xff == native

resolver = 0x144a82db0
vehicle = scratch + 0x12000
vehicle_id = scratch + 0x13000
for identity, stop in ((b"hooklift-probe-truck", return_address),
                       (b"runtime-spawn-8-k440", resolver + 8)):
    cpu, _ = run(resolver, [stop],
                 {UC_X86_REG_RCX: order, UC_X86_REG_RDX: world, UC_X86_REG_R8: 0},
                 [(world + 0x2e48, pack("<QQ", vehicle, 1)),
                  (vehicle + 8, pack("<QQ", vehicle_id, len(identity))),
                  (vehicle + 0x616, b"\x09"), (vehicle_id, identity)])
    if stop == return_address:
        alias, length = unpack("<QQ", cpu.mem_read(order, 16))
        assert image_data(alias, length) == b"models/manhl.glb"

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
def verify_pack_bridge(key, filename, short_payload=False):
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
        assert wide.decode("utf-16-le").replace("\\", "/") == filename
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
    registers = {UC_X86_REG_RCX: result}
    writes = []
    native_calls = {}
    if key is not None:
        address = 0x143143ba2
        key_address = scratch + 0x16000
        registers |= {UC_X86_REG_R8: key_address, UC_X86_REG_R9: len(key)}
        writes.append((key_address, key))
        native_calls[0x14646fee0] = lambda cpu: cpu.mem_write(
            cpu.reg_read(UC_X86_REG_RCX), bytes(24))
    cpu, _ = run(address, [return_address if key is None else address + 5],
                 registers, writes,
                 external_calls={iat[name]: tracked(name, callback) for name, callback in handlers.items()},
                 native_calls=native_calls, instruction_limit=2000)
    expected = [b"CreateFileW", b"GetFileInformationByHandleEx", b"ReadFile",
                b"GetProcessHeap", b"HeapAlloc", b"ReadFile"]
    if short_payload:
        expected += [b"GetProcessHeap", b"HeapFree"]
        assert cpu.reg_read(UC_X86_REG_RAX) == 0
    else:
        assert cpu.mem_read(heap_buffer, len(glb)) == glb
        assert unpack("<QQQ", cpu.mem_read(result, 24)) == (len(glb), heap_buffer, len(glb))
    assert calls == expected + [b"CloseHandle"]


verify_pack_bridge(None, "assets/tipper-preview.pak")
verify_pack_bridge(None, "assets/tipper-preview.pak", short_payload=True)
print("The UK tipper reads its pack through the relocated Win32 imports and cleans up a short read")
for key in (b"models/manhl.glb", b"models/manhl.bc7.glb"):
    verify_pack_bridge(key, "assets/man-carrier.pak")
for key in (b"models/dt-88.glb", b"models/dt-88.bc7.glb"):
    key_address = scratch + 0x16000
    cpu, _ = run(0x143143ba2, [0x14646fee0],
                 {UC_X86_REG_R8: key_address, UC_X86_REG_R9: len(key)},
                 [(key_address, key)])
    assert cpu.reg_read(UC_X86_REG_R8) == key_address
print("Only the purchased MAN uses the MAN carrier pack. The K440 uses the stock model.")
verify_trailer_fleet(run, scratch, drawbar=drawbar)
verify_man_pickup()
if image_data(0x144733a00, 1) == b"\xe9":
    verify_man_lamps()

gameplay_views = [
    base + part.VirtualAddress + VIEW_OFFSET for part in image.sections
    if part.Name.rstrip(b"\0") in (b".ptodata", b".manptoi")
    and image.get_data(part.VirtualAddress + VIEW_OFFSET, 8) == PTO_GAMEPLAY_SIGNATURE
]
if gameplay_views:
    view, = gameplay_views
    frame = scratch + 0x3000
    for branch, original, active in PTO_GAMEPLAY_SITES:
        stop = base + branch + len(original)
        cpu, _ = run(base + branch, [stop], {UC_X86_REG_RBX: frame, UC_X86_REG_RBP: frame,
                                             UC_X86_REG_RSI: 0x1234},
                     [(view + 8, pack("<II", 1 - active, 12))])
        assert bytes(cpu.mem_read(view + 8, 8)) == pack("<II", active, 13)
        if active:
            assert bytes(cpu.mem_read(frame + 0x25f0, 8)) == pack("<Q", 0x1234)
    print("The Control Dial publishes gameplay and menu state while preserving its native branches")
