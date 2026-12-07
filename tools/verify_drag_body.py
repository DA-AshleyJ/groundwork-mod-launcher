"""Exercise the emitted ground hook and the native body binding lifecycle."""
import json
from math import asin, atan2, cos, hypot, sin
from pathlib import Path
from struct import pack, unpack
import sys

from capstone import CS_ARCH_X86, CS_MODE_64, Cs
from keystone import KS_ARCH_X86, KS_MODE_64, Ks
from unicorn import UC_HOOK_CODE
from unicorn.x86_const import (
    UC_X86_REG_R8, UC_X86_REG_R9, UC_X86_REG_R12, UC_X86_REG_RAX, UC_X86_REG_RCX,
    UC_X86_REG_RDX, UC_X86_REG_RIP, UC_X86_REG_RSP, UC_X86_REG_XMM0, UC_X86_REG_XMM1,
    UC_X86_REG_XMM2,
)

from verify_drag_hooklift import CARGO, DRAG, Fixture, STACK, TEXT, WORLD
from runtime.man_drag_body import (
    BODY_BOUNDS_ORIGINAL, BODY_BOUNDS_SITE, NATIVE_TERRAIN_HEIGHT, build_drag_body_toggle,
    patch_drag_body_retention,
)
from runtime.man_drag_geometry import PARKED_BIND_Y_DELTA_M, rotate
from runtime.man_drag_hooklift import F6, INPUT_SITE, flatbed_restraint
from runtime.man_wagon_drag import MAN_FLATBED


PROGRAM = 0x1527FC000
RETURN = TEXT + 0x740
FLATBED = DRAG + 0x238
OTHER_OWNER = FLATBED + 0x238
EXTRA_LOAD = CARGO + 0x700
NATIVE_TRAILER_LOOKUP = 0x147EA6830
CATALOGUE = TEXT + 0x580
CATALOGUE_ROW = TEXT + 0x5a0


def assemble_test_hooks(case, motion, drawbar_id):
    assembler = Ks(KS_ARCH_X86, KS_MODE_64)
    case.uc.mem_map(PROGRAM, 0x1000)
    address = PROGRAM

    def stub(source, refs, site):
        nonlocal address
        assert refs == {}
        begin = address
        code = bytes(assembler.asm(source, begin)[0])
        case.uc.mem_write(begin, code)
        address += len(code)
        return begin

    def compare(register, ident, fail):
        return "\n".join(
            f"cmp byte ptr [{register}+{index}],{value}; jne {fail}"
            for index, value in enumerate(ident)
        )

    def jump(site, original, target):
        assert case.load_game_page(case.uc, None, site, 1, 0, None)
        assert case.uc.mem_read(site, len(original)) == original
        branch = b"\xe9" + pack("<i", target - site - 5)
        case.uc.mem_write(site, branch.ljust(len(original), b"\x90"))

    assert build_drag_body_toggle(stub, compare, drawbar_id=drawbar_id, track=motion) == PROGRAM
    patch_drag_body_retention(jump, stub, compare, drawbar_id=drawbar_id, track=motion)


def toggle_entry(case, motion, drawbar_id):
    installed = case.pe.get_data(BODY_BOUNDS_SITE - case.base, 5)
    if installed == BODY_BOUNDS_ORIGINAL[:5]:
        assemble_test_hooks(case, motion, drawbar_id)
        return PROGRAM
    assert installed[:1] == b"\xe9"
    branch = case.pe.get_data(INPUT_SITE - case.base, 5)
    assert branch[:1] == b"\xe9"
    publisher = INPUT_SITE + 5 + unpack("<i", branch[1:])[0]
    disassembler = Cs(CS_ARCH_X86, CS_MODE_64)
    saw_key = False
    previous = None
    for instruction in disassembler.disasm(case.pe.get_data(publisher-case.base, 2100), publisher):
        if instruction.mnemonic == "mov" and instruction.op_str == f"ecx, {F6:#x}":
            saw_key = True
        if saw_key and instruction.mnemonic == "call" and instruction.op_str == "rax":
            assert previous.mnemonic == "lea" and previous.op_str.startswith("rax, [rip")
            return instruction.address + unpack("<i", previous.bytes[-4:])[0]
        previous = instruction
    raise AssertionError("F6 does not call the body toggle in the installed publisher")


