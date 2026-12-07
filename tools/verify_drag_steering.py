"""Exercise native Equipment steering and both axle solver routes."""

from struct import pack, unpack
import sys

from unicorn.x86_const import (
    UC_X86_REG_R8, UC_X86_REG_R9, UC_X86_REG_R10, UC_X86_REG_R14, UC_X86_REG_RAX, UC_X86_REG_RBP, UC_X86_REG_RCX,
    UC_X86_REG_RDI, UC_X86_REG_RIP, UC_X86_REG_RSI, UC_X86_REG_RSP, UC_X86_REG_XMM0,
)

from verify_drag_hooklift import DRAG, FRAME, Fixture, IMPORTS, MAN_PTO_SELECTION, STACK, TEXT, WORLD
from runtime.man_drag_steering import (
    AXLE_YAW, CONTROLLER_OPEN, DISMISS_MENU, KEYBOARD_OPEN, PRIMARY_HELP, PRIMARY_TITLE,
    RELEASE, SECONDARY_HELP, SECONDARY_TITLE, SOLVER_STORES, STEERING_STATE_SIZE, WINCH_HELP, WINCH_TITLE,
)
from runtime.pto_gameplay_gate import VIEW_OFFSET


MENU = TEXT + 0x600
CAPABILITY = 0x1448F7777
PTO_RADIAL_CALLBACK_IAT = 0x14F5F7370


def native_choice(case, *, primary, secondary, capability=19):
    case.write(MENU + 0x12, "<B", 0)
    case.write(MENU + 0x14, "<B", 1)
    case.write(MENU + 0x18, "<4B", 1, secondary, capability, primary)
    case.uc.reg_write(UC_X86_REG_RCX, MENU)
    case.uc.reg_write(UC_X86_REG_RBP, FRAME)
    case.uc.reg_write(UC_X86_REG_RSP, STACK)


def test_caption(case, site, menu_register, end, expected, *, stored_title=False):
    case.uc.reg_write(menu_register, MENU)
    case.uc.reg_write(UC_X86_REG_RBP, FRAME)
    case.uc.reg_write(UC_X86_REG_RSP, STACK)
    case.uc.emu_start(site, end, count=400)
    assert case.uc.reg_read(UC_X86_REG_RIP) == end
    caption = case.read(FRAME + 0x150, "<Q")[0] if stored_title else case.uc.reg_read(UC_X86_REG_RAX)
    if not any(lo <= caption <= hi for lo, hi, _ in case.uc.mem_regions()):
        assert case.load_game_page(case.uc, None, caption, len(expected), 0, None)
    assert case.uc.mem_read(caption, len(expected)) == expected


def test_wheel_physics(case, *, locked):
    wheel_roll = (0xC8, 0xE4, 0x100, 0x11C, 0x138, 0x154)
    for index, offset in enumerate(wheel_roll, 1):
        case.write(DRAG + offset, "<f", index * .125)
    previous = [case.read(DRAG + offset, "<f") for offset in wheel_roll]
    for site, original, register in SOLVER_STORES:
        for index, offset in enumerate(AXLE_YAW, 1):
            case.write(DRAG + offset, "<f", .125 * index)
        for offset in (0x1EC, 0x1F8, 0x204):
            case.write(DRAG + offset, "<2f", .25, -.25)
        case.uc.reg_write(UC_X86_REG_RDI if register == "rdi" else UC_X86_REG_RSI, DRAG)
        case.uc.reg_write(UC_X86_REG_RSP, STACK)
        case.uc.reg_write(UC_X86_REG_XMM0, unpack("<I", pack("<f", -.5))[0])
        case.uc.emu_start(site, site + len(original), count=400)
        assert [case.read(DRAG + offset, "<f")[0] for offset in AXLE_YAW] == (
            [0., 0., 0.] if locked else [.125, .25, -.5])
        assert [case.read(DRAG + offset, "<f") for offset in wheel_roll] == previous
        for offset in (0x1EC, 0x1F8, 0x204):
            assert case.read(DRAG + offset, "<2f") == (.25, -.25)


def radial_capability(case):
    case.write(MENU + 0x700, "<Q", MENU)
    case.write(FRAME + 0x2808, "<Q", MENU + 0x700)
    case.uc.reg_write(UC_X86_REG_RAX, 0)
    case.uc.reg_write(UC_X86_REG_RBP, FRAME)
    case.uc.reg_write(UC_X86_REG_RSI, WORLD)
    case.uc.reg_write(UC_X86_REG_RSP, STACK)
    case.uc.emu_start(CAPABILITY, CAPABILITY + 6, count=500)
    assert case.uc.reg_read(UC_X86_REG_RIP) == CAPABILITY + 6
    return case.read(FRAME + 0x25d4, "<I")[0]


