"""Check both native tick branches and the panel's first/cached/failed load paths."""
from struct import pack
import sys

from unicorn.x86_const import (
    UC_X86_REG_EFLAGS as FLAGS, UC_X86_REG_R11 as R11,
    UC_X86_REG_XMM0 as XMM0, UC_X86_REG_XMM3 as XMM3,
)

from crane_panel_runtime_01410 import (
    BIND_VISUALS_EXPORT, DLL, ELAPSED_SECONDS, EXPORT, FALLTHROUGH, LUFF_EXPORT,
    OPTIONAL_EXPORTS, OPERATOR_CYCLE_EXPORT, OPERATOR_VIEW_EXPORT, ORBIT_EXPORT, READINGS_OFFSET,
    RENDER_VISUALS_EXPORT, ROUTE_INPUT_EXPORT,
    SITE, STATE_SIZE, TAKEN,
)
from man_drag_equipment_01410 import STATE_SIZE as EQUIPMENT_SIZE
from pto_equipment_runtime_01410 import WORLDFRAME
from verify_dealer_01410 import BASE, RAX, RBP, RCX, RDX, R8, RSP, frame, image, run, stack, world

image.parse_data_directories(directories=[1])
imports = {item.name: item.address for entry in image.DIRECTORY_ENTRY_IMPORT for item in entry.imports}
state_section = next(section for section in image.sections if section.Name.rstrip(b"\0") == b".gdstate")
has_controls = "--equipment" in sys.argv[2:]
resolver = BASE + state_section.VirtualAddress + state_section.Misc_VirtualSize - STATE_SIZE
if has_controls:
    resolver -= EQUIPMENT_SIZE
sample = resolver + READINGS_OFFSET
controls = resolver + STATE_SIZE if has_controls else 0
load_fn, lookup_fn, panel_fn = frame + 0x1000, frame + 0x1010, frame + 0x1020
fake_library = frame + 0x1080
exports = {
    EXPORT: ("lookup", panel_fn),
    ROUTE_INPUT_EXPORT: ("route", frame + 0x1040),
    LUFF_EXPORT: ("luff", frame + 0x1050),
    BIND_VISUALS_EXPORT: ("bind", frame + 0x1060),
    RENDER_VISUALS_EXPORT: ("render", frame + 0x1070),
    OPERATOR_CYCLE_EXPORT: ("operator cycle", frame + 0x1090),
    OPERATOR_VIEW_EXPORT: ("operator view", frame + 0x10a0),
    ORBIT_EXPORT: ("orbit", frame + 0x10b0),
}
for index, (label, export, _) in enumerate(OPTIONAL_EXPORTS):
    exports.setdefault(export, (label, frame + 0x1100 + index * 0x10))
elapsed = pack("<f", 0.02)


def examine(flags, expected_next, seed=0, failure=None):
    calls = []

    def load(cpu):
        name = bytes(cpu.mem_read(cpu.reg_read(RCX), 2 * (len(DLL) + 1)))
        assert name.decode("utf-16le") == DLL + "\0"
        assert cpu.reg_read(RDX) == 0 and cpu.reg_read(R8) == 0xA00
        calls.append("load")
        cpu.reg_write(RAX, 0 if failure == "load" else fake_library)

    def lookup(cpu):
        assert cpu.reg_read(RCX) == fake_library
        data = bytes(cpu.mem_read(cpu.reg_read(RDX), max(map(len, exports)) + 1))
        label, address = exports[data.split(b"\0", 1)[0]]
        calls.append(label)
        cpu.reg_write(RAX, 0 if failure == label else address)

    def panel(cpu):
        assert cpu.reg_read(RCX) == world and cpu.reg_read(RDX) == sample
        assert cpu.reg_read(R8) == controls
        assert cpu.reg_read(XMM3) & 0xffffffff == int.from_bytes(elapsed, "little")
        calls.append("draw")
        cpu.reg_write(RAX, 0x19)
        cpu.reg_write(R11, 0x54)
        cpu.reg_write(XMM0, 0x69)

    writes = [
        (imports[b"LoadLibraryExW"], pack("<Q", load_fn)),
        (imports[b"GetProcAddress"], pack("<Q", lookup_fn)),
        (frame + WORLDFRAME, pack("<Q", world)),
        (frame + ELAPSED_SECONDS, elapsed),
        (resolver, pack("<Q", seed)),
    ]
    registers = {RBP: frame, RAX: 0x182, R11: 0x371, XMM0: 0x809, FLAGS: flags}
    cpu, following = run(SITE, [BASE + expected_next], registers, writes,
                         {load_fn: load, lookup_fn: lookup, panel_fn: panel})
    assert following == BASE + expected_next and cpu.reg_read(RSP) == stack
    assert all(cpu.reg_read(reg) == value for reg, value in registers.items())
    if has_controls and not seed and failure not in ("load", "lookup"):
        for _, export, offset in OPTIONAL_EXPORTS:
            label, address = exports[export]
            expected = 0 if failure == label else address
            assert int.from_bytes(cpu.mem_read(resolver + offset, 8), "little") == expected
    return calls, int.from_bytes(cpu.mem_read(resolver, 8), "little")


disabled = (1 << 64) - 1
optional_calls = [exports[export][0] for _, export, _ in OPTIONAL_EXPORTS] if has_controls else []
successful_calls = ["load", "lookup", *optional_calls, "draw"]
assert examine(0x246, TAKEN) == (successful_calls, panel_fn)
assert examine(0x202, FALLTHROUGH, seed=panel_fn) == (["draw"], panel_fn)
assert examine(0x202, FALLTHROUGH, failure="load") == (["load"], disabled)
assert examine(0x246, TAKEN, failure="lookup") == (["load", "lookup"], disabled)
assert examine(0x202, FALLTHROUGH, seed=disabled) == ([], disabled)
if has_controls:
    assert examine(0x202, FALLTHROUGH, failure="route") == (successful_calls, panel_fn)
    assert examine(0x202, FALLTHROUGH, failure="bind") == (successful_calls, panel_fn)
    assert examine(0x202, FALLTHROUGH, failure="render") == (successful_calls, panel_fn)
    assert examine(0x202, FALLTHROUGH, failure="operator cycle") == (successful_calls, panel_fn)
    assert examine(0x202, FALLTHROUGH, failure="operator view") == (successful_calls, panel_fn)
    assert examine(0x202, FALLTHROUGH, failure="orbit") == (successful_calls, panel_fn)
print("Crane panel native branch, register/flags preservation, ABI and DLL fallbacks passed.")