class ToggleFixture(Fixture):
    def __init__(self, executable, drawbar_id, motion):
        super().__init__(executable, drawbar_id)
        self.toggle_entry = toggle_entry(self, motion, drawbar_id)
        self.write(WORLD + 0x29f8, "<Q", 3)
        self.write(DRAG + 0x70, "<QQQ", 4, CARGO, 0)
        self.write(DRAG + 0x90, "<I", 2)
        self.write(DRAG + 0x178, "<7f", 0.0, 0.0, 0.0, 1.0, 23.0, 0.0, -42.0)
        self.write(DRAG + 0x1e4, "<f", 1.0)
        self.key(FLATBED + 0x48, TEXT + 0x500, MAN_FLATBED)
        self.write(FLATBED + 0x232, "<B", 4)
        self.write(FLATBED + 0x60, "<QQ", EXTRA_LOAD, 1)
        self.write(FLATBED + 0x88, "<QI", 7, 1)
        self.write(FLATBED + 0xa4, "<4f", 7200.0, 0.2, 1.3, -1.8)
        self.write(EXTRA_LOAD + 0x1c, "<4f", 350.0, -0.3, 1.1, 1.6)
        self.height = 0.0
        self.malloc = TEXT + 0x800
        self.samples = []
        rotation, translation = flatbed_restraint(motion["samples"][-1], motion["deck_offset_m"])
        loading_shift = rotate((0.0, PARKED_BIND_Y_DELTA_M, 0.0), rotation)
        self.position = tuple(sum(values) for values in zip(
            (23.0, 0.0, -42.0), translation, loading_shift, strict=True
        ))
        self.rotation = rotation
        self.park_loading_body()
        terrain = NATIVE_TERRAIN_HEIGHT
        memcmp, memcpy = 0x1493F790C, 0x1493F7900
        native_alloc = 0x148EDE6B0
        heap_api = TEXT + 0x700
        get_heap_iat, free_iat = 0x1497F9C00, 0x1497F9BF8
        for address in (get_heap_iat, free_iat):
            if not any(lo <= address <= hi for lo, hi, _ in self.uc.mem_regions()):
                assert self.load_game_page(self.uc, None, address, 1, 0, None)
            self.write(address, "<Q", heap_api)
        for address, action in (
            (terrain, self.terrain),
            (memcmp, self.memcmp),
            (memcpy, self.memcpy),
            (native_alloc, self.allocate),
            (heap_api, lambda: 1),
            (0x1493F7978, lambda: self.native_float(hypot)),
            (0x1493F797E, lambda: self.native_float(atan2)),
            (0x1493F79E4, lambda: self.return_float(asin(self.xmm_float(UC_X86_REG_XMM0)))),
        ):
            if not any(lo <= address <= hi for lo, hi, _ in self.uc.mem_regions()):
                assert self.load_game_page(self.uc, None, address, 1, 0, None)
            self.uc.mem_write(address, b"\xc3")
            self.uc.hook_add(UC_HOOK_CODE, self.run_stub, action, begin=address, end=address)

    def run_stub(self, cpu, address, size, action):
        result = action()
        if result is not None:
            cpu.reg_write(UC_X86_REG_RAX, result & ((1 << 64) - 1))

    def terrain(self):
        assert self.uc.reg_read(UC_X86_REG_RCX) == WORLD + 0x1958
        self.samples.append((self.xmm_float(UC_X86_REG_XMM1), self.xmm_float(UC_X86_REG_XMM2)))
        self.return_float(self.height)

    def xmm_float(self, register):
        return unpack("<f", pack("<I", self.uc.reg_read(register) & 0xffffffff))[0]

    def return_float(self, value):
        self.uc.reg_write(UC_X86_REG_XMM0, unpack("<I", pack("<f", value))[0])

    def native_float(self, operation):
        self.return_float(operation(self.xmm_float(UC_X86_REG_XMM0), self.xmm_float(UC_X86_REG_XMM1)))

    def memcmp(self):
        left, right, length = (self.uc.reg_read(reg) for reg in
                               (UC_X86_REG_RCX, UC_X86_REG_RDX, UC_X86_REG_R8))
        a, b = (self.uc.mem_read(address, length) for address in (left, right))
        return (a > b) - (a < b)

    def memcpy(self):
        destination, source, length = (self.uc.reg_read(reg) for reg in
                                       (UC_X86_REG_RCX, UC_X86_REG_RDX, UC_X86_REG_R8))
        self.uc.mem_write(destination, bytes(self.uc.mem_read(source, length)))
        return destination

    def allocate(self):
        result = self.malloc
        self.malloc += self.uc.reg_read(UC_X86_REG_R8)
        assert self.malloc < STACK - 0x400
        return result

    def park_loading_body(self, offset_x=0.0, rotation=None):
        x, y, z = self.position
        self.write(FLATBED + 0x178, "<7f", *(rotation or self.rotation), x + offset_x, y, z)

    def toggle(self):
        self.write(STACK - 8, "<Q", RETURN)
        self.uc.reg_write(UC_X86_REG_RSP, STACK - 8)
        self.uc.reg_write(UC_X86_REG_RCX, WORLD)
        self.uc.reg_write(UC_X86_REG_RDX, DRAG)
        self.uc.emu_start(self.toggle_entry, RETURN, count=5000)
        assert self.uc.reg_read(UC_X86_REG_RIP) == RETURN
        return self.uc.reg_read(UC_X86_REG_RAX)


