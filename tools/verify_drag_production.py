"""Run the drawbar's private model and calibration selectors with stock trailers."""

from pathlib import Path
from struct import pack, pack_into, unpack
import json
import sys

import pefile
from capstone import CS_ARCH_X86, CS_MODE_64, Cs
from capstone.x86 import X86_OP_MEM
from keystone import KS_ARCH_X86, KS_MODE_64, Ks
from unicorn import UC_ARCH_X86, UC_HOOK_MEM_FETCH_UNMAPPED, UC_HOOK_MEM_READ_UNMAPPED, UC_MODE_64, Uc
from unicorn import x86_const

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from runtime.man_drag_calibration import (DEFERRED_ROWS, DIRECT_ROWS, INDEXED_ROWS, PHYSICS_ROWS, STOCK_ROW,
                                  STOCK_ROW_SIZE, TOW_RANGE_CAPTURE, TOW_RANGE_SELECT, TOW_RANGE_USE,
                                  VISUAL_ROWS, patch_man_drag_calibration)
from runtime.man_drag_lamps import (DRAG_LAMP_KEY, LAMP_KEY_CONTINUATION, LAMP_KEY_SITE, LAMP_TABLE_ORIGINAL,
                            LAMP_TABLE_SITE, STOCK_LAMP_SIZE, STOCK_LAMP_TABLE,
                            default_drag_lamp_layout, patch_drag_lamps)
from runtime.man_drag_model import (DRAG_MODEL_KEY, DRAG_MODEL_TAG, ENQUEUE_MODEL, MODEL_NATIVE, MODEL_SITE,
                            QUEUE_SITES, TAG_NATIVE, TAG_SITE, patch_man_drag_model)
from runtime.man_wagon_drag import DRAWBAR_ID


CODE = 0x152000000
MEM = 0x160000000
STACK, FRAME, RECORD, KEY = (MEM + offset for offset in (0x1000, 0x2000, 0x3000, 0x4000))
DESCRIPTOR, WORLD = MEM + 0x4400, MEM + 0x5000
REGISTER = {name[11:].lower(): value for name, value in vars(x86_const).items()
            if name.startswith("UC_X86_REG_")}

STOCK_PLATFORM = b"models/platform-trailer.glb"
UK_PLATFORM = b"models/aggregate-tipper.glb"


