"""Check the additive John Deere 50G and unmodified EX-20C in a built Steam fleet.

Run with the path to the prepared runtime EXE. No game or save is opened.
"""
from hashlib import sha256
from pathlib import Path
from struct import pack, unpack
import sys

from unicorn.x86_const import UC_X86_REG_R10 as R10, UC_X86_REG_R11 as R11

here = Path(__file__).resolve().parent
if here.name == "tests":
    sys.path[:0] = [str(here), str(here.parent), str(here.parents[1]), str(here.parents[2])]

from verify_dealer_01410 import (
    BASE, RAX, RBP, RBX, RCX, RDI, RDX, R8, R9, R14,
    ROW_COUNT, ROW_SIZE, delivery_flag, fleet, frame, identifier, image, leaf_cstring,
    order, returned, run, stack, world,
)


JD, EX = 7, 13
TITLE = b"John Deere 50G"
STOCK_TITLE = b"Rusty excavator EX-20C"
SLUG = b"johndeere50g"
ALIAS = b"models/jd50g.glb"
MODEL_RESOLVER = 0x4AB6890


def relative_target(site, size):
    return site + size + unpack("<i", image.get_data(site + size - 4, 4))[0]


def catalogue():
    display = relative_target(0x4C57880, 7)
    count = unpack("<i", image.get_data(0x4C579C4, 4))[0] // ROW_SIZE
    rows = [image.get_data(display + i * ROW_SIZE + 52, 2) for i in range(count)]
    assert rows[1] == bytes((0, EX)) and rows.count(bytes((0, EX))) == 1
    assert rows.count(bytes((0, JD))) == 1
    row = rows.index(bytes((0, JD)))
    assert row >= ROW_COUNT
    cpu, _ = run(0x4C80DF8, [returned], {RDX: JD})
    assert image.get_data(cpu.reg_read(RAX) - BASE + 52, 2) == bytes((0, JD))
    run(0x4C80DF8, [BASE + 0x4C80DFD], {RDX: EX})
    for site in (0x4C80890, 0x4C809E0, 0x4C80B40):
        cpu, _ = run(site, [returned], {RCX: 0, RDX: JD})
        assert leaf_cstring(cpu, RAX, RDX) == (b"gwm11" if site == 0x4C80B40 else TITLE)
        run(site, [BASE + site + 7], {RCX: 0, RDX: EX})
    cpu, _ = run(0x4C57A38, [BASE + 0x4C57B1C], {RDI: 0, RBX: JD})
    assert cpu.reg_read(RAX) == row
    run(0x4C57A38, [BASE + 0x4C57A42], {RDI: 0, RBX: EX})
    for kind, title in ((JD, TITLE), (EX, STOCK_TITLE)):
        cpu, _ = run(0x78EE9A0, [returned], {RCX: kind})
        assert leaf_cstring(cpu, RAX, RDX) == title
        for site, end in ((0x4C8FE00, 0x4C90080), (0x4C90CDE, 0x4C90F20)):
            cpu, _ = run(site, [BASE + end], {RAX: kind, RBP: frame})
            assert leaf_cstring(cpu, R8, R9) == title, (hex(site), kind)
    print("JD 50G dealer row, preview, both Owned Fleet labels and stock EX-20C pass")


def delivery():
    for kind, tag in ((JD, JD), (EX, 0)):
        cpu, _ = run(0x757A4F8, [BASE + 0x757A4FE], {RAX: order, RBP: frame}, [
            (order + 0x11C8, bytes((kind,))), (delivery_flag, b"\xff"),
        ])
        assert cpu.reg_read(RBX) & 255 == EX
        assert cpu.mem_read(delivery_flag, 1) == bytes((tag,))
        cpu, _ = run(0x739DAF0, [BASE + 0x739DAFE], {RBP: frame, RCX: identifier, RAX: 6},
                     [(delivery_flag, bytes((tag,)))])
        assert cpu.mem_read(delivery_flag, 1) == b"\0"
        ctor = unpack("<QQ", cpu.mem_read(frame + 0x808, 16))
        cpu, _ = run(0x4BC4C4B, [BASE + 0x4BC4C55], {R9: kind, RAX: identifier, RDX: 6})
        pending = unpack("<QQ", cpu.mem_read(stack + 0x28, 16))
        for ptr, size in (ctor, pending):
            if kind == JD:
                assert image.get_data(ptr - BASE, size) == SLUG
            else:
                assert (ptr, size) == (identifier, 6)
    print("JD 50G purchase dispatch to kind 13, pending and delivered slugs, stock dispatch pass")


