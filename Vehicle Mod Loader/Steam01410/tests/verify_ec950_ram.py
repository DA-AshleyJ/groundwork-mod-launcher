"""Exercise the live bucket cylinder pin update on a prepared Steam 0.1.4.10 session."""
import json
from struct import pack, unpack
import sys
from zipfile import ZipFile

import pefile
import unicorn as uc
from unicorn import x86_const as x


def run(exe, archive, slug=b"volvo-ec950el"):
    with ZipFile(archive) as z:
        pins = json.loads(z.read("excavator.rig.json"))["bucket_linkage"]
    expected = sum([pins[k] for k in ("rocker_pivot", "dogbone_bucket_pivot", "rocker_rod_pivot")], [])
    # The native solver shares the rocker centreline across all three pins.
    expected[3] = expected[6] = expected[0]
    pe = pefile.PE(exe, fast_load=True)
    site, end = 0x47B5BBF, 0x47B5C01
    assert pe.get_data(site, 1) == b"\xe9"
    target = site + 5 + unpack("<i", pe.get_data(site + 1, 4))[0]
    machine, stack, name = 0x10000, 0x20000, 0x21000
    fallback = [2, 6, 5, 2, 4, 3, 2, 1, 0]
    for kind, name_bytes, want in (
        (25, b"runtime-spawn-8-"+slug, expected),
        (25, b"runtime-spawn-128-"+slug, expected),
        (25, b"runtime-spawn-8-volvo-ec530el", fallback),
        (25, b"runtime-spawn-x-"+slug, fallback),
        (24, b"runtime-spawn-8-"+slug, fallback),
    ):
        u = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_64)
        for addr in (target, site):
            u.mem_map(addr & ~4095, 8192)
            u.mem_write(addr, pe.get_data(addr, 1024))
        u.mem_map(machine, 0x12000)
        u.mem_write(machine + 0x616, bytes([kind]))
        u.mem_write(machine + 8, pack("<QQ", name, len(name_bytes)))
        u.mem_write(name, name_bytes)
        u.reg_write(x.UC_X86_REG_RSP, stack)
        u.reg_write(x.UC_X86_REG_RDI, machine)
        for i in range(7):
            u.reg_write(x.UC_X86_REG_XMM0 + i, unpack("<I", pack("<f", i))[0])
        u.emu_start(site, end, count=1000)
        assert u.reg_read(x.UC_X86_REG_RIP) == end
        assert u.reg_read(x.UC_X86_REG_RSP) == stack
        assert u.mem_read(stack + 0x6C, 36) == pack("<9f", *want)
    print(slug.decode(), "bucket ram pins verified, 2 selected and 3 fallback cases.")


if __name__ == "__main__":
    run(*sys.argv[1:])
