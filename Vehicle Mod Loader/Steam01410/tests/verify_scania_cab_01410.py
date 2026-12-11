"""Check per-instance cabin placements and tail calls into the stock lookup."""
from pathlib import Path
from struct import pack
import sys
from types import SimpleNamespace

from keystone import Ks, KS_ARCH_X86, KS_MODE_64
import pefile
from unicorn import Uc, UC_ARCH_X86, UC_MODE_64, UC_HOOK_CODE
from unicorn.x86_const import (UC_X86_REG_RAX, UC_X86_REG_RBP, UC_X86_REG_RCX,
                               UC_X86_REG_RDX, UC_X86_REG_RIP, UC_X86_REG_RSI, UC_X86_REG_RSP)
from build_playthrough_models import literal, match_numbered
from scania_cab_binding_01410 import CAMERA, WORKER, EYE, SEAT_TRIM, EX76_CAMERA_PIVOT_Y, install

BASE = 0x140000000
chunks = {}
sites = {}


def thunk(source):
    address = BASE + 0xd001000 + len(chunks) * 4096
    chunks[address] = bytes(Ks(KS_ARCH_X86, KS_MODE_64).asm(source, address)[0])
    return address - BASE


def run(site, original, patched, kind, identity, point):
    cpu = Uc(UC_ARCH_X86, UC_MODE_64)
    cpu.mem_map(0x210000, 0x20000)
    for address, data in chunks.items():
        cpu.mem_map(address, 4096)
        cpu.mem_write(address, data)
    address = BASE + site
    cpu.mem_map(address & ~4095, 4096)
    cpu.mem_write(address, patched)
    native = BASE + (CAMERA if site == 0x4484659 else WORKER)
    cpu.mem_map(native & ~4095, 4096)
    cpu.mem_write(native, b"\xc3")
    output, world, fleet = 0x216000, 0x220000, 0x225000
    record, sp = fleet + 0x620, 0x21d000
    embedded_pointer = len(original) > 5
    bp = output - 0x250 if embedded_pointer else 0x218000
    for location, value in ((sp+0x88,record),(bp+0xba0,world),(bp+0x710,1),
                            (world+0x3178,1),(world+0x2e58,2),(world+0x2e50,fleet),
                            (record+8,0x228000),(record+16,len(identity))):
        cpu.mem_write(location, pack("<Q", value))
    cpu.mem_write(0x228000, identity)
    cpu.mem_write(record+0x616, bytes([kind]))
    for reg,value in ((UC_X86_REG_RSP,sp),(UC_X86_REG_RBP,bp),(UC_X86_REG_RSI,world),
                      (UC_X86_REG_RDX,kind),(UC_X86_REG_RCX,0x620 if embedded_pointer else output),
                      (UC_X86_REG_RAX,fleet)):
        cpu.reg_write(reg,value)
    calls = []
    def observe(context, pc, size, _):
        if pc == native:
            calls.append((context.reg_read(UC_X86_REG_RCX), context.reg_read(UC_X86_REG_RDX)))
    cpu.hook_add(UC_HOOK_CODE, observe)
    cpu.emu_start(address, address + len(original), count=300)
    assert cpu.reg_read(UC_X86_REG_RIP) == address + len(original), (hex(site), kind, identity, point)
    assert cpu.reg_read(UC_X86_REG_RSP) == sp
    camera = native == BASE + CAMERA
    result_size = 16 if camera else 12
    expected = (pack("<I3f", 1, *point) if camera else pack("<3f", *point)) if point else bytes(result_size)
    assert bytes(cpu.mem_read(output, result_size)) == expected, (hex(site), kind, identity, point)
    assert calls == ([] if point else [(output, kind)])


if __name__ == "__main__":
    steam = pefile.PE(str(Path(sys.argv[1])), fast_load=True)
    ec950_eye = (1.45346, 3.6982, 1.30602)
    ec950_trim = (0.13846, 0.9982, 0.44802)
    ec950_camera = (ec950_eye[0], ec950_eye[1] - EX76_CAMERA_PIVOT_Y, ec950_eye[2])
    ec530_eye = (1.116, 2.88875, 0.557)
    ec530_camera = (ec530_eye[0], ec530_eye[1] - EX76_CAMERA_PIVOT_Y, ec530_eye[2])
    ec950_rig = {"cameras": {"cabin": ec950_eye}, "driver_seat_trim": ec950_trim}
    install(BASE, thunk, lambda s,o,p: sites.update({s:(o,p)}),
            lambda op,a,b: op+pack("<i",b-a-5), literal, match_numbered,
            ec530_rig=SimpleNamespace(cabin_camera_m=ec530_eye), ec950_rig=ec950_rig)
    for site,(old,new) in sites.items():
        assert steam.get_data(site,len(old)) == old
        scania_point = EYE if site == 0x4484659 else SEAT_TRIM
        ec950_point = ec950_camera if site == 0x4484659 else ec950_trim
        for kind, identity, point in (
            (18, b"runtime-spawn-42-scania-xt-6x4", scania_point),
            (25, b"runtime-spawn-17-volvo-ec950el", ec950_point),
            (25, b"runtime-spawn-2-volvo-ec530el", ec530_camera if site == 0x4484659 else None),
            (25, b"runtime-spawn-x-volvo-ec530el", None),
            (18, b"tt-64", None),
            (18, b"runtime-spawn-x-scania-xt-6x4", None),
            (9, b"runtime-spawn-42-scania-xt-6x4", None),
            (25, b"ex-76", None),
            (25, b"runtime-spawn-x-volvo-ec950el", None),
            (18, b"runtime-spawn-17-volvo-ec950el", None),
        ):
            run(site, old, new, kind, identity, point)
    print("All 40 cab-coordinate and stock-fallback checks passed on the supplied Steam build.")