def test_trailer_radial_open(case):
    for site, length, menu_register in (
        (KEYBOARD_OPEN, 11, UC_X86_REG_R8), (CONTROLLER_OPEN, 10, UC_X86_REG_R14),
    ):
        case.write(FRAME + 0x25d4, "<I", 21)
        case.write(MENU + 0x18, "<2B", 0, 0)
        case.uc.reg_write(menu_register, MENU)
        case.uc.reg_write(UC_X86_REG_RBP, FRAME)
        case.uc.reg_write(UC_X86_REG_RSP, STACK)
        case.uc.emu_start(site, site + length, count=300)
        assert case.read(MENU + 0x18, "<BBB") == (1, 0, 21)


def test_truck_steering(case, steering, stock_release):
    for site, length, menu_register, winch in (
        (KEYBOARD_OPEN, 11, UC_X86_REG_R8, 0), (CONTROLLER_OPEN, 10, UC_X86_REG_R14, 1),
    ):
        native_choice(case, primary=0, secondary=0, capability=10)
        case.write(FRAME + 0x25d4, "<I", 10)
        case.write(MENU + 0x15, "<B", winch)
        case.write(MENU + 0x17, "<B", 0)
        case.uc.reg_write(menu_register, MENU)
        case.uc.emu_start(site, site + length, count=300)
        assert case.uc.reg_read(UC_X86_REG_RIP) == site + length
        case.uc.reg_write(UC_X86_REG_R9, winch)
        test_caption(case, WINCH_TITLE, UC_X86_REG_R10, 0x143C42BB6, b"LOCK TRAILER STEERING")
        case.uc.reg_write(UC_X86_REG_RCX, MENU)
        case.uc.emu_start(RELEASE, DISMISS_MENU, count=700)
        assert case.read(steering, "<Q") == (1,)
        test_wheel_physics(case, locked=True)

        native_choice(case, primary=0, secondary=0, capability=10)
        case.write(MENU + 0x15, "<B", 1 - winch)
        test_caption(case, WINCH_HELP, UC_X86_REG_RAX, 0x143C432CF,
                     b"SELECT WINCH" if not winch else b"PUT AWAY WINCH")
        case.uc.reg_write(UC_X86_REG_RCX, MENU)
        case.uc.reg_write(UC_X86_REG_R9, winch)
        case.uc.emu_start(RELEASE, stock_release, count=500)
        assert case.uc.reg_read(UC_X86_REG_RIP) == stock_release
        assert case.read(steering, "<Q") == (1,)

        native_choice(case, primary=0, secondary=1, capability=10)
        test_caption(case, SECONDARY_TITLE, UC_X86_REG_R10, 0x143C42BB6, b"PTO ON")
        native_choice(case, primary=0, secondary=0, capability=10)
        case.write(MENU + 0x15, "<B", winch)
        test_caption(case, WINCH_HELP, UC_X86_REG_RAX, 0x143C432CF,
                     b"ALLOW THE TRAILER WHEELS TO SELF-STEER")
        case.uc.reg_write(UC_X86_REG_RCX, MENU)
        case.uc.reg_write(UC_X86_REG_R9, winch)
        case.uc.emu_start(RELEASE, DISMISS_MENU, count=700)
        assert case.read(steering, "<Q") == (0,)
        test_wheel_physics(case, locked=False)


def test_bare_man_and_drag_first(case, steering):
    # A single drawbar must leave the MAN's empty-arm PTO available to either
    # input mode. Driving the rigid with a body uses its normal capability.
    assert radial_capability(case) == 10
    native_choice(case, primary=0, secondary=1, capability=10)
    test_caption(case, SECONDARY_TITLE, UC_X86_REG_R10, 0x143C42BB6, b"LOCK TRAILER STEERING")
    case.uc.emu_start(RELEASE, DISMISS_MENU, count=700)
    assert case.read(steering, "<Q") == (1,)
    native_choice(case, primary=1, secondary=0, capability=10)
    test_caption(case, PRIMARY_TITLE, UC_X86_REG_R10, 0x143C42BB6, b"PTO ON")
    native_choice(case, primary=1, secondary=0, capability=10)
    case.uc.emu_start(RELEASE, DISMISS_MENU, count=700)
    assert case.uc.reg_read(UC_X86_REG_RIP) == DISMISS_MENU
    assert case.read(MAN_PTO_SELECTION, "<QQ") == (1, 1)
    assert radial_capability(case) == 17
    native_choice(case, primary=1, secondary=0, capability=17)
    test_caption(case, PRIMARY_HELP, UC_X86_REG_RAX, 0x143C432CF,
                 b"STOP HYDRAULICS AND RESTORE STEERING")
    native_choice(case, primary=1, secondary=0, capability=17)
    case.uc.emu_start(RELEASE, DISMISS_MENU, count=700)
    assert case.read(MAN_PTO_SELECTION, "<QQ") == (0, 0)
    native_choice(case, primary=0, secondary=1, capability=10)
    case.uc.emu_start(RELEASE, DISMISS_MENU, count=700)
    assert case.read(steering, "<Q") == (0,)

    rigid_body = DRAG + 0x238
    case.write(WORLD + 0x29f8, "<Q", 2)
    case.write(rigid_body, "<QQ", 1, 0)
    case.write(rigid_body + 0x230, "<3B", 0, 0, 2)
    case.key(rigid_body + 0x48, TEXT + 0x400, b"runtime-low-loader-0")
    assert radial_capability(case) == 5
    case.write(WORLD + 0x29f8, "<Q", 1)


