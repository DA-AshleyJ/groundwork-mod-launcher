"""Check the linked Equipment choice using both Groundwork radial input paths."""
import json
from pathlib import Path
from struct import pack
import sys

from unicorn import UC_HOOK_CODE
from unicorn.x86_const import (
    UC_X86_REG_R8, UC_X86_REG_R10, UC_X86_REG_R12, UC_X86_REG_R15, UC_X86_REG_RAX,
    UC_X86_REG_RBP, UC_X86_REG_RBX, UC_X86_REG_RCX, UC_X86_REG_RDI, UC_X86_REG_RDX,
    UC_X86_REG_R14, UC_X86_REG_RIP, UC_X86_REG_RSI,
    UC_X86_REG_RSP, UC_X86_REG_XMM0, UC_X86_REG_XMM6,
)

from verify_drag_body import FLATBED, ToggleFixture
from verify_drag_hooklift import CARGO, DRAG, FRAME, MACHINE, STACK, STATE, TEXT, WORLD
from runtime.man_drag_equipment import (
    CAPTIONS, DISPATCH_SITE, DISPATCH_ORIGINAL, HELP_SITE, NATIVE_DISMISS, NATIVE_DRAWBAR_ACTION,
    NATIVE_QUEUE, OPEN_SITES, RIGID_REQUEST_BODY_SCAN, RIGID_REQUEST_QUEUE, RIGID_REQUEST_RESET,
    TITLE_SITE,
)
from runtime.man_drag_hooklift import TARGET
from runtime.man_drag_steering import RELEASE
from runtime.man_wagon_drag import PTO_POWERED, NATIVE_MAN
from runtime.pto_gameplay_gate import VIEW_OFFSET


MENU = TEXT + 0x760
ACTUAL_INPUT = TEXT + 0x710
SELECTORS = (
    (0x1448F7DF2, 0x1448F7FA5, UC_X86_REG_RBX, UC_X86_REG_XMM0, 64.0),
    (0x1448FC940, 0x1448FCCBD, UC_X86_REG_R14, UC_X86_REG_XMM6, 1.0),
)
SELECTOR_REFERENCE = TEXT + 0x720