def ownership_and_binding():
    for kind, slug, expected in (
        (EX, b"runtime-spawn-7-" + SLUG, JD),
        (EX, b"runtime-spawn-12345-" + SLUG, JD),
        (EX, b"runtime-spawn-NaN-" + SLUG, EX),
        (EX, b"runtime-spawn-7-ex-20c", EX),
        (EX, b"spawn-36dbfe86-ce03-4958-b055-f89edfd090a9", EX),
        (25, b"runtime-spawn-7-" + SLUG, 25),
    ):
        machine = [(fleet + 0x616, bytes((kind,))), (fleet + 8, pack("<QQ", identifier, len(slug))),
                   (identifier, slug)]
        for view in (JD, EX):
            end = 0x4C8EF7A if expected == view else 0x4C8EF50
            cpu, _ = run(0x4C8EF63, [BASE + end], {R14: fleet, RBP: frame},
                         [*machine, (frame + 0x798, bytes((view,)))])
            assert cpu.reg_read(R14) == fleet + 0x620
        fallback = BASE + MODEL_RESOLVER + 8
        cpu, stop = run(MODEL_RESOLVER, [returned, fallback], {RCX: order, RDX: world, R8: 0},
                        [*machine, (world + 0x2E50, pack("<QQ", fleet, 1))])
        if expected == JD:
            assert stop == returned
            ptr, size, scale = unpack("<QQf", cpu.mem_read(order, 20))
            assert image.get_data(ptr - BASE, size) == ALIAS and scale == 1.0
        else:
            assert stop == fallback
    print("Numbered ownership, JD model binding, malformed spawn and EX-20C fallback pass")


def payloads():
    dispatch = relative_target(0x3154D62, 5)
    code = image.get_data(dispatch, 65536)
    materialise = BASE + dispatch + code.index(bytes.fromhex("4883ec6848894c24284889542430"))
    fallback = BASE + 0x64D34F0
    for key, magic in ((ALIAS, b"glTF"), (b"ui/store-cards/gwm11.png", b"\x89PNG"), (b"models/ex-20c.glb", None)):
        cpu, end = run(dispatch, [materialise, fallback], {R8: identifier, R9: len(key)}, [(identifier, key)])
        if magic is None:
            assert end == fallback, "The JD package must leave the stock EX-20C intact"
        else:
            assert end == materialise
            size = cpu.reg_read(R11)
            data = image.get_data(cpu.reg_read(R10) - BASE, size)
            assert len(data) == size and data.startswith(magic)
            print(key.decode(), size, sha256(data).hexdigest())
    print("Native model and card payload routes and EX-20C decoder fallback pass")


def hydraulic_mounts():
    from jd50g_hydraulics import MARKER, MOUNTS

    tree = fleet
    for site, barrel, rod in MOUNTS:
        for tag, height in ((MARKER.encode(), 0), (b"old_rusty_bucket", 0), (MARKER.encode(), 9)):
            sentinel = bytes([0x55]) * 12
            cpu, stop = run(site, [BASE + site + 7, BASE + 0x4816DB9], {RBP: frame}, [
                (frame + 0x990, pack("<Q", tree)), (frame + 0x9B0, pack("<Q", height)),
                (tree + 0x16A, pack("<H", 1)), (tree + 0x10, pack("<QQ", identifier, len(tag))),
                (identifier, tag), (frame + 0x840, sentinel), (frame + 0x370, sentinel),
            ])
            active = tag == MARKER.encode() and height == 0
            assert stop == BASE + (0x4816DB9 if active and barrel is None else site + 7)
            for offset, pin in ((0x840, barrel), (0x370, rod)):
                expected = pack("<3f", *pin) if active and pin else sentinel
                assert cpu.mem_read(frame + offset, 12) == expected
    print("Single Deere lift cylinder, stick and bucket pins, stock pair and tree guard pass")


