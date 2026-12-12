"""Exercise the EC950EL contents surface in a built Steam 0.1.4.10 runtime."""
from math import cos, dist, sin
from pathlib import Path
from struct import pack, unpack
import sys

import pefile
import unicorn as uc
from unicorn import x86_const as x

from verify_ec950_bucket_frame import emulator


def scalar(value):
    return int.from_bytes(pack("<f", value), "little")


def run(exe):
    pe = pefile.PE(str(exe), fast_load=True)
    cpu = emulator(pe)
    cpu.mem_map(0x10000, 0x30000)
    cpu.mem_map(0x9474000, 4096)
    cpu.mem_write(0x9474000, b"\xc3" * 4096)

    def maths(u, address, size, _):
        def read(reg):
            return unpack("<f", pack("<I", u.reg_read(reg) & 0xffffffff))[0]
        a = read(x.UC_X86_REG_XMM0)
        if address == 0x94748AA:
            value = a ** read(x.UC_X86_REG_XMM1)
        else:
            value = {0x94748B0: sin, 0x94748DA: cos}[address](a)
        u.reg_write(x.UC_X86_REG_XMM0, scalar(value))

    cpu.hook_add(uc.UC_HOOK_CODE, maths, begin=0x9474000, end=0x9474fff)
    # The native fill clipper's full-load section for the measured inner
    # contour, with its lip reference curve. Only the surface is replayed.
    geometry, surface, output, curve = 0x10000, 0x11000, 0x12000, 0x13000
    stack, stop = 0x30008, 0x15000
    cpu.mem_write(geometry, pack("<QQ", curve, 2))
    cpu.mem_write(curve, pack("<4f", 0., -.233, .88, -.299))
    cpu.mem_write(surface, pack("<14f", -.1838, -.1259, 1.9712, -.4851,
                                .1644, .9864, -.0771, -.0619, .9864, -.1644,
                                -.1544, .4207, 2.129, 1.))
    cpu.mem_write(stack, pack("<Q", stop))

    def point(row, col, width, count):
        cpu.mem_write(geometry+0x50, pack("<Qff", count, width, 1.))
        cpu.mem_write(stack+0x28, pack("<f", row/20))
        for reg, value in ((x.UC_X86_REG_RSP, stack), (x.UC_X86_REG_RCX, output),
                           (x.UC_X86_REG_RDX, surface), (x.UC_X86_REG_R8, geometry),
                           (x.UC_X86_REG_XMM3, scalar(col/20))):
            cpu.reg_write(reg, value)
        cpu.emu_start(0x47F1610, stop, count=1500)
        assert cpu.reg_read(x.UC_X86_REG_RIP) == stop
        assert cpu.reg_read(x.UC_X86_REG_RSP) == stack+8
        return unpack("<3f", cpu.mem_read(output, 12))

    changes = []
    for row in range(21):
        for col in range(21):
            native = point(row, col, 1.113, 18)
            other = point(row, col, 1.112, 19)
            fitted = point(row, col, 1.113, 19)
            assert native[1:] == other[1:]
            assert fitted[0] == native[0]
            assert point(row, col, 1.113, 19) == fitted
            if row in (0, 20) or col in (0, 20):
                assert fitted == native
            else:
                assert dist(fitted, native) < .24
                changes.append(fitted[2] - native[2])
    assert min(changes) < -.08 and max(changes) > .12
    print("EC950 relief verified at 441 vertices, including 80 unchanged rim vertices.")


if __name__ == "__main__":
    run(Path(sys.argv[1]))
