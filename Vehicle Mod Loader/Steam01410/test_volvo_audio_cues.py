"""Native cue override route checks against the Steam 0.1.4.10 hook."""

import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from keystone import Ks, KS_ARCH_X86, KS_MODE_64
from unicorn import Uc, UC_ARCH_X86, UC_MODE_64
from unicorn.x86_const import UC_X86_REG_R13, UC_X86_REG_R14, UC_X86_REG_RAX
from unicorn.x86_const import UC_X86_REG_RBP, UC_X86_REG_RCX, UC_X86_REG_RSP

from unicorn.x86_const import UC_X86_REG_R15, UC_X86_REG_XMM0, UC_X86_REG_XMM3

from volvo_audio_cues_01410 import GAIN_ORIGINAL, GAIN_RESUME, GAIN_SITE
from volvo_audio_cues_01410 import ORIGINAL, RESUME, SITE, install


BASE = 0x140000000
BRANCH = 0x149000000
ks = Ks(KS_ARCH_X86, KS_MODE_64)


def make_branch(target, truck=False):
    from build_playthrough_models import match_numbered
    captured = {}

    def thunk(code, **kwargs):
        site = kwargs["hook_inside"]
        for name in kwargs["refs"]:
            code = code.replace(f'lea r11,[rip+{name}]', 'mov r11,0x800100')
        encoded, _ = ks.asm(code, BRANCH)
        captured[site] = bytes(encoded)
        return BRANCH - BASE

    def patch(site, original, replacement):
        assert original == {SITE: ORIGINAL, GAIN_SITE: GAIN_ORIGINAL}[site]
        assert len(replacement) == len(original)

    def rel(op, source, target):
        return op + struct.pack("<i", target - source - 5)

    install(BASE, thunk, patch, rel, 0x1234, truck_mixer=truck, match_numbered=match_numbered)
    return captured[target]


def route(machine_id, kind=25, *, output_ready=True, export_loaded=True, gain=False, cue_kind=25, truck=False, slot=7, selected=0):
    resume = GAIN_RESUME if gain else RESUME
    uc = Uc(UC_ARCH_X86, UC_MODE_64)
    for address in (BRANCH, BASE + resume, 0x300000, 0x500000, 0x600000, 0x700000, 0x800000, 0x900000):
        uc.mem_map(address & ~0xfff, 0x2000)
    uc.mem_map(0x400000, 0x4000)
    uc.mem_write(BRANCH, make_branch(GAIN_SITE if gain else SITE, truck))
    uc.mem_write(0x800100, struct.pack('<Q', 0x900100 if export_loaded else 0))
    # Clobber every volatile SIMD register as allowed by the Windows ABI.
    probe = ";".join(f"xorps xmm{i},xmm{i}" for i in range(6))
    uc.mem_write(0x900100, bytes(ks.asm(f"{probe};mov eax,{int(output_ready)};ret")[0]))
    uc.mem_write(0x300100 + 0x8d0, bytes([kind]))
    uc.mem_write(0x300100 + 0x8e0, struct.pack("<Q", 0x500100))
    uc.mem_write(0x300100 + 0x7a0, struct.pack("<Q", 0x600800))
    uc.mem_write(0x600800 + 8 * 3 + 4, bytes([cue_kind, slot]))
    uc.reg_write(UC_X86_REG_R15, 3)
    for i in range(6):
        uc.reg_write(UC_X86_REG_XMM0 + i, 0x3f000000 + i)
    uc.mem_write(0x300100 + 0x5f8, struct.pack("<Q", 0x400100))
    uc.mem_write(0x400100 + 0x2e50, struct.pack("<QQ", 0x500100, 1))
    uc.mem_write(0x400100 + 0x3178, struct.pack("<Q", selected))
    uc.mem_write(0x500100 + 0x616, bytes([kind]))
    uc.mem_write(0x500100 + 8, struct.pack("<Q", 0x600100))
    uc.mem_write(0x500100 + 0x10, struct.pack("<Q", len(machine_id)))
    uc.mem_write(0x600100, machine_id.encode())
    for register, value in ((UC_X86_REG_R13, 0), (UC_X86_REG_R14, kind),
                            (UC_X86_REG_RAX, 0x800100), (UC_X86_REG_RCX, 6),
                            (UC_X86_REG_RBP, 0x300100), (UC_X86_REG_RSP, 0x700800)):
        uc.reg_write(register, value)
    uc.emu_start(BRANCH, BASE + resume, count=600)
    assert uc.reg_read(UC_X86_REG_RSP) == 0x700800
    for i in (1, 2, 4, 5):
        assert uc.reg_read(UC_X86_REG_XMM0 + i) == 0x3f000000 + i
    if gain:
        assert uc.reg_read(UC_X86_REG_XMM0) == 0
        return uc.reg_read(UC_X86_REG_XMM3)
    start, end = uc.reg_read(UC_X86_REG_RAX), uc.reg_read(UC_X86_REG_RCX)
    if start != 0x800100:
        assert end == start + 2
        return bytes(uc.mem_read(start, 2))
    return end


