"""Replay the compiled tandem solver at a crest with fore and side slopes."""

from math import atan, isclose
from struct import pack, unpack
import sys

from unicorn import UC_HOOK_CODE
from unicorn.x86_const import (
    UC_X86_REG_R15, UC_X86_REG_RBP, UC_X86_REG_RIP, UC_X86_REG_RSP, UC_X86_REG_XMM0,
    UC_X86_REG_XMM6, UC_X86_REG_XMM7, UC_X86_REG_XMM8, UC_X86_REG_XMM9, UC_X86_REG_XMM10,
    UC_X86_REG_XMM11,
)

from verify_drag_hooklift import DRAG, FRAME, Fixture, STACK, TEXT
from runtime.man_drag_terrain import LIVE_HEIGHT_SITE, PREVIEW_HEIGHT_SITE, WHEEL_FORCE_SITES


ATAN = 0x1493F79F6
FRONT_LEFT, FRONT_RIGHT = .22, .56
REAR_LEFT, REAR_RIGHT = .66, .82
CENTRE_CREST = (1.65, -1.10)


def read_float(cpu, reg):
    return unpack("<f", pack("<I", cpu.reg_read(reg) & 0xFFFFFFFF))[0]


def write_float(cpu, reg, value):
    cpu.reg_write(reg, unpack("<I", pack("<f", value))[0])


def close(actual, expected):
    assert isclose(actual, expected, abs_tol=1e-6), (actual, expected)


def assert_reached(case, start, end):
    case.uc.reg_write(UC_X86_REG_RBP, FRAME)
    case.uc.reg_write(UC_X86_REG_R15, DRAG)
    case.uc.reg_write(UC_X86_REG_RSP, STACK)
    case.uc.emu_start(start, end, count=700)
    assert case.uc.reg_read(UC_X86_REG_RIP) == end


def verify_height(case, *, tandem):
    readings = (FRONT_LEFT, FRONT_RIGHT, *CENTRE_CREST, REAR_LEFT, REAR_RIGHT)
    front = readings[:2]
    rear = readings[-2:]
    middle = tuple((a + b) / 2 for a, b in zip(front, rear)) if tandem else CENTRE_CREST
    fitted = (*front, *middle, *rear)
    average = sum(fitted) / 6

    # Run the native fit through its pitch and roll calls. Only the emulator
    # substitutes the C runtime's atanf with the equivalent scalar operation.
    front_z, rear_z = .748, -.522
    side = 1.02
    case.write(FRAME + 0x2ad0, "<6f", *readings)
    case.write(FRAME + 0x6970, "<4f", front_z, 0., 0., 0.)
    case.write(FRAME + 0x6900, "<f", rear_z)
    case.write(FRAME + 0x6a60, "<f", side)
    case.write(FRAME + 0x68a0, "<f", -side)
    assert_reached(case, LIVE_HEIGHT_SITE, 0x147381C05)
    close(read_float(case.uc, UC_X86_REG_XMM10), average)
    close(read_float(case.uc, UC_X86_REG_XMM6),
          atan(((sum(front) - sum(rear)) / 2) / (front_z - rear_z)))
    close(read_float(case.uc, UC_X86_REG_XMM0),
          atan(((sum(fitted[1::2]) - sum(fitted[::2])) / 3) / (2 * side)))
    for actual, expected in zip(case.read(FRAME + 0x2ad0, "<6f"), fitted):
        close(actual, expected)

    for reg, depth in zip((UC_X86_REG_XMM7, UC_X86_REG_XMM8, UC_X86_REG_XMM9,
                           UC_X86_REG_XMM10, UC_X86_REG_XMM11, UC_X86_REG_XMM0), readings):
        write_float(case.uc, reg, depth)
    assert_reached(case, PREVIEW_HEIGHT_SITE, 0x14789BEA5)
    close(read_float(case.uc, UC_X86_REG_XMM9), average)
    for actual, expected in zip(case.read(FRAME - 0x30, "<6f"), fitted):
        close(actual, expected)


def verify_tyre_forces(case, *, tandem):
    wheels = [(index + .125, .5, .75, 1., 10000. * index, -1000. * index, 10. * index)
              for index in range(1, 7)]
    case.write(FRAME + 0x190, "<f", 1.02)
    for site, original, _, _ in WHEEL_FORCE_SITES:
        for index, wheel in enumerate(wheels):
            case.write(DRAG + 0xc0 + 0x1c * index, "<7f", *wheel)
        assert_reached(case, site, site + len(original))
        for index, wheel in enumerate(wheels):
            fields = (*wheel[:4], 0., 0., 0.) if tandem and index in (2, 3) else wheel
            assert case.read(DRAG + 0xc0 + 0x1c * index, "<7f") == fields


def main():
    case = Fixture(sys.argv[1], sys.argv[2].encode("ascii"))
    case.write(FRAME + 0x6be0, "<Q", DRAG)
    assert case.load_game_page(case.uc, None, ATAN, 1, 0, None)
    case.uc.mem_write(ATAN, b"\xc3")
    case.uc.hook_add(UC_HOOK_CODE,
                     lambda cpu, *_: write_float(cpu, UC_X86_REG_XMM0, atan(read_float(cpu, UC_X86_REG_XMM0))),
                     begin=ATAN, end=ATAN)
    verify_height(case, tandem=True)
    verify_tyre_forces(case, tandem=True)
    case.key(DRAG + 0x48, TEXT + 0x100, b"ordinary-platform")
    verify_height(case, tandem=False)
    verify_tyre_forces(case, tandem=False)
    print("Both native tandem fits ignore the hidden axle's crest and preserve a stock trailer's six-wheel fit.")
    print("Both native wheel updates suppress only the hidden MAN axle's three force components.")


if __name__ == "__main__":
    main()