def tooth_positions():
    from jd50g_hydraulics import CUT_SITES, TOOTH_YZ

    for site, x in zip(CUT_SITES, (-0.582171738, 0.436440766), strict=True):
        for kind, slug, match in (
            (EX, b"runtime-spawn-7-" + SLUG, True),
            (EX, b"runtime-spawn-12345-" + SLUG, True),
            (EX, b"runtime-spawn-X-" + SLUG, False),
            (EX, b"runtime-spawn-7-ex-20c", False),
            (25, b"runtime-spawn-7-" + SLUG, False),
        ):
            cpu, _ = run(site - 14, [BASE + site + 7], {RBP: frame, RBX: fleet}, [
                (fleet + 0x616, bytes((kind,))), (fleet + 8, pack("<QQ", identifier, len(slug))),
                (identifier, slug),
            ])
            expected = TOOTH_YZ if match else (0.425896317, 3.105074167)
            assert cpu.mem_read(frame + 0x10, 12) == pack("<3f", x, *expected)
    print("50G left and right dig endpoints, stock width and stock EX-20C fallback pass")


def collision_profile():
    from unicorn.x86_const import UC_X86_REG_R15 as R15
    from jd50g_hydraulics import PROFILE_SITE, PROFILE_START, TOOTH_YZ

    centres = (-.415478, -.2070465, .061304, .268957)
    for i in range(11):
        for slug in (b"runtime-spawn-7-" + SLUG, b"runtime-spawn-7-ex-20c"):
            start = BASE + PROFILE_START + 48 * i
            cpu, _ = run(PROFILE_SITE, [BASE + 0x72930CB], {RDX: order, R15: start}, [
                (order + 0x18, pack("<Q", fleet)), (fleet + 0x616, bytes((EX,))),
                (fleet + 8, pack("<QQ", identifier, len(slug))), (identifier, slug),
            ])
            if slug.endswith(SLUG):
                assert cpu.reg_read(R15) != start
                if i < 4:
                    actual = unpack("<3f", cpu.mem_read(stack + 0x28, 12))
                    expected = (centres[i], *TOOTH_YZ)
                    assert max(abs(a-b) for a,b in zip(actual, expected)) < .00001, actual
            else:
                assert cpu.reg_read(R15) == start
    print("50G four tooth contacts, seven shell segments and stock collision routing pass")


def cab_placement():
    from scania_cab_binding_01410 import CAMERA, WORKER, JD50G_EYE, JD50G_SEAT_TRIM
    from unicorn.x86_const import UC_X86_REG_RSI as RSI

    # Both placements move down 200 mm from Preview 31, independently of stock.
    assert abs(JD50G_EYE[1] + .8088 - 2.390) < 1e-6
    assert abs(JD50G_SEAT_TRIM[1] - .340) < 1e-6
    for site in (0x4484659, 0x46DCBE4):
        camera = site == 0x4484659
        native = BASE + (CAMERA if camera else WORKER)
        for slug in (b"runtime-spawn-7-" + SLUG, b"runtime-spawn-7-ex-20c"):
            cpu, stop = run(site, [BASE + site + 5, native], {RDX: EX, RCX: order, RSI: world}, [
                (stack + 0x88, pack("<Q", fleet)), (world + 0x2E50, pack("<QQ", fleet, 1)),
                (fleet + 0x616, bytes((EX,))), (fleet + 8, pack("<QQ", identifier, len(slug))),
                (identifier, slug),
            ])
            if slug.endswith(SLUG):
                wanted = pack("<I3f", 1, *JD50G_EYE) if camera else pack("<3f", *JD50G_SEAT_TRIM)
                assert cpu.mem_read(order, len(wanted)) == wanted
            else:
                assert stop == native
    print("50G driver, first-person eye and native EX-20C camera fallback pass")


def load_geometry():
    from jd50g_hydraulics import CONTENTS, LOAD_CALLERS, INNER_YZ
    from unicorn.x86_const import UC_X86_REG_RSI as RSI

    for caller, offset in LOAD_CALLERS:
        for slug, size, mode, active in (
            (b"runtime-spawn-7-" + SLUG, 22, 0, True),
            (b"runtime-spawn-7-ex-20c", 22, 0, False),
            (b"runtime-spawn-7-" + SLUG, 19, 0, False),
            (b"runtime-spawn-7-" + SLUG, 22, 1, False),
        ):
            cpu, _ = run(CONTENTS, [BASE + CONTENTS + 7],
                         {RSI: order, RBX: EX, RDI: mode, RBP: frame}, [
                (frame + 0x1D8, pack("<Q", BASE + caller)), (frame + offset, pack("<Q", fleet)),
                (fleet + 0x616, bytes((EX,))), (fleet + 8, pack("<QQ", identifier, len(slug))),
                (identifier, slug), (order + 0x48, pack("<QQf", world, size, .4384)),
            ])
            assert cpu.mem_read(order + 0x48, 20) == pack("<QQf", world, size, .420 if active else .4384)
            if not active:
                assert cpu.mem_read(world, 176) == bytes(176)
                continue
            for i, (y, z) in enumerate(INNER_YZ):
                u, v = unpack("<2f", cpu.mem_read(world + i*8, 8))
                assert abs(.35909976 - .692673*u + .721252*v - y) < .00002
                assert abs(3.84600774 - .721252*u - .692673*v - z) < .00002
    print("50G load mesh, refresh, both surface queries and EX-20C fallbacks pass")