def test_only_spawned_volvos_lose_stock_cues():
    for machine_id in ("runtime-spawn-0-volvo-ec530el", "runtime-spawn-123-volvo-ec950el",
                       "runtime-spawn-5-fellward-f30x", "runtime-spawn-17-fellward-f46x"):
        assert route(machine_id) == 0x800100
        assert route(machine_id, gain=True) == 0
        for case in (dict(kind=24), dict(cue_kind=24), dict(output_ready=False), dict(export_loaded=False)):
            assert route(machine_id, gain=True, **case) == 0x3f000003
    for machine_id in ("stock-ex-76", "runtime-spawn-x-volvo-ec530el",
                       "runtime-spawn-1-volvo-ec530ex", "runtime-spawn-1-volvo-ec950el-extra",
                       "runtime-spawn-x-fellward-f30x", "runtime-spawn-1-fellward-f40x",
                       "runtime-spawn-1-other-machine"):
        assert route(machine_id) == 0x800106
        assert route(machine_id, gain=True) == 0x3f000003
    assert route("runtime-spawn-0-volvo-ec530el", kind=24) == 0x800106
    for machine_id in ("runtime-spawn-0-volvo-ec530el", "runtime-spawn-123-volvo-ec950el",
                       "runtime-spawn-5-fellward-f30x", "runtime-spawn-17-fellward-f46x"):
        assert route(machine_id, output_ready=False) == 0x800106
        assert route(machine_id, export_loaded=False) == 0x800106


def test_six_recordings_replace_only_the_active_scania_engine():
    def truck_route(name="runtime-spawn-12-scania-xt-6x4", **kwargs):
        return route(name, kind=18, cue_kind=18, truck=True, **kwargs)

    assert truck_route() == bytes([2, 10])
    assert truck_route(selected=1) == 0x800106
    for slot in (2, 7, 8, 9, 10):
        assert truck_route(gain=True, slot=slot) == (0 if 7 <= slot <= 9 else 0x3f000003)
    for case in (dict(name="runtime-spawn-x-scania-xt-6x4"), dict(name="stock"),
                 dict(name="runtime-spawn-5-scania-xt-6x4-alt"),
                 dict(export_loaded=False), dict(output_ready=False)):
        assert truck_route(**case) == 0x800106
        assert truck_route(gain=True, **case) == 0x3f000003
    assert route("runtime-spawn-0-volvo-ec950el", truck=True) == 0x800100


def test_loader_yields_only_to_its_own_active_player():
    def loader_route(name="runtime-spawn-4-volvo-l120h", ready=2, **kwargs):
        return route(name, kind=15, cue_kind=15, truck=True, output_ready=ready, **kwargs)

    assert loader_route() == 0x800100
    assert loader_route(selected=1) == 0x800106
    for slot in range(11):
        expected = 0 if slot in (2, 3, 5, 7) else 0x3f000003
        assert loader_route(gain=True, slot=slot) == expected
    for case in (dict(ready=0), dict(ready=1), dict(export_loaded=False),
                 dict(name="runtime-spawn-4-wl-19"), dict(name="wl-19"),
                 dict(name="runtime-spawn-x-volvo-l120h")):
        assert loader_route(**case) == 0x800106
        assert loader_route(gain=True, **case) == 0x3f000003
    assert route("runtime-spawn-4-scania-xt-6x4", kind=18, cue_kind=18, truck=True,
                 gain=True, output_ready=2) == 0x3f000003


if __name__ == "__main__":
    test_loader_yields_only_to_its_own_active_player()
    test_six_recordings_replace_only_the_active_scania_engine()
    test_only_spawned_volvos_lose_stock_cues()
    print("Scania and Volvo active and shared cue guard and output fallback passed")
