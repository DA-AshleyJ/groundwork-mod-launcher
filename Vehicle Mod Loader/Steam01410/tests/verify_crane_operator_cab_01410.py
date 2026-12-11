"""Check the extra Cabin step against the complete checked native C cycle."""

from pathlib import Path
from struct import pack, unpack
import sys

from keystone import Ks, KS_ARCH_X86, KS_MODE_64
import pefile
from unicorn import Uc, UC_ARCH_X86, UC_HOOK_CODE, UC_MODE_64
from unicorn import x86_const as X86

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from crane_operator_cab_runtime_01410 import (BASE, CYCLE, VIEW, VIEW_COMPOSED,
                                             VIEW_NATIVE_NO_ROTATE, VIEW_NATIVE_ROTATE,
                                             install_operator_cab)
from scania_cab_binding_01410 import install_crane_camera_modes


CYCLE_START, CYCLE_END = 0x758012B, 0x7580211
DATA = BASE + 0xD900000
CACHE_CYCLE, CACHE_VIEW = DATA, DATA + 8
CYCLE_CALLBACK, VIEW_CALLBACK = DATA + 0x40, DATA + 0x50
RECORD, WORLD, STACK = 0x210000, 0x212000, 0x220000


def emulator(steam):
    cpu = Uc(UC_ARCH_X86, UC_MODE_64)
    cpu.mem_map(RECORD, 0x20000)
    cpu.mem_map(DATA, 0x1000)
    cpu.mem_write(CYCLE_CALLBACK, b"\xc3")
    cpu.mem_write(VIEW_CALLBACK, b"\xc3")
    patches = {}
    thunks = 0

    def machine(source, refs=None, **_):
        nonlocal thunks
        address = DATA + 0x1000 * (thunks + 1)
        thunks += 1
        for key, target in (refs or {}).items():
            source = source.replace(f"[rip+{key}]", f"[{BASE + target:#x}]")
        code, _ = Ks(KS_ARCH_X86, KS_MODE_64).asm(source, address)
        cpu.mem_map(address, 0x1000)
        cpu.mem_write(address, bytes(code))
        return address - BASE

    def patch(site, expected, data):
        assert steam.get_data(site, len(expected)) == expected
        patches[site] = data

    def rel(op, source, target):
        return op + pack("<i", target - source - 5)

    def jump(site, expected, target):
        original = bytes.fromhex(expected)
        patch(site, original, rel(b"\xe9", site, target).ljust(len(original), b"\x90"))

    def routed_machine(source, refs, frame, **unwind):
        assert frame in (CYCLE, VIEW) and unwind.get("extra_stack")
        return machine(source, refs)

    install_crane_camera_modes(BASE, machine, patch, rel)
    install_operator_cab(routed_machine, jump, cache_cycle=CACHE_CYCLE - BASE,
                         cache_view=CACHE_VIEW - BASE)
    for start, end in ((CYCLE_START, CYCLE_END), (VIEW, VIEW_COMPOSED + 1)):
        cpu.mem_map(BASE + (start & ~4095), 0x1000)
        cpu.mem_write(BASE + start, steam.get_data(start, end - start))
        for site, data in patches.items():
            if start <= site < end:
                cpu.mem_write(BASE + site, data)
    return cpu


def test_cycle(steam, identifier, loaded, expected):
    cpu = emulator(steam)
    cpu.mem_write(CACHE_CYCLE, pack("<Q", CYCLE_CALLBACK if loaded else 0))
    name = RECORD + 0x700
    cpu.mem_write(name, identifier)
    cpu.mem_write(RECORD + 8, pack("<QQ", name, len(identifier)))
    cpu.mem_write(RECORD + 0x616, b"\x14")
    active = False

    def answer(ctx, pc, size, arg):
        nonlocal active
        if pc == CYCLE_CALLBACK:
            assert ctx.reg_read(X86.UC_X86_REG_RSP) % 16 == 8
            assert ctx.reg_read(X86.UC_X86_REG_RCX) == WORLD
            assert ctx.reg_read(X86.UC_X86_REG_RDX) == RECORD
            active = ctx.reg_read(X86.UC_X86_REG_R8) == 2 and not active and identifier.startswith(b"runtime-")
            ctx.reg_write(X86.UC_X86_REG_RAX, int(active))

    cpu.hook_add(UC_HOOK_CODE, answer)
    mode = 0
    for next_mode, upper in expected:
        cpu.mem_write(WORLD + 0x31B3, bytes([mode]))
        for register, value in ((X86.UC_X86_REG_RAX, RECORD), (X86.UC_X86_REG_RCX, mode),
                                (X86.UC_X86_REG_RDX, RECORD - 0x620), (X86.UC_X86_REG_R8, 0x620),
                                (X86.UC_X86_REG_R13, WORLD), (X86.UC_X86_REG_RSP, STACK)):
            cpu.reg_write(register, value)
        cpu.emu_start(BASE + CYCLE_START, BASE + CYCLE_END, count=400)
        assert cpu.reg_read(X86.UC_X86_REG_RIP) == BASE + CYCLE_END
        assert cpu.reg_read(X86.UC_X86_REG_RSP) == STACK
        for location in (RECORD + 0x615, WORLD + 0x31B3, WORLD + 0x6944):
            assert bytes(cpu.mem_read(location, 1)) == bytes([next_mode])
        assert active == upper
        mode = next_mode


