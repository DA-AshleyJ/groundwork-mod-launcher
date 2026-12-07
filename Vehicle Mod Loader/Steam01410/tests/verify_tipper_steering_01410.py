"""Exercise the tipper wheel sector and both native axle steering writers."""
from struct import pack, unpack
import sys

from unicorn.x86_const import UC_X86_REG_XMM0 as XMM0, UC_X86_REG_RSI as RSI, UC_X86_REG_R10 as R10

from drawbar_steering_01410 import AXLE_YAW, LOCK_OWNER, SOLVER_STORES, TIPPER_LOCK_NUMBER, TIPPER_LOCK_OWNER
from man_drawbar_01410 import DRAWBAR_PREFIX
from man_drag_equipment_01410 import (
    MENU_WHEEL, NATIVE_DISMISS, OFFER_WHEEL, REQUEST_WHEEL, REQUEST_WORLD, WHEEL_DISPATCH, WORLD_SLOT,
    offer_bytes,
)
from pto_equipment_runtime_01410 import PHASE_DLL, RADIAL_DLL, TICK_SITE, WORLDFRAME
from uk_tipper_dealer_01410 import UK_PREFIX
from verify_dealer_01410 import BASE, RAX, RBP, RCX, RDI, R8, fleet, frame, identifier, image, run, world


sections = {section.Name.rstrip(b"\0"): section for section in image.sections}
state = BASE+sections[b".gdstate"].VirtualAddress+0x20
phase = BASE+sections[b".ptodata"].VirtualAddress
image.parse_data_directories(directories=[1])
pto = next(dll for dll in image.DIRECTORY_ENTRY_IMPORT if dll.dll == b"GroundworkPTO.dll")
imports = {entry.name.decode(): entry.address for entry in pto.imports}
phase_api, radial_api = frame+0x1000, frame+0x1010
menu = identifier+0x100


def encoded(value):
    return int.from_bytes(pack("<f", value), "little")


def trailer_record(ordinal=12, owner=2, mode=2, attached=1, prefix=UK_PREFIX):
    name = prefix+str(ordinal).encode()
    return [
        (fleet, pack("<QQ", attached, owner)),
        (fleet+0x48, pack("<QQ", identifier, len(name))), (identifier, name),
        (fleet+0x230, bytes((1, 0, mode))), (fleet+0x1e4, pack("<f", .75)),
    ]


def tick(request=0, owner=0, ordinal=0, *, record=None, request_world=world):
    values = [
        (imports[PHASE_DLL], pack("<Q", phase_api)), (imports[RADIAL_DLL], pack("<Q", radial_api)),
        (frame+WORLDFRAME, pack("<Q", world)), (world+0x3178, pack("<Q", 2)),
        (world+0x2e50, pack("<QQ", frame+0xe000, 8)), (world+0x29f8, pack("<QQ", fleet, 1)),
        (state+REQUEST_WORLD, pack("<QQ", request_world, 3)), (state+REQUEST_WHEEL, bytes((request,))),
        (state+TIPPER_LOCK_OWNER, pack("<QQ", owner, ordinal)),
    ] + (trailer_record() if record is None else record)
    calls = {phase_api: lambda cpu: cpu.reg_write(XMM0, encoded(.75)),
             radial_api: lambda cpu: cpu.reg_write(RAX, 0)}
    cpu, _ = run(TICK_SITE, [BASE+TICK_SITE+7], {RBP:frame}, values, calls)
    assert cpu.mem_read(state+REQUEST_WHEEL, 1) == b"\0"
    return (cpu.mem_read(state+OFFER_WHEEL, 1)[0],
            *unpack("<QQ", cpu.mem_read(state+TIPPER_LOCK_OWNER, 16)))


def select_from_radial(action):
    native_menu = bytearray(0x24)
    native_menu[0x14] = 1
    values = [
        (frame+WORLD_SLOT, pack("<Q", world)),
        (world+0x3178, pack("<Q", 2)), (world+0x2e58, pack("<Q", 3)),
        (state, offer_bytes(world, 2, 5)), (state+OFFER_WHEEL, bytes((action,))), (menu, native_menu),
    ]
    cpu, _ = run(0x4925ed1, [BASE+0x4925ed8], {RBP:frame, RCX:frame+0x100, R8:menu}, values)
    assert cpu.mem_read(state+MENU_WHEEL, 1) == bytes((action,))
    assert cpu.mem_read(menu+0x1a, 1) == b"\x01"
    values += [(state, cpu.mem_read(state, 0x130))]
    cpu, _ = run(0x3e5a40b, [BASE+0x3e5a418], {R10:menu}, values)
    title = b"LOCK TRAILER STEERING" if action == 9 else b"UNLOCK TRAILER STEERING"
    assert image.get_data(cpu.reg_read(RAX)-BASE, len(title)) == title
    cpu, _ = run(WHEEL_DISPATCH, [BASE+NATIVE_DISMISS], {RBP:frame, RCX:menu}, values)
    return cpu.mem_read(state+REQUEST_WHEEL, 1)[0]


assert tick() == (9, 0, 0)
lock = select_from_radial(9)
assert lock == 9 and tick(lock) == (10, 3, 12)
assert tick(lock, request_world=world+8) == (9, 0, 0)
assert tick(lock, record=trailer_record(attached=0)) == (0, 0, 0)
assert tick(lock, record=trailer_record(mode=1)) == (0, 0, 0)
unlock = select_from_radial(10)
assert unlock == 10 and tick(unlock, 3, 12) == (9, 0, 12)

for (site, _, _), register in zip(SOLVER_STORES, (RDI, RSI), strict=True):
    for record, is_locked in ((trailer_record(), True), (trailer_record(ordinal=13), False),
                              (trailer_record(owner=3), False), (trailer_record(attached=0), False),
                              (trailer_record(prefix=b"runtime-platform-trailer-"), False)):
        setup = record+[(state+TIPPER_LOCK_OWNER, pack("<QQ", 3, 12))]
        for yaw in AXLE_YAW:
            setup.append((fleet+yaw, pack("<f", .25)))
        # Nearby axle state remains untouched by the steering lock.
        setup.append((fleet+0x208, pack("<f", 2.5)))
        cpu, _ = run(site, [BASE+site+8], {register:fleet, XMM0:encoded(.5)}, setup)
        angles = tuple(unpack("<f", cpu.mem_read(fleet+yaw, 4))[0] for yaw in AXLE_YAW)
        assert angles == ((0., 0., 0.) if is_locked else (.25, .25, .5))
        assert cpu.mem_read(fleet+0x208, 4) == pack("<f", 2.5)
    if "--man" in sys.argv[2:]:
        for man_owner in (0, 3):
            setup = trailer_record(prefix=DRAWBAR_PREFIX) + [
                (state+TIPPER_LOCK_OWNER, pack("<QQ", 3, 12)),
                (state+LOCK_OWNER, pack("<Q", man_owner)),
            ]
            cpu, _ = run(site, [BASE+site+8], {register:fleet, XMM0:encoded(.5)}, setup)
            assert cpu.mem_read(fleet+AXLE_YAW[-1], 4) == pack("<f", 0. if man_owner else .5)

print("UK tipper Equipment lock and unlock straighten the selected axles and preserve unrelated trailers.")
