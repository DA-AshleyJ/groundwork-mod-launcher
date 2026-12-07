"""Exercise the native U action's cargo deck selection in the compiled QA build."""

from struct import pack
import sys

from unicorn.x86_const import (
    UC_X86_REG_R8, UC_X86_REG_R15, UC_X86_REG_RAX, UC_X86_REG_RBP, UC_X86_REG_RBX,
    UC_X86_REG_RCX, UC_X86_REG_RDI, UC_X86_REG_RDX, UC_X86_REG_RIP, UC_X86_REG_RSP,
)

from verify_drag_hooklift import CARGO, DRAG, FRAME, Fixture, MACHINE, STACK, STATE, TEXT, TIPPER_DECK, WORLD
from runtime.man_drag_cargo import CARGO_TARGET_ORIGINAL, CARGO_TARGET_SITE, NATIVE_CARGO_TARGET
from runtime.man_drag_hooklift import ATTACHED, TARGET
from runtime.man_wagon_drag import MAN_FLATBED


FLATBED_DECK = DRAG + 0x238
STOCK_RESULT = TEXT + 0x500
NATIVE_DECK_CONTACT = 0x1478A0070
NATIVE_BIND_MACHINE = 0x1478A24C0


def prepare_cargo_action(case, stock_target, *, trailer_selected, on_foot):
    case.write(WORLD + 0x100c, "<B", on_foot)
    case.write(STATE + TARGET, "<B", trailer_selected)
    case.write(STOCK_RESULT, "<QQ", *stock_target)
    case.uc.reg_write(UC_X86_REG_RCX, WORLD)
    case.uc.reg_write(UC_X86_REG_RDI, WORLD)
    case.uc.reg_write(UC_X86_REG_RSP, STACK)


def cargo_target(case, stock_target, *, trailer_selected=False, on_foot=False):
    prepare_cargo_action(case, stock_target, trailer_selected=trailer_selected, on_foot=on_foot)
    case.uc.emu_start(CARGO_TARGET_SITE, CARGO_TARGET_SITE + len(CARGO_TARGET_ORIGINAL), count=600)
    return case.uc.reg_read(UC_X86_REG_RAX), case.uc.reg_read(UC_X86_REG_RDX)


def verify_native_acceptance(case):
    """Follow stock U from its patched call site to the payload geometry probe."""
    hypot = 0x1493f7978
    assert case.load_game_page(case.uc, None, hypot, 1, 0, None)
    # The deck is stationary. Return its input speed as the hypot result.
    case.uc.mem_write(hypot, b"\xc3")
    case.write(WORLD + 0x2e50, "<Q", 2)
    case.write(MACHINE + 0x604, "<B", 1)
    payload = MACHINE + 0x620
    case.write(payload + 0x616, "<B", 22)
    for trailer in (TIPPER_DECK, DRAG, FLATBED_DECK):
        case.write(trailer + 0x90, "<I", 2)

    for on_foot in (False, True):
        prepare_cargo_action(case, (1, int(on_foot)), trailer_selected=not on_foot, on_foot=on_foot)
        case.uc.reg_write(UC_X86_REG_RBP, FRAME)
        case.uc.reg_write(UC_X86_REG_R15, 0)
        case.uc.reg_write(UC_X86_REG_RBX, int(on_foot))
        case.uc.emu_start(CARGO_TARGET_SITE, NATIVE_DECK_CONTACT, count=1300)
        assert case.uc.reg_read(UC_X86_REG_RIP) == NATIVE_DECK_CONTACT
        assert case.uc.reg_read(UC_X86_REG_RDX) == FLATBED_DECK
        assert case.uc.reg_read(UC_X86_REG_R8) == payload
        assert case.read(FLATBED_DECK + 0x232, "<B") == (0,)