def verify_native_retention(case, drawbar_id):
    flatbed_key = case.read(FLATBED + 0x48, "<Q")[0]
    owner_key = case.read(DRAG + 0x48, "<Q")[0]
    case.key(CATALOGUE_ROW + 8, TEXT + 0x600, MAN_FLATBED)

    def lookup(owner, *, loaded):
        case.write(CATALOGUE, "<QQ", CATALOGUE_ROW, CATALOGUE_ROW + 0x20)
        case.write(CATALOGUE_ROW + 0x18, "<B", loaded)
        case.write(STACK, "<Q", RETURN)
        case.write(STACK + 0x28, "<Q", len(drawbar_id))
        case.uc.reg_write(UC_X86_REG_RSP, STACK)
        case.uc.reg_write(UC_X86_REG_RCX, CATALOGUE)
        case.uc.reg_write(UC_X86_REG_RDX, flatbed_key)
        case.uc.reg_write(UC_X86_REG_R8, len(MAN_FLATBED))
        case.uc.reg_write(UC_X86_REG_R9, owner_key)
        case.uc.reg_write(UC_X86_REG_R12, owner)
        case.uc.emu_start(NATIVE_TRAILER_LOOKUP, RETURN, count=500)
        assert case.uc.reg_read(UC_X86_REG_RIP) == RETURN
        return case.uc.reg_read(UC_X86_REG_RAX)

    assert lookup(DRAG, loaded=False) == CATALOGUE_ROW
    assert lookup(DRAG, loaded=True) == CATALOGUE_ROW
    assert lookup(OTHER_OWNER, loaded=True) == 0
    assert lookup(OTHER_OWNER, loaded=False) == CATALOGUE_ROW

    limits = TEXT + 0x680
    case.write(limits + 0x50, "<f", 8.39)
    accepted = BODY_BOUNDS_SITE + len(BODY_BOUNDS_ORIGINAL)
    rejected = 0x14788d5cb

    def bounds(owner, z):
        def stop(cpu, address, size, _):
            cpu.emu_stop()

        stops = [case.uc.hook_add(UC_HOOK_CODE, stop, begin=address, end=address)
                 for address in (accepted, rejected)]
        case.write(CARGO + 0x38, "<f", z)
        case.uc.reg_write(UC_X86_REG_R8, limits)
        case.uc.reg_write(UC_X86_REG_RDX, CARGO)
        case.uc.reg_write(UC_X86_REG_R12, owner)
        case.uc.reg_write(UC_X86_REG_XMM2, unpack("<I", pack("<f", abs(z)))[0])
        case.uc.emu_start(BODY_BOUNDS_SITE, 0, count=250)
        for handle in stops:
            case.uc.hook_del(handle)
        return case.uc.reg_read(UC_X86_REG_RIP)

    live_file_z = case.read(CARGO + 0x38, "<f")[0]
    assert bounds(DRAG, live_file_z) == accepted
    assert bounds(OTHER_OWNER, live_file_z) == rejected
    assert bounds(DRAG, -9.15) == rejected
    assert bounds(DRAG, -3.75) == accepted
    assert bounds(DRAG, 8.72) == rejected
    case.write(CARGO + 0x38, "<f", live_file_z)