class Fixture:
    def __init__(self, path):
        self.pe = pefile.PE(str(path), fast_load=True)
        self.base = self.pe.OPTIONAL_HEADER.ImageBase
        self.cpu = Uc(UC_ARCH_X86, UC_MODE_64)
        self.cpu.mem_map(CODE, 0x10000)
        self.cpu.mem_map(MEM, 0x10000)
        self.pages = set()
        self.cursor = CODE
        self.asm = Ks(KS_ARCH_X86, KS_MODE_64)
        self.cpu.hook_add(UC_HOOK_MEM_READ_UNMAPPED | UC_HOOK_MEM_FETCH_UNMAPPED,
                          self.on_unmapped)

    def read(self, address, size):
        return self.pe.get_data(address - self.base, size)

    def map_page(self, address):
        page = address & ~0xFFF
        if page not in self.pages:
            self.cpu.mem_map(page, 0x1000)
            self.cpu.mem_write(page, self.read(page, 0x1000))
            self.pages.add(page)

    def on_unmapped(self, cpu, access, address, size, value, userdata):
        self.map_page(address)
        return True

    def jump(self, address, original, target):
        self.map_page(address)
        assert self.cpu.mem_read(address, len(original)) == original
        replacement = b"\xe9" + pack("<i", target - address - 5)
        self.cpu.mem_write(address, replacement.ljust(len(original), b"\x90"))

    def stub(self, source, refs, site, *, extra_stack=None):
        start = (self.cursor + 15) & ~15
        markers = {name: pack("<Q", 0xD126F273C2EF8001 + index)
                   for index, name in enumerate(refs)}
        source += "\n" + "\n".join(f"{name}: .byte {','.join(map(str, marker))}"
                                   for name, marker in markers.items())
        code = bytearray(self.asm.asm(source, start)[0])
        for name, target in refs.items():
            marker = code.index(markers[name])
            at, = (index for index in range(marker - 6)
                   if code[index] >> 4 == 4 and code[index + 1] == 0x8D
                   and code[index + 2] & 0xC7 == 5
                   and index + 7 + unpack("<i", code[index + 3:index + 7])[0] == marker)
            pack_into("<i", code, at + 3, target - start - at - 7)
        self.cpu.mem_write(start, bytes(code))
        self.cursor = start + len(code)
        return start

    @staticmethod
    def compare(register, identity, failure):
        return "\n".join(f"cmp byte ptr [{register}+{index}], {value}; jne {failure}"
                         for index, value in enumerate(identity))

    def embed(self, data):
        start = (self.cursor + 15) & ~15
        self.cpu.mem_write(start, data)
        self.cursor = start + len(data)
        return start

    def registers(self, **values):
        for register, value in values.items():
            self.cpu.reg_write(REGISTER[register], value)

    def reg(self, register):
        return self.cpu.reg_read(REGISTER[register])

    def trailer(self, identity, kind):
        self.cpu.mem_write(KEY, identity or DRAWBAR_ID)
        self.cpu.mem_write(RECORD + 0x48, pack("<QQ", KEY if identity else 0,
                                              len(identity or DRAWBAR_ID)))
        self.cpu.mem_write(RECORD + 0x230, bytes((kind,)))
        self.registers(rsp=STACK, r11=0x76FEEE, rflags=0x246)

    def run(self, site, length):
        self.cpu.emu_start(site, site + length, count=500)
        assert self.reg("rip") == site + length
        assert self.reg("rsp") == STACK

    def stock_row(self, table, kind):
        return unpack("<Q", self.read(table + kind * 8, 8))[0]


def verify_models(case):
    uk = case.read(QUEUE_SITES[0][0], 1) == b"\xe9"
    patch_man_drag_model(case.pe, case.jump, case.stub, case.compare)
    # Check the real queue callers with its call deliberately reduced to ret.
    # The native tag and path selection sites execute independently below.
    case.map_page(ENQUEUE_MODEL)
    case.cpu.mem_write(ENQUEUE_MODEL, b"\xc3")
    tests = (
        (DRAWBAR_ID, 1, DRAG_MODEL_TAG, DRAG_MODEL_KEY),
        (b"man-hooklift-drag-1", 1, 1, STOCK_PLATFORM),
        (b"runtime-platform-trailer-2", 1, 1, STOCK_PLATFORM),
        (b"runtime-aggregate-tipper-2", 1, 0x81 if uk else 1, UK_PLATFORM if uk else STOCK_PLATFORM),
        (None, 1, 1, STOCK_PLATFORM),
        (DRAWBAR_ID, 0, 0, b"models/low-loader.glb"),
    )
    for site, _, offset, *_ in QUEUE_SITES:
        for identity, kind, tag, model in tests:
            case.trailer(identity, kind)
            case.registers(rbp=FRAME, rsi=RECORD, rdi=RECORD-offset, r9=kind)
            case.run(site, 5)
            assert case.reg("r9") == tag
            case.run(TAG_SITE, len(TAG_NATIVE))
            assert case.reg("rbx") == kind
            assert case.cpu.mem_read(FRAME + 0x16D, 1) == bytes((tag,))
            case.registers(r12=kind * 8, r9=len(model))
            case.run(MODEL_SITE, len(MODEL_NATIVE))
            path = case.reg("r8")
            if path < CODE:
                case.map_page(path)
            assert case.cpu.mem_read(path, len(model)) == model
            assert case.reg("r9") == len(model)
            assert case.cpu.mem_read(FRAME + 0x16D, 1) == bytes((kind,))
    return len(QUEUE_SITES) * len(tests)