def test_view(steam, *, loaded, kind, upper, dil, target, record=RECORD):
    cpu = emulator(steam)
    cpu.mem_write(CACHE_VIEW, pack("<Q", VIEW_CALLBACK if loaded else 0))
    cpu.mem_write(STACK + 0x58, pack("<I", kind))
    cpu.mem_write(STACK + 0x88, pack("<Q", record))
    # The optional camera-context field must never be read as a fleet record.
    cpu.mem_write(STACK + 0x90, pack("<Q", 0x12340))
    cpu.mem_write(RECORD + 0x616, bytes([kind]))
    chassis = pack("<4f", 0, 0, 0, 1)
    for register, value in ((X86.UC_X86_REG_RBP, WORLD), (X86.UC_X86_REG_RSP, STACK),
                            (X86.UC_X86_REG_RDI, dil), (X86.UC_X86_REG_RAX, 0x55),
                            (X86.UC_X86_REG_XMM15, int.from_bytes(chassis, "little")),
                            (X86.UC_X86_REG_XMM0, 0x12345), (X86.UC_X86_REG_XMM6, 0xBA00)):
        cpu.reg_write(register, value)
    calls = []

    def answer(ctx, pc, size, arg):
        if pc == VIEW_CALLBACK:
            calls.append(pc)
            assert ctx.reg_read(X86.UC_X86_REG_RSP) % 16 == 8
            assert ctx.reg_read(X86.UC_X86_REG_RCX) == WORLD
            assert ctx.reg_read(X86.UC_X86_REG_RDX) == RECORD
            ptr = ctx.reg_read(X86.UC_X86_REG_R8)
            assert bytes(ctx.mem_read(ptr, 16)) == chassis
            ctx.mem_write(ptr + 16, pack("<7f", 1, 2, 3, 0, 0.6, 0, 0.8))
            ctx.reg_write(X86.UC_X86_REG_XMM0, 0x999)
            ctx.reg_write(X86.UC_X86_REG_RAX, int(upper))
        if pc == BASE + target:
            ctx.emu_stop()

    cpu.hook_add(UC_HOOK_CODE, answer)
    cpu.emu_start(BASE + VIEW, 0, count=160)
    assert cpu.reg_read(X86.UC_X86_REG_RIP) == BASE + target
    assert cpu.reg_read(X86.UC_X86_REG_RSP) == STACK
    assert cpu.reg_read(X86.UC_X86_REG_RAX) == 0x55
    assert cpu.reg_read(X86.UC_X86_REG_XMM0) == 0x12345
    assert len(calls) == int(loaded and kind == 20 and record != 0)
    if upper:
        assert unpack("<f", cpu.reg_read(X86.UC_X86_REG_XMM6).to_bytes(16, "little")[:4]) == (1,)
        assert unpack("<2f", cpu.reg_read(X86.UC_X86_REG_XMM13).to_bytes(16, "little")[:8]) == (2, 3)
        assert cpu.reg_read(X86.UC_X86_REG_XMM12) == int.from_bytes(pack("<4f", 0, .6, 0, .8), "little")
    else:
        assert cpu.reg_read(X86.UC_X86_REG_XMM6) == 0xBA00


if __name__ == "__main__":
    steam = pefile.PE(sys.argv[1], fast_load=True)
    crane = b"runtime-spawn-14-liebherr-ltm1050"
    test_cycle(steam, crane, True, ((1, False), (2, False), (2, True), (0, False)))
    test_cycle(steam, crane, False, ((1, False), (2, False), (0, False)))
    test_cycle(steam, b"stock-dr-64", True, ((1, False), (0, False)))
    test_view(steam, loaded=True, kind=20, upper=True, dil=0, target=VIEW_COMPOSED)
    test_view(steam, loaded=True, kind=20, upper=False, dil=0, target=VIEW_NATIVE_NO_ROTATE)
    test_view(steam, loaded=True, kind=25, upper=False, dil=1, target=VIEW_NATIVE_ROTATE)
    test_view(steam, loaded=False, kind=20, upper=False, dil=0, target=VIEW_NATIVE_NO_ROTATE)
    test_view(steam, loaded=True, kind=20, upper=False, dil=0, target=VIEW_NATIVE_NO_ROTATE, record=0)
    test_view(steam, loaded=True, kind=31, upper=False, dil=0, target=VIEW_NATIVE_NO_ROTATE, record=0x12340)
    print("Nine checked operator camera cycle, Win64 ABI and loading fallback checks passed.")