def verify_native_bind(case):
    """Use native binding to write a machine restraint on the carried deck."""
    # Supply a supported candidate at a known pose. Keep the game’s binding code real.
    contact_sample = b"\xc7\x01" + pack("<f", 7500.0) + b"\xc7\x41\x0c\x01\x01\x01\x00\xc3"
    payload_pose = pack("<7f", 0.0, 0.0, 0.0, 1.0, .25, 1.0, 2.0)
    pose_writer = b"".join(b"\xc7\x41" + bytes((offset,)) + payload_pose[offset:offset+4]
                           for offset in range(0, len(payload_pose), 4)) + b"\xc3"
    for site, code in (
        (NATIVE_DECK_CONTACT, contact_sample),
        (0x1477d68b0, pose_writer),
        (0x1493f7960, b"\x0f\x57\xc0\xc3"),
        (0x1493f798a, b"\xb8\x00\x00\x80\x3f\x66\x0f\x6e\xc0\xc3"),
        (0x1493f797e, b"\x0f\x57\xc0\xc3"),
    ):
        if not any(lo <= site <= hi for lo, hi, _ in case.uc.mem_regions()):
            assert case.load_game_page(case.uc, None, site, 1, 0, None)
        case.uc.mem_write(site, code)

    return_address = TEXT + 0x600
    case.write(STACK - 8, "<Q", return_address)
    case.uc.reg_write(UC_X86_REG_RSP, STACK - 8)
    case.uc.reg_write(UC_X86_REG_RCX, FLATBED_DECK)
    case.uc.reg_write(UC_X86_REG_RDX, 1)
    case.uc.reg_write(UC_X86_REG_R8, MACHINE + 0x620)
    case.write(FLATBED_DECK + 0x178, "<4f", 0.0, 0.0, 0.0, 1.0)
    case.uc.emu_start(NATIVE_BIND_MACHINE, return_address, count=600)
    assert case.uc.reg_read(UC_X86_REG_RIP) == return_address
    assert case.read(FLATBED_DECK + 0x88, "<QI") == (1, 1)
    assert case.read(FLATBED_DECK + 0xb8, "<B") == (22,)
    assert case.read(FLATBED_DECK + 0x232, "<B") == (0,)
    assert case.read(DRAG + 0x78, "<QQ") == (CARGO, 1)


def main():
    case = Fixture(sys.argv[1], sys.argv[2].encode("ascii"))
    for pointer in (STATE, NATIVE_CARGO_TARGET):
        assert case.load_game_page(case.uc, None, pointer, 1, 0, None)
    # Keep the call site and patch real. Substitute only the native lookup's returned pair.
    case.uc.mem_write(NATIVE_CARGO_TARGET, b"\x48\xb8" + pack("<Q", STOCK_RESULT)
                      + b"\x48\x8b\x50\x08\x48\x8b\x00\xc3")
    case.write(STATE + ATTACHED, "<B", 1)
    case.write(WORLD + 0x29f0, "<QQ", TIPPER_DECK, 3)
    case.key(TIPPER_DECK + 0x48, TEXT + 0x400, b"runtime-low-loader-0")
    case.write(TIPPER_DECK, "<QQ", 1, 0)
    case.key(FLATBED_DECK + 0x48, TEXT + 0x440, MAN_FLATBED)

    assert cargo_target(case, (1, 0), trailer_selected=True) == (1, 2)
    assert cargo_target(case, (0, 0), trailer_selected=True) == (1, 2)
    case.write(DRAG + 0x1e4, "<f", 1.0)
    assert cargo_target(case, (1, 0), trailer_selected=True) == (1, 2)
    assert cargo_target(case, (1, 1), on_foot=True) == (1, 2)
    assert cargo_target(case, (1, 2), on_foot=True) == (1, 2)
    assert cargo_target(case, (1, 0)) == (1, 0)
    assert cargo_target(case, (1, 1)) == (0, 0)

    case.write(DRAG + 0x1e4, "<f", .5)
    assert cargo_target(case, (1, 0), trailer_selected=True) == (0, 0)
    assert cargo_target(case, (1, 1), on_foot=True) == (0, 0)
    assert cargo_target(case, (1, 0)) == (1, 0)
    case.write(DRAG + 0x1e4, "<f", 0.0)

    case.write(DRAG, "<QQ", 1, 26)
    assert cargo_target(case, (1, 0), trailer_selected=True) == (0, 0)
    assert cargo_target(case, (1, 1), on_foot=True) == (1, 2)
    case.write(DRAG, "<QQ", 1, 0)
    case.write(MACHINE + 0x616, "<B", 6)
    assert cargo_target(case, (1, 0), trailer_selected=True) == (1, 0)
    case.write(MACHINE + 0x616, "<B", 9)

    case.write(CARGO + 0x40, "<B", 1)
    assert cargo_target(case, (1, 1), on_foot=True) == (1, 1)
    assert cargo_target(case, (1, 0), trailer_selected=True) == (0, 0)
    assert case.read(DRAG + 0x78, "<QQ") == (CARGO, 1)
    case.write(CARGO + 0x40, "<B", 2)
    verify_native_acceptance(case)
    verify_native_bind(case)
    print("Native U selects the carried flatbed and preserves the tow, body restraint and stock actions.")


if __name__ == "__main__":
    main()