def main():
    case = Fixture(sys.argv[1], sys.argv[2].encode("ascii"))
    section = next(item for item in case.pe.sections if item.Name.rstrip(b"\0") in (b".manptoi", b".ptodata"))
    steering = case.base + section.VirtualAddress + VIEW_OFFSET + 24
    assert section.Misc_VirtualSize >= VIEW_OFFSET + 24 + STEERING_STATE_SIZE
    assert case.load_game_page(case.uc, None, steering, 8, 0, None)
    # The game loader normally resolves the PTO panel callback.
    if PTO_RADIAL_CALLBACK_IAT >> 12 != steering >> 12:
        assert case.load_game_page(case.uc, None, PTO_RADIAL_CALLBACK_IAT, 8, 0, None)
    case.write(PTO_RADIAL_CALLBACK_IAT, "<Q", IMPORTS + 4)
    case.write(FRAME + 0x27f0, "<Q", WORLD)
    # Test stock releases by stopping at the first branch of the MAN seed, before
    # it owns the remainder of the Control Dial handler.
    installed = case.pe.get_data(RELEASE - case.base, 9)
    route = RELEASE + 5 + unpack("<i", installed[1:5])[0]
    branch_code = case.pe.get_data(route - case.base, 0x800)
    stock = branch_code.index(b"\xc6\x41\x1a\x02") + 9
    assert branch_code[stock] == 0xe9
    stock_release = route + stock + 5 + unpack("<i", branch_code[stock + 1:stock + 5])[0]

    assert case.frame() == 0
    test_truck_steering(case, steering, stock_release)
    assert case.frame(0x76) == 1
    case.frame()
    test_trailer_radial_open(case)

    native_choice(case, primary=0, secondary=1)
    test_caption(case, SECONDARY_TITLE, UC_X86_REG_R10, 0x143C42BB6, b"LOCK TRAILER STEERING")
    native_choice(case, primary=1, secondary=0)
    case.uc.emu_start(RELEASE, stock_release, count=400)
    assert case.read(steering, "<Q") == (0,)
    native_choice(case, primary=0, secondary=1)
    case.uc.emu_start(RELEASE, DISMISS_MENU, count=700)
    assert case.read(steering, "<Q") == (1,)
    assert case.read(MENU + 0x1a, "<B") == (2,)
    test_wheel_physics(case, locked=True)
    native_choice(case, primary=0, secondary=1)
    test_caption(case, SECONDARY_HELP, UC_X86_REG_RAX, 0x143C432CF,
                 b"ALLOW THE TRAILER WHEELS TO SELF-STEER")

    native_choice(case, primary=0, secondary=1)
    case.uc.emu_start(RELEASE, DISMISS_MENU, count=700)
    assert case.read(steering, "<Q") == (0,)
    test_wheel_physics(case, locked=False)

    test_bare_man_and_drag_first(case, steering)

    case.write(DRAG, "<Q", 0)
    assert case.frame() == 0
    native_choice(case, primary=0, secondary=0, capability=10)
    case.write(MENU + 0x15, "<B", 0)
    case.write(MENU + 0x17, "<B", 0)
    case.uc.reg_write(UC_X86_REG_R9, 0)
    test_caption(case, WINCH_TITLE, UC_X86_REG_R10, 0x143C42BB6, b"NO WINCH", stored_title=True)
    case.uc.reg_write(UC_X86_REG_RCX, MENU)
    case.uc.emu_start(RELEASE, DISMISS_MENU, count=500)
    assert case.uc.reg_read(UC_X86_REG_RIP) == DISMISS_MENU
    assert case.read(steering, "<Q") == (0,)
    case.write(DRAG, "<Q", 1)

    # A different trailer identity or owner never inherits this machine's lock.
    case.write(steering, "<Q", 1)
    case.write(DRAG + 8, "<Q", 12)
    test_wheel_physics(case, locked=False)
    case.write(DRAG + 8, "<Q", 0)
    case.key(DRAG + 0x48, TEXT + 0x100, b"ordinary-platform")
    test_wheel_physics(case, locked=False)
    print("Both Equipment inputs can toggle steering in Truck and Trailer modes with a hitched drawbar.")
    print("PTO stays available, the rigid body still resolves, and wheels retain native roll and suspension.")


if __name__ == "__main__":
    main()