def load_record_registers(case, record):
    if isinstance(record, tuple):
        case.cpu.mem_write(STACK + 0x30, pack("<Q", RECORD + 0x1A0))
    elif record.startswith("qword ptr"):
        case.registers(**{record[11:14]: FRAME})
        case.cpu.mem_write(FRAME + (0x6BE0 if "+" in record else 0), pack("<Q", RECORD))
    elif "+" in record:
        left, right = record.split("+")
        case.registers(**{left: RECORD - 0x100, right: 0x100})
    elif "-" in record:
        register, delta = record.split("-")
        case.registers(**{register: RECORD + int(delta, 16)})
    else:
        case.registers(**{record: RECORD})


def verify_calibration(case):
    patched = patch_man_drag_calibration(case.pe, case.jump, case.stub, case.compare, case.embed,
                                         values={0x24: 3600.0, 0x38: 5.278, 0x74: .485})
    original = case.read(STOCK_ROW, STOCK_ROW_SIZE)
    assert bytes(case.cpu.mem_read(patched, STOCK_ROW_SIZE)) != original
    cases = ((DRAWBAR_ID, 1, True), (b"runtime-platform-trailer-2", 1, False),
             (b"man-hooklift-drag-1", 1, False), (None, 1, False), (DRAWBAR_ID, 0, False))
    sites = [(site, result, record, None, b"") for site, _, result, record in DIRECT_ROWS]
    sites += [(site, result, record, table, bytes.fromhex(load))
              for site, _, table, load, result, record in INDEXED_ROWS]
    deferred_indexes = {
        0x144B47358: ("r15", "rax"), 0x147308AA3: ("r8", "r9"),
        0x1473296B6: ("r11", "r10"), 0x1473F9956: ("rcx", "rax"),
        0x1474F0784: ("rcx", "rax"), 0x14789FD15: ("rdx", "rax"),
    }
    deferred_lengths = {site: len(bytes.fromhex(load + after))
                        for site, load, after, _, _, _ in DEFERRED_ROWS}
    sites += [(site, result, record, None, b"")
              for site, _, _, result, record, _ in DEFERRED_ROWS]
    disasm = Cs(CS_ARCH_X86, CS_MODE_64)
    disasm.detail = True

    for site, result, record, table, load in sites:
        for identity, kind, matches in cases:
            case.trailer(identity, kind)
            load_record_registers(case, record)
            expected = STOCK_ROW
            length = 7 + len(load)
            if site in deferred_indexes:
                table_register, index_register = deferred_indexes[site]
                case.registers(**{table_register: PHYSICS_ROWS, index_register: kind})
                expected = case.stock_row(PHYSICS_ROWS, kind)
                length = deferred_lengths[site]
            elif load:
                instruction = next(disasm.disasm(load, site + 7))
                memory = next(operand.mem for operand in instruction.operands
                              if operand.type == X86_OP_MEM)
                base = instruction.reg_name(memory.base)
                index = instruction.reg_name(memory.index) if base == table else base
                scale = memory.scale if base == table else 1
                case.registers(**{index: kind * 8 // scale})
                expected = case.stock_row(VISUAL_ROWS if site < 0x147000000 else PHYSICS_ROWS, kind)
            r11 = case.reg("r11")
            case.run(site, length)
            assert case.reg("r11") == r11
            assert case.reg("rflags") == 0x246
            assert case.reg(result) == (patched if matches else expected), (hex(site), identity, kind)

    for identity, kind, matches in cases:
        case.trailer(identity, kind)
        case.registers(rcx=RECORD, r15=kind, r10=0x4266)
        case.run(TOW_RANGE_CAPTURE[0], len(TOW_RANGE_CAPTURE[1]))
        assert case.reg("r12") == RECORD
        case.run(TOW_RANGE_SELECT[0], len(TOW_RANGE_SELECT[1]))
        case.run(TOW_RANGE_USE[0], len(TOW_RANGE_USE[1]))
        assert case.reg("r12") == case.reg("rax") == (patched if matches else
                                                     case.stock_row(PHYSICS_ROWS, kind))
        assert (case.reg("rflags"), case.reg("r10"), case.reg("r11")) == (0x246, 0x4266, 0x76FEEE)
    return (len(sites) + 1) * len(cases)


def verify_lamps(case):
    patch_drag_lamps(case.pe, case.jump, case.stub, case.compare, case.embed)
    case.registers(rsp=STACK, rbp=FRAME)
    case.run(LAMP_TABLE_SITE, len(LAMP_TABLE_ORIGINAL))
    table, size = unpack("<QQ", case.cpu.mem_read(FRAME + 0x18, 16))
    assert unpack("<QQQ", case.cpu.mem_read(FRAME + 0x30, 24)) == (0, table, size)
    data = bytes(case.cpu.mem_read(table, size))
    stock = case.read(STOCK_LAMP_TABLE, STOCK_LAMP_SIZE)
    assert data.startswith(stock[:-2].rstrip(b"\n"))
    layouts = json.loads(data)
    assert layouts.pop(DRAG_LAMP_KEY.decode("ascii")) == default_drag_lamp_layout()
    assert layouts == json.loads(stock)

    # Both objects are in the same native array. The selected item sits at
    # index 1 so a world lookup that ignores the descriptor's index fails.
    tests = (
        (DRAWBAR_ID, 1, 1, 1, WORLD, RECORD - 0x238, DRAG_LAMP_KEY),
        (b"runtime-platform-trailer-2", 1, 1, 1, WORLD, RECORD - 0x238, b"platform-trailer.glb"),
        (b"runtime-aggregate-tipper-2", 1, 1, 1, WORLD, RECORD - 0x238, b"platform-trailer.glb"),
        (b"man-hooklift-drag-1", 1, 1, 1, WORLD, RECORD - 0x238, b"platform-trailer.glb"),
        (DRAWBAR_ID, 0, 0, 1, WORLD, RECORD - 0x238, b"low-loader.glb"),
        (DRAWBAR_ID, 1, 0, 1, WORLD, RECORD - 0x238, b"platform-trailer.glb"),
        (DRAWBAR_ID, 1, 1, 2, WORLD, RECORD - 0x238, b"platform-trailer.glb"),
        (DRAWBAR_ID, 1, 1, 1, 0, RECORD - 0x238, b"platform-trailer.glb"),
        (DRAWBAR_ID, 1, 1, 1, WORLD, 0, b"platform-trailer.glb"),
        (None, 1, 1, 1, WORLD, RECORD - 0x238, b"platform-trailer.glb"),
    )
    for identity, descriptor_kind, record_kind, index, world, trailers, key in tests:
        case.trailer(identity, record_kind)
        case.cpu.mem_write(DESCRIPTOR + 8, pack("<QB", index, descriptor_kind))
        case.cpu.mem_write(FRAME + 0x300, pack("<Q", world))
        case.cpu.mem_write(WORLD + 0x29F0, pack("<QQ", trailers, 2))
        case.registers(rbp=FRAME, rdx=DESCRIPTOR)
        case.run(LAMP_KEY_SITE, LAMP_KEY_CONTINUATION - LAMP_KEY_SITE)
        name = case.reg("rax")
        if name < CODE:
            case.map_page(name)
        assert case.reg("rdx") == DESCRIPTOR
        assert bytes(case.cpu.mem_read(name, case.reg("r12"))) == key
    return len(tests)


if __name__ == "__main__":
    for path in sys.argv[1:]:
        fixture = Fixture(path)
        models = verify_models(fixture)
        calibrations = verify_calibration(fixture)
        lamps = verify_lamps(fixture)
        print(f"{Path(path).parent.name} passed {models} model, {calibrations} calibration "
              f"and {lamps} lamp cases")
