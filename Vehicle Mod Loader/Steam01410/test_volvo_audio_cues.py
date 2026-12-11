"""Native cue override route checks against the Steam 0.1.4.10 hook."""

import struct

from keystone import Ks, KS_ARCH_X86, KS_MODE_64
from unicorn import Uc, UC_ARCH_X86, UC_MODE_64
from unicorn.x86_const import UC_X86_REG_R13, UC_X86_REG_R14, UC_X86_REG_RAX
from unicorn.x86_const import UC_X86_REG_RBP, UC_X86_REG_RCX, UC_X86_REG_RSP

from volvo_audio_cues_01410 import ORIGINAL, RESUME, SITE, install


BASE = 0x140000000
BRANCH = 0x149000000
ks = Ks(KS_ARCH_X86, KS_MODE_64)


def make_branch():
    captured = {}

    def thunk(code, **kwargs):
        captured["code"] = code
        encoded, _ = ks.asm(code, BRANCH)
        captured["bytes"] = bytes(encoded)
        return BRANCH - BASE

    def patch(site, original, replacement):
        assert site == SITE and original == ORIGINAL and len(replacement) == len(ORIGINAL)

    def rel(op, source, target):
        return op + struct.pack("<i", target - source - 5)

    install(BASE, thunk, patch, rel)
    return captured["bytes"]


def route(machine_id, kind=25):
    uc = Uc(UC_ARCH_X86, UC_MODE_64)
    for address in (BRANCH, BASE + RESUME, 0x300000, 0x500000, 0x600000, 0x700000):
        uc.mem_map(address & ~0xfff, 0x2000)
    uc.mem_map(0x400000, 0x4000)
    uc.mem_write(BRANCH, make_branch())
    uc.mem_write(0x300100 + 0x5f8, struct.pack("<Q", 0x400100))
    uc.mem_write(0x400100 + 0x2e50, struct.pack("<Q", 0x500100))
    uc.mem_write(0x500100 + 8, struct.pack("<Q", 0x600100))
    uc.mem_write(0x500100 + 0x10, struct.pack("<Q", len(machine_id)))
    uc.mem_write(0x600100, machine_id.encode())
    for register, value in ((UC_X86_REG_R13, 0), (UC_X86_REG_R14, kind),
                            (UC_X86_REG_RAX, 0x800100), (UC_X86_REG_RCX, 6),
                            (UC_X86_REG_RBP, 0x300100), (UC_X86_REG_RSP, 0x700800)):
        uc.reg_write(register, value)
    uc.emu_start(BRANCH, BASE + RESUME, count=200)
    return uc.reg_read(UC_X86_REG_RCX)


def test_only_spawned_volvos_lose_stock_cues():
    for machine_id in ("runtime-spawn-0-volvo-ec530el", "runtime-spawn-123-volvo-ec950el"):
        assert route(machine_id) == 0x800100
    for machine_id in ("stock-ex-76", "runtime-spawn-x-volvo-ec530el",
                       "runtime-spawn-1-volvo-ec530ex", "runtime-spawn-1-volvo-ec950el-extra",
                       "runtime-spawn-1-other-machine"):
        assert route(machine_id) == 0x800106
    assert route("runtime-spawn-0-volvo-ec530el", kind=24) == 0x800106


if __name__ == "__main__":
    test_only_spawned_volvos_lose_stock_cues()
    print("Volvo cue override guard: 8 cases passed")