class EquipmentFixture(ToggleFixture):
    def __init__(self, executable, drawbar_id, motion):
        super().__init__(executable, drawbar_id, motion)
        view = next(section for section in self.pe.sections if section.Name.rstrip(b"\0") == b".manptoi")
        self.pending = self.base + view.VirtualAddress + VIEW_OFFSET + 21
        for address in (self.pending, STATE, PTO_POWERED):
            if not any(lo <= address <= hi for lo, hi, _ in self.uc.mem_regions()):
                assert self.load_game_page(self.uc, None, address, 1, 0, None)
        self.write(FRAME + 0x27f0, "<Q", WORLD)
        self.write(FRAME + 0x2608, "<Q", MENU)
        self.write(FRAME + 0x2808, "<Q", SELECTOR_REFERENCE)
        self.write(SELECTOR_REFERENCE + 0x10, "<Q", ACTUAL_INPUT)
        self.write(STACK + 0x60, "<Q", ACTUAL_INPUT)
        self.write(PTO_POWERED, "<B", 0)

    def initialise_choice(self, target, *, stock_rope=False):
        self.uc.mem_write(MENU, bytes(0x28))
        self.write(MENU + 0x14, "<B", 1)
        self.write(MENU + 0x1a, "<B", 10)
        self.write(FRAME + 0x25d8, "<B", stock_rope)
        self.write(MENU + 0x16, "<B", stock_rope)
        self.write(STATE + TARGET, "<B", target)
        self.write(self.pending, "<B", 0)

    def open(self, device):
        site, original, *_ = OPEN_SITES[device]
        registers = (UC_X86_REG_R8, UC_X86_REG_R14)
        self.uc.reg_write(registers[device], MENU)
        self.uc.reg_write(UC_X86_REG_RDX, ACTUAL_INPUT)
        self.uc.reg_write(UC_X86_REG_RCX, 71)
        self.enter(site, site + len(original))
        if device == 0:
            assert self.read(ACTUAL_INPUT, "<I") == (71,)

    def title(self, site, label_name):
        self.uc.reg_write(UC_X86_REG_R10, MENU)
        self.uc.reg_write(UC_X86_REG_RAX, MENU)
        end = site + (13 if site == TITLE_SITE else 12)
        size = UC_X86_REG_R14 if site == TITLE_SITE else UC_X86_REG_RCX
        self.enter(site, end)
        caption = self.uc.reg_read(UC_X86_REG_RAX)
        count = self.uc.reg_read(size)
        if not any(lo <= caption <= hi for lo, hi, _ in self.uc.mem_regions()):
            assert self.load_game_page(self.uc, None, caption, count, 0, None)
        assert bytes(self.uc.mem_read(caption, count)) == label_name

    def select(self, device):
        site, end, menu_reg, pointer_reg, point = SELECTORS[device]
        self.uc.reg_write(menu_reg, MENU)
        self.uc.reg_write(UC_X86_REG_RDI, ACTUAL_INPUT)
        self.uc.reg_write(pointer_reg, int.from_bytes(pack("<4f", point, 0.0, 0.0, 0.0), "little"))
        self.enter(site, end)
        assert self.read(MENU + 0x17, "<B") == (1,)
        assert self.read(MENU + 0x19, "<B") == (0,)
        assert self.read(MENU + 0x1b, "<B") == (0,)

    def dispatch(self, expected):
        # Stop at the original queue/dismiss site so the fixture can verify
        # the exact native action without exposing a real save or device.
        addresses = (NATIVE_DISMISS, NATIVE_QUEUE, DISPATCH_SITE + len(DISPATCH_ORIGINAL))
        stops = [self.uc.hook_add(UC_HOOK_CODE, lambda uc, *_: uc.emu_stop(),
                                  begin=address, end=address) for address in addresses]
        try:
            self.uc.reg_write(UC_X86_REG_RCX, MENU)
            self.enter(RELEASE, expected)
        finally:
            for stop in stops:
                self.uc.hook_del(stop)

    def enter(self, site, end):
        self.uc.reg_write(UC_X86_REG_RBP, FRAME)
        self.uc.reg_write(UC_X86_REG_RSP, STACK)
        self.uc.emu_start(site, end, count=2600)
        assert self.uc.reg_read(UC_X86_REG_RIP) == end


def verify_rigid_route(case):
    origin = case.pending + 2
    case.write(origin, "<B", 1)
    case.enter(RIGID_REQUEST_RESET, RIGID_REQUEST_RESET + 7)
    assert case.read(origin, "<B") == (0,)

    for action, origin_set in ((0x39, False), (0x36, True)):
        case.write(STACK + 0x5c, "<I", action)
        case.uc.reg_write(UC_X86_REG_R15, WORLD)
        case.enter(RIGID_REQUEST_QUEUE, RIGID_REQUEST_QUEUE + 11)
        assert case.read(origin, "<B") == (origin_set,)
        assert case.uc.reg_read(UC_X86_REG_RDX) == action

    case.write(DRAG, "<QQ", 1, 0)
    case.uc.reg_write(UC_X86_REG_R10, DRAG)
    case.enter(RIGID_REQUEST_BODY_SCAN, 0x14fb0ed26)
    case.uc.reg_write(UC_X86_REG_R10, FLATBED)
    case.enter(RIGID_REQUEST_BODY_SCAN, 0x14fb0ec78)

    case.write(DRAG + 0x1e4, "<f", 0.0)
    case.write(PTO_POWERED, "<B", 0)
    for origin_set, end in ((1, 0x14fb1127c), (0, 0x147897e53)):
        case.write(origin, "<B", origin_set)
        case.uc.reg_write(UC_X86_REG_R12, NATIVE_MAN)
        case.uc.reg_write(UC_X86_REG_R15, 0)
        case.uc.reg_write(UC_X86_REG_RBX, MACHINE)
        case.uc.reg_write(UC_X86_REG_R8, 0)
        case.uc.reg_write(UC_X86_REG_RCX, WORLD + 0x29e8)
        case.enter(0x147897e38, end)

    for origin_set, end in ((1, 0x147897e70), (0, 0x147897e82)):
        case.write(origin, "<B", origin_set)
        case.uc.reg_write(UC_X86_REG_RBX, MACHINE)
        case.uc.reg_write(UC_X86_REG_RCX, 0)
        case.uc.reg_write(UC_X86_REG_RDI, DRAG)
        case.enter(0x147897e7c, end)