def exhaust():
    from jd50g_fit import EXHAUST
    from unicorn.x86_const import UC_X86_REG_R13 as R13, UC_X86_REG_R15 as R15

    for site, register, offset in ((0x3F4B32A, R13, 0x3B0), (0x3F4CA37, R15, 0x1C0)):
        for kind, slug, active in (
            (EX, b"runtime-spawn-7-" + SLUG, True),
            (EX, b"runtime-spawn-7-ex-20c", False),
            (25, b"runtime-spawn-7-" + SLUG, False),
        ):
            old = pack("<3f", -.49, 2.55, -1.78)
            tail = bytes(range(20))
            cpu, _ = run(site, [BASE + site + 7], {register: fleet, RBP: frame}, [
                (fleet + 0x616, bytes((kind,))), (fleet + 8, pack("<QQ", identifier, len(slug))),
                (identifier, slug), (frame + offset, old + tail),
            ])
            expected = pack("<3f", *EXHAUST) if active else old
            assert cpu.mem_read(frame + offset, 32) == expected + tail
    from unicorn.x86_const import UC_X86_REG_R12 as R12

    for slug in (b"runtime-spawn-7-" + SLUG, b"runtime-spawn-7-ex-20c"):
        for level in (0, 1, 2, 5):
            cpu, _ = run(0x3F4CDB7, [BASE + 0x3F4CDBF], {R15: fleet, RBP: frame}, [
                (fleet + 0x616, bytes((EX,))), (fleet + 8, pack("<QQ", identifier, len(slug))),
                (identifier, slug), (frame + 0x3EE, bytes((level,))),
            ])
            assert cpu.reg_read(R12) == (min(level, 2) if slug.endswith(SLUG) else level)
    print("50G upper exhaust, both particle paths, smoke rate and stock fallbacks pass")


def swing_motor():
    from math import tau

    for kind, slug, active, match in (
        (EX, b"runtime-spawn-7-" + SLUG, 0, True),
        (EX, b"runtime-spawn-12345-" + SLUG, 0, True),
        (EX, b"runtime-spawn-7-" + SLUG, 1, False),
        (EX, b"runtime-spawn-X-" + SLUG, 0, False),
        (EX, b"runtime-spawn-7-ex-20c", 0, False),
        (25, b"runtime-spawn-7-" + SLUG, 0, False),
    ):
        for pump in (0.0, 0.6):
            cpu, _ = run(0x7465881, [BASE + 0x7465888], {RBP: frame, R8: order}, [
                (frame + 0x7D88, pack("<Q", world)), (world + 0x3178, pack("<Q", active)),
                (world + 0x2E50, pack("<QQ", fleet, 1)), (fleet + 0x616, bytes((kind,))),
                (fleet + 8, pack("<QQ", identifier, len(slug))), (identifier, slug),
                (stack + 0x20, pack("<f", pump)),
            ])
            speed = 9.0 * tau / 60
            expected = pack("<6f4xB", -float("inf"), float("inf"), speed, speed, 0.65, 0.45, 1)
            assert cpu.mem_read(order, 29) == (expected if match else bytes(29))
            assert cpu.mem_read(stack + 0x20, 4) == pack("<f", (pump or 1.0) if match else pump)
    print("50G slew profile, shared pump, inactive slot and stock fallback pass")


if __name__ == "__main__":
    catalogue()
    delivery()
    ownership_and_binding()
    payloads()
    hydraulic_mounts()
    swing_motor()
    tooth_positions()
    collision_profile()
    cab_placement()
    load_geometry()
    exhaust()