def main():
    executable, ident, motion_file = sys.argv[1:]
    motion = json.loads(Path(motion_file).read_text(encoding="utf-8"))
    drawbar_id = ident.encode("ascii")
    case = ToggleFixture(executable, drawbar_id, motion)
    baseline = case.read(FLATBED + 0xa4, "<4f")
    extra_baseline = case.read(EXTRA_LOAD + 0x1c, "<4f")

    case.write(DRAG + 0x1e4, "<f", .94)
    assert case.toggle() == 0
    assert not case.samples
    case.write(DRAG + 0x1e4, "<f", 1.0)
    case.height = -.4
    assert case.toggle() == 0
    assert len(case.samples) == 1
    case.height = 0.0

    case.park_loading_body(.35)
    assert case.toggle() == 0
    case.park_loading_body(rotation=(0.0, sin(.1), 0.0, cos(.1)))
    assert case.toggle() == 0
    case.park_loading_body()
    case.write(OTHER_OWNER + 0x78, "<QQ", CARGO, 1)
    assert case.toggle() == 0
    case.write(OTHER_OWNER + 0x80, "<Q", 0)
    assert case.read(DRAG + 0x80, "<Q") == (0,)
    assert case.read(FLATBED + 0xa4, "<4f") == baseline

    assert case.toggle() == 1, "Native bind rejected the aligned loaded flatbed"
    assert case.read(DRAG + 0x80, "<Q") == (1,)
    assert case.read(CARGO + 0x40, "<B") == (2,)
    assert case.read(CARGO + 0x2c, "<f") == (9350.0,)
    key, length = case.read(CARGO + 8, "<QQ")
    assert key != case.read(FLATBED + 0x48, "<Q")[0]
    assert case.uc.mem_read(key, length) == MAN_FLATBED
    assert case.read(FLATBED + 0x88, "<QI") == (7, 1)
    assert case.read(FLATBED + 0x232, "<B") == (0,)
    assert abs(case.read(FLATBED + 0xac, "<f")[0] - baseline[2] - PARKED_BIND_Y_DELTA_M) < 1e-6
    assert abs(case.read(EXTRA_LOAD + 0x24, "<f")[0] - extra_baseline[2] - PARKED_BIND_Y_DELTA_M) < 1e-6
    verify_native_retention(case, drawbar_id)

    case.height = .30
    assert case.toggle() == 0
    case.height = 0.0
    case.write(DRAG + 0x1e4, "<f", .3)
    assert case.toggle() == 0
    assert case.read(DRAG + 0x80, "<Q") == (1,)
    case.write(DRAG + 0x1e4, "<f", 1.0)
    assert case.toggle() == 1
    assert case.read(DRAG + 0x80, "<Q") == (0,)
    assert case.read(DRAG, "<Q") == (1,)
    assert case.read(FLATBED + 0x232, "<B") == (4,)
    assert case.read(FLATBED + 0x88, "<QI") == (7, 1)
    assert case.read(FLATBED + 0xa4, "<4f") == baseline
    assert case.read(EXTRA_LOAD + 0x1c, "<4f") == extra_baseline
    assert all(abs(a-b) < 1e-4 for a,b in zip(case.read(FLATBED + 0x188, "<3f"), case.position))
    assert case.toggle() == 1
    print("Native ground hook acquires, releases and reacquires the same loaded flatbed.")


if __name__ == "__main__":
    main()