def main():
    executable, ident, motion_file = sys.argv[1:]
    motion = json.loads(Path(motion_file).read_text(encoding="utf-8"))
    case = EquipmentFixture(executable, ident.encode("ascii"), motion)
    verify_rigid_route(case)
    for device in (0, 1):
        # Detached and stowed, from the Truck profile.
        case.initialise_choice(0)
        case.write(DRAG, "<Q", 0)
        case.write(DRAG + 0x1e4, "<f", 0.0)
        case.open(device)
        assert case.read(MENU + 0x16, "<B") == (1,)
        case.select(device)
        case.title(TITLE_SITE, CAPTIONS[0][0])
        case.title(HELP_SITE, CAPTIONS[0][1])
        case.dispatch(NATIVE_QUEUE)
        assert case.uc.reg_read(UC_X86_REG_RDX) == NATIVE_DRAWBAR_ACTION
        assert case.read(case.pending, "<B") == (0,)

        # Attached and stowed, from the Truck profile.
        case.initialise_choice(0)
        case.write(DRAG, "<QQ", 1, 0)
        case.open(device)
        case.select(device)
        case.title(TITLE_SITE, CAPTIONS[1][0])
        case.dispatch(NATIVE_QUEUE)

        # Trailer profile controls its own grounded loaded flatbed.
        case.initialise_choice(1)
        case.write(DRAG + 0x1e4, "<f", 1.0)
        case.write(DRAG + 0x80, "<Q", 0)
        case.open(device)
        case.select(device)
        case.title(TITLE_SITE, CAPTIONS[2][0])
        case.dispatch(NATIVE_DISMISS)
        assert case.read(case.pending, "<B") == (1,)
        case.frame()
        assert case.read(case.pending, "<B") == (0,)
        assert case.read(DRAG + 0x80, "<Q") == (1,)
        assert case.read(FLATBED + 0x88, "<QI") == (7, 1)

        case.initialise_choice(1)
        case.open(device)
        case.select(device)
        case.title(TITLE_SITE, CAPTIONS[3][0])
        case.dispatch(NATIVE_DISMISS)
        assert case.read(case.pending, "<B") == (1,)
        case.frame()
        assert case.read(case.pending, "<B") == (0,)
        assert case.read(DRAG + 0x80, "<Q") == (0,)
        assert case.read(FLATBED + 0x88, "<QI") == (7, 1)

        # Movement occurring while the dial's already open invalidates the
        # label, and movement between selection and use invalidates the pulse.
        case.initialise_choice(1)
        case.open(device)
        case.select(device)
        case.write(MACHINE + 0x5b4, "<f", .2)
        case.dispatch(NATIVE_DISMISS)
        assert case.read(case.pending, "<B") == (0,)
        case.write(case.pending, "<B", 1)
        case.frame()
        assert case.read(case.pending, "<B") == (0,)
        assert case.read(DRAG + 0x80, "<Q") == (0,)
        case.write(MACHINE + 0x5b4, "<f", 0.0)

        # Other vehicles do not repurpose the native rope control.
        case.initialise_choice(0, stock_rope=True)
        case.write(MACHINE + 0x616, "<B", 6)
        case.open(device)
        assert case.read(MENU + 0x16, "<B") == (1,)
        case.select(device)
        case.title(TITLE_SITE, b"RIGGING ROPE")
        case.dispatch(DISPATCH_SITE + len(DISPATCH_ORIGINAL))
        assert case.read(case.pending, "<B") == (0,)
        case.write(MACHINE + 0x616, "<B", NATIVE_MAN)

    print("Keyboard and controller Equipment sectors queue native drawbar and flatbed actions.")


if __name__ == "__main__":
    main()
