"""Verify attached-only control switching in the compiled Groundwork hooklift."""
from math import dist
from pathlib import Path
from struct import pack, unpack
import sys

import pefile
from unicorn import Uc, UC_ARCH_X86, UC_MODE_64, UC_HOOK_CODE, UC_HOOK_MEM_UNMAPPED
from unicorn.x86_const import (
    UC_X86_REG_RAX, UC_X86_REG_RBP, UC_X86_REG_RBX, UC_X86_REG_RCX, UC_X86_REG_RDX,
    UC_X86_REG_R9, UC_X86_REG_R11, UC_X86_REG_R13, UC_X86_REG_RIP, UC_X86_REG_RSI, UC_X86_REG_RSP,
    UC_X86_REG_XMM1, UC_X86_REG_XMM6,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from runtime.man_drag_hooklift import (
    ATTACHED, INPUT_SITE, JOURNAL_OPEN, JOURNAL_ORIGINAL,
    JOURNAL_SITE, PLATFORM_RENDER_SITE, STICK, TRAVEL,
)
from runtime.man_wagon_drag import MAN_ID, MAN_FLATBED, PTO_POWERED
from runtime.pto_gameplay_gate import SIGNATURE, SITES, VIEW_OFFSET

SCRATCH = 0x2100000000
WORLD, FRAME, MACHINE, DRAG, CARGO, TEXT, STACK, IMPORTS = (
    SCRATCH + offset for offset in (0x5000, 0x3000, 0x9000, 0xa000, 0xb000, 0xc000, 0xd000, 0xe000)
)
STATE = 0x14c8f3ff0
CLOCK = 0x7ffe0008
MAN_PTO_SELECTION = 0x14c8f3a80
MAN_HYDRAULICS = 0x14c8f3ad0
MAN_CAPTURE_ENTRY = 0x1473fc689
MAN_CAPTURE_RETURN = 0x1473fc69a
TIPPER_DECK = DRAG - 0x238


class Fixture:
    def __init__(self, executable, drag_id):
        self.pe = pefile.PE(executable, fast_load=True)
        self.base = self.pe.OPTIONAL_HEADER.ImageBase
        self.uc = Uc(UC_ARCH_X86, UC_MODE_64)
        self.uc.mem_map(SCRATCH, 0x10000)
        self.uc.mem_map(CLOCK & ~4095, 4096)
        self.uc.hook_add(UC_HOOK_MEM_UNMAPPED, self.load_game_page)
        self.uc.hook_add(UC_HOOK_CODE, self.dispatch_win32, begin=IMPORTS, end=IMPORTS+8)
        self.uc.mem_write(IMPORTS, b"\xc3" * 8)
        self.write(FRAME+0xd20, "<Q", WORLD)
        self.write(WORLD+0x29f0, "<QQ", DRAG, 1)
        self.write(WORLD+0x2e48, "<QQ", MACHINE, 1)
        self.write(WORLD+0x3170, "<Q", 0)
        self.key(MACHINE+8, TEXT, MAN_ID)
        self.key(DRAG+0x48, TEXT+0x100, drag_id)
        self.key(CARGO+8, TEXT+0x200, MAN_FLATBED)
        self.write(MACHINE+0x607, "<B", 1)
        self.write(MACHINE+0x616, "<B", 9)
        self.write(DRAG, "<QQ", 1, 0)
        self.write(DRAG+0x78, "<QQ", CARGO, 1)
        self.write(DRAG+0x230, "<3B", 1, 0, 2)
        self.write(CARGO+0x40, "<B", 2)
        self.write(CARGO+0x2c, "<f", 1800.)
        self.write(CARGO+0x30, "<3f", 0., .795, -1.942)
        self.keys = set()
        self.pressed = set()
        self.foreground = 41
        self.foreground_pid = 9
        self.now = 10_000_000

    def write(self, address, layout, *values):
        self.uc.mem_write(address, pack(layout, *values))

    def read(self, address, layout):
        from struct import calcsize
        return unpack(layout, self.uc.mem_read(address, calcsize(layout)))

    def key(self, address, data, key):
        self.uc.mem_write(data, key)
        self.write(address, "<QQ", data, len(key))

    def load_game_page(self, cpu, access, address, size, value, user):
        page = address & ~4095
        if not self.base <= page < self.base + self.pe.OPTIONAL_HEADER.SizeOfImage:
            return False
        cpu.mem_map(page, 4096)
        cpu.mem_write(page, self.pe.get_data(page-self.base, 4096).ljust(4096,b"\0"))
        for ordinal, iat in enumerate((0x1497f90a8,0x1497f9138,0x1497f9a08,0x1497f91a0)):
            if page <= iat < page+4096:
                self.write(iat, "<Q", IMPORTS+ordinal)
        return True

    def dispatch_win32(self, cpu, address, size, user):
        ordinal = address - IMPORTS
        result = self.foreground if ordinal == 0 else 9
        if ordinal == 1:
            self.write(cpu.reg_read(UC_X86_REG_RDX), "<I", self.foreground_pid)
        if ordinal == 3:
            key = cpu.reg_read(UC_X86_REG_RCX)
            result = (0x8000 if key in self.keys else 0) | (1 if key in self.pressed else 0)
            self.pressed.discard(key)
        cpu.reg_write(UC_X86_REG_RAX, result)
        # Win64 API callees may overwrite volatile R11, even when they fail.
        cpu.reg_write(UC_X86_REG_R11, 0xDEADBEEF)

    def frame(self, *keys, elapsed_ticks=166_667):
        self.keys = set(keys)
        self.now += elapsed_ticks
        self.write(CLOCK, "<Q", self.now)
        self.uc.reg_write(UC_X86_REG_RBP, FRAME)
        self.uc.reg_write(UC_X86_REG_RSP, STACK)
        self.uc.emu_start(INPUT_SITE, INPUT_SITE+5, count=3100)
        return self.read(STATE, "<B")[0]


def verify_linkage_draw(case, motion_path):
    import json
    with open(motion_path, encoding="utf-8") as handle:
        motion = json.load(handle)
    index = 3
    frame = 96
    sample = motion["samples"][frame]
    part = sample["parts"][index]
    name = (motion["name_prefix"] + f"{index:02d}").encode("ascii")
    case.uc.mem_write(TEXT+0x300,name)
    case.write(STACK+0x60,"<Q",TEXT+0x300)
    case.write(DRAG+0x1e4,"<f",sample["phase"])
    case.uc.reg_write(UC_X86_REG_RSI,DRAG)
    case.uc.reg_write(UC_X86_REG_R9,len(name))
    case.uc.reg_write(UC_X86_REG_RSP,STACK)
    for reg in (UC_X86_REG_XMM1, UC_X86_REG_XMM6):
        case.uc.reg_write(reg, 0x3f800000 << 96)
    case.uc.emu_start(PLATFORM_RENDER_SITE,0x143f67934,count=1500)
    x,y,z,_=case.read(STACK+0x270,"<4f")
    assert abs(x-part["translation"][0])<1.e-5
    assert abs(y-part["translation"][1])<1.e-5
    assert abs(z-part["translation"][2]-motion["deck_offset_m"])<1.e-5
    print("The native platform render branch reaches the moving hook's checked pose.")

def verify_panel_gameplay_view(case):
    section = next(part for part in case.pe.sections if part.Name.rstrip(b"\0") in (b".manptoi", b".ptodata"))
    rva = section.VirtualAddress + VIEW_OFFSET
    assert case.pe.get_data(rva, 8) == SIGNATURE, "The unified PTO DLL would hide the panel."
    address = case.base + rva
    case.uc.reg_write(UC_X86_REG_RBP, FRAME)
    case.uc.reg_write(UC_X86_REG_RBX, DRAG)
    case.uc.reg_write(UC_X86_REG_RSP, STACK)
    for sequence, (site, expected, active) in enumerate(SITES, 1):
        entry = case.base + site
        case.uc.emu_start(entry, entry + len(expected), count=12)
        assert case.read(address + 8, "<II") == (active, sequence)
    for opened in (1, 0):
        case.uc.reg_write(UC_X86_REG_RDX, opened)
        case.uc.emu_start(JOURNAL_SITE, JOURNAL_SITE + len(JOURNAL_ORIGINAL), count=12)
        assert case.read(address + 16, "<B") == (opened,)
        assert case.read(STATE + JOURNAL_OPEN, "<B") == (opened,)
    print("The unified PTO panel receives live gameplay, radial and Field Journal visibility signals.")


def verify_pickup_tracking(case, motion_path):
    import json

    from native_man_body_render_mux import PARKED_BIND_Y_DELTA_M
    from package_hooklift_template import multiply_rotation, rotate

    with open(motion_path, encoding="utf-8") as handle:
        motion = json.load(handle)
    bind_rotation = (0.0191157143563, 0.0, 0.0, 0.999817311764)
    bind_translation = (0.0, .515 + PARKED_BIND_Y_DELTA_M, -.83)
    offset = motion["deck_offset_m"]
    case.frame()
    assert case.frame(0x76) == 1
    case.frame()
    for key, terminal in ((0x4b, 1.0), (0x49, 0.0)):
        for _ in range(450):
            case.frame(key)
            phase, = case.read(DRAG + 0x1e4, "<f")
            rotation = case.read(CARGO + 0x1c, "<4f")
            translation = case.read(CARGO + 0x30, "<3f")
            body_rotation = multiply_rotation(rotation, bind_rotation)
            body_bind = rotate(bind_translation, rotation)
            bar = rotate((0.0, 1.24, 5.26), body_rotation)
            actual = tuple(a + b + c for a, b, c in zip(translation, body_bind, bar, strict=True))
            sample = phase * 256
            start = min(int(sample), 255)
            t = sample - start
            a, b = (motion["samples"][i]["pickup_pin"] for i in (start, start + 1))
            x, y, z = (v + t * (w - v) for v, w in zip(a, b, strict=True))
            assert dist(actual, (x, y, z + offset)) < .006, (phase, actual, (x, y, z + offset))
        assert phase == terminal
        case.frame()
    print("The flatbed pickup bar follows the hook within 6 mm through a full round trip.")


def verify_slow_frames(case):
    case.frame()
    case.pressed.add(0x76)
    assert case.frame(elapsed_ticks=625_000) == 1
    case.frame()
    before, = case.read(DRAG + 0x1e4, "<f")
    case.pressed.add(0x49)
    case.frame()
    after, = case.read(DRAG + 0x1e4, "<f")
    assert after < before
    case.frame()
    assert case.read(DRAG + 0x1e4, "<f") == (after,)
    for interval in (625_000, 1_000_000):
        case.frame(elapsed_ticks=interval)
        before, = case.read(DRAG + 0x1e4, "<f")
        for _ in range(8):
            case.frame(0x4b, elapsed_ticks=interval)
        after, = case.read(DRAG + 0x1e4, "<f")
        assert abs((after - before) - 8 * interval / 70_000_000) < 1e-6
    before, = case.read(DRAG + 0x1e4, "<f")
    case.frame(0x49, elapsed_ticks=8_000_000)
    after, = case.read(DRAG + 0x1e4, "<f")
    assert abs((before - after) - 1_500_000 / 70_000_000) < 1e-6
    case.frame()
    assert case.frame(0x76) == 0
    print("Tap selection, 16/10 FPS travel and bounded recovery after a stalled frame passed.")


def capture_powered_stick(case, steer):
    """Run the seed's complete MAN axis capture, including its native valve writer."""
    case.write(FRAME + 0x5e7c, "<f", steer)
    case.write(FRAME + 0x5e84, "<f", .75)
    case.uc.reg_write(UC_X86_REG_R13, MACHINE)
    case.uc.reg_write(UC_X86_REG_RSP, STACK)
    case.uc.emu_start(MAN_CAPTURE_ENTRY, MAN_CAPTURE_RETURN, count=1500)
    assert case.uc.reg_read(UC_X86_REG_RIP) == MAN_CAPTURE_RETURN


def verify_powered_target(case):
    case.write(FRAME + 0x7d58, "<Q", WORLD)
    case.write(WORLD + 0x29f0, "<QQ", TIPPER_DECK, 2)
    case.key(TIPPER_DECK + 0x48, TEXT + 0x400, b"runtime-low-loader-0")
    case.write(TIPPER_DECK, "<QQ", 1, 0)
    case.write(TIPPER_DECK + 0x232, "<B", 2)
    case.write(MAN_PTO_SELECTION, "<QQ", 1, 1)
    case.write(PTO_POWERED, "<B", 1)
    case.write(DRAG + 0x1e4, "<f", .5)
    case.frame()
    assert case.frame(0x76) == 1
    assert case.read(STATE + ATTACHED, "<B") == (1,)
    assert case.read(STATE + TRAVEL, "<H") == (500,)
    case.frame()
    # Leave a truck valve opening from before F7. The selection must retire it.
    case.write(MAN_HYDRAULICS, "<QQ2f", MACHINE, case.now - 166_667, .125, .125)
    for steer, expected in ((-.5, 63), (.5, -63)):
        capture_powered_stick(case, steer)
        assert case.read(TIPPER_DECK + 0x232, "<B") == (2,), (
            "Trailer steering reached the MAN transport actuator before the tipper diversion."
        )
        assert case.read(TIPPER_DECK + 0x1e4, "<f") == (0.0,)
        assert case.read(MAN_HYDRAULICS + 0x10, "<2f") == (0.0, 0.0)
        assert case.read(STATE + STICK, "<b") == (expected,)
        assert case.read(FRAME + 0x5e7c, "<f") == (0.0,)
        assert case.read(FRAME + 0x5e84, "<f") == (0.0,)
        before, = case.read(DRAG + 0x1e4, "<f")
        case.frame()
        after, = case.read(DRAG + 0x1e4, "<f")
        assert abs((after - before) - expected / 127 * 166_667 / 70_000_000) < 1e-6
    assert case.frame(0x76) == 0
    held = case.read(DRAG + 0x1e4, "<f")
    capture_powered_stick(case, -.5)
    assert case.read(TIPPER_DECK + 0x232, "<B") == (3,)
    assert case.read(MAN_HYDRAULICS + 0x14, "<f") == (.5,)
    assert case.frame() == 0
    assert case.read(DRAG + 0x1e4, "<f") == held
    assert case.frame(0x76) == 1
    case.write(DRAG, "<Q", 0)
    assert case.frame() == 0
    assert case.read(STATE + ATTACHED, "<I") == (0,)
    case.write(PTO_POWERED, "<B", 0)
    case.write(MAN_PTO_SELECTION, "<QQ", 0, 0)
    case.write(DRAG, "<Q", 1)
    case.write(WORLD + 0x29f0, "<QQ", DRAG, 1)
    case.frame()
    print("The native MAN valve stays shut in Trailer mode and resumes in Truck mode.")


def main():
    case = Fixture(sys.argv[1], sys.argv[2].encode("ascii"))
    assert case.frame() == 0
    assert case.frame(0x76) == 1
    assert case.frame(0x76) == 1
    # Input must centre after selecting a new machine.
    case.frame()
    for _ in range(20):
        assert case.frame(0x4b) == 1
    before, = case.read(DRAG+0x1e4, "<f")
    assert .03 < before < .055
    assert case.read(CARGO+0x2c, "<f") == (1800.,)
    assert case.read(CARGO+0x30, "<3f")[2] < -1.95
    case.foreground = 0
    assert case.frame(0x4b) == 1
    assert case.read(DRAG+0x1e4, "<f") == (before,)
    case.foreground = 41
    case.foreground_pid = 56
    assert case.frame(0x4b) == 1
    assert case.read(DRAG+0x1e4, "<f") == (before,)
    case.foreground_pid = 9
    assert case.frame(0x4b) == 1
    assert case.read(DRAG+0x1e4, "<f") == (before,)
    case.write(DRAG, "<Q", 0)
    assert case.frame() == 0
    assert case.frame(0x76) == 0
    case.write(DRAG, "<QQ", 1, 28)
    assert case.frame() == 0
    assert case.frame(0x76) == 0
    case.write(DRAG, "<QQ", 1, 0)
    assert case.frame() == 0
    case.write(STATE+JOURNAL_OPEN, "<B", 1)
    assert case.frame(0x76) == 0
    case.write(STATE+JOURNAL_OPEN, "<B", 0)
    assert case.frame() == 0
    assert case.frame(0x76) == 1
    assert case.frame() == 1
    assert case.frame(0x76) == 0
    print("F7 changes target only for the attached trailer. Detachment restores the MAN.")
    print("Held keys, focus, journal, foreign hitch, and independent body motion passed.")
    verify_slow_frames(case)
    verify_powered_target(case)
    verify_panel_gameplay_view(case)
    if len(sys.argv) > 3:
        verify_linkage_draw(case, sys.argv[3])
        verify_pickup_tracking(case, sys.argv[3])


if __name__ == "__main__":
    main()
