"""Replay the native bucket centre calculation in a built 0.1.4.10 runtime."""
from math import cos, dist, sin
from pathlib import Path
from struct import pack, unpack
import sys

import pefile
import unicorn as uc
from unicorn import x86_const as x


def emulator(pe):
    u = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_64)

    def map_page(cpu, access, addr, size, value, _):
        page = addr & ~4095
        if not (0x500000 <= page < pe.OPTIONAL_HEADER.SizeOfImage):
            return False
        cpu.mem_map(page, 4096)
        cpu.mem_write(page, pe.get_data(page, 4096))
        return True

    u.hook_add(uc.UC_HOOK_MEM_UNMAPPED, map_page)
    return u


def sample(pe, angles, mode, slug, caller=0):
    u = emulator(pe)
    def trig(cpu, addr, size, _):
        scalar = cpu.reg_read(x.UC_X86_REG_XMM0) & 0xffffffff
        angle, = unpack("<f", pack("<I", scalar))
        func = {0x94748B0: sin, 0x94748DA: cos}[addr]
        cpu.reg_write(x.UC_X86_REG_XMM0, int.from_bytes(pack("<f", func(angle)), "little"))

    u.mem_map(0x10000, 0x30000)
    u.mem_map(0x9474000, 4096)
    u.mem_write(0x9474000, b"\xc3"*4096)
    u.hook_add(uc.UC_HOOK_CODE, trig, begin=0x9474000, end=0x9474fff)
    for reg, value in (("RSP", 0x30008), ("RCX", 0x10000), ("RDX", 0x11000),
                       ("R8", 0x12000), ("R9", mode)):
        u.reg_write(getattr(x, "UC_X86_REG_" + reg), value)
    u.mem_write(0x30008, pack("<Q", caller + 5))
    u.mem_write(0x11616, b"\x19")
    u.mem_write(0x115c8, pack("<5f", angles[0], 0., 0., *angles[1:]))
    u.mem_write(0x15000, slug)
    u.mem_write(0x11008, pack("<QQ", 0x15000, len(slug)))
    u.emu_start(0x78502A0, 0x7851FE4, count=20000)
    assert u.reg_read(x.UC_X86_REG_RIP) == 0x7851FE4
    valid, *frame = unpack("<I7f", u.mem_read(0x10000, 32))
    assert valid == 1
    return frame


def payload_width(pe, slug):
    u = emulator(pe)
    u.mem_map(0x10000, 0x10000)
    u.reg_write(x.UC_X86_REG_RSI, 0x11000)
    u.mem_write(0x15000, slug)
    u.mem_write(0x11008, pack("<QQ", 0x15000, len(slug)))
    u.emu_start(0x75DEBF6, 0x75DEBFE, count=500)
    assert u.reg_read(x.UC_X86_REG_RIP) == 0x75DEBFE
    return unpack("<f", pack("<I", u.reg_read(x.UC_X86_REG_XMM0) & 0xffffffff))[0]


def check_contents(pe, slug, selected):
    for site, length, register, offset, output in (
        (0x3fdc95a, 7, "R14", 0x170, "R12"),
        (0x3fdd9f4, 6, "R14", -0x40, "RAX"),
        (0x434146a, 7, "RDI", 0x970, "R12"),
        (0x4341c9d, 7, "RDI", 0x970, "RSI"),
    ):
        u = emulator(pe)
        u.mem_map(0x10000, 0x30000)
        u.reg_write(x.UC_X86_REG_RSP, 0x30000)
        u.reg_write(x.UC_X86_REG_RBP, 0x20000)
        u.reg_write(getattr(x, "UC_X86_REG_"+register), 0x11000)
        u.mem_write(0x11008, pack("<QQ", 0x15000, len(slug)))
        u.mem_write(0x15000, slug)
        u.mem_write(0x11616, b"\x19")
        for displacement in (0x554, 0x25b0, 0x978):
            u.mem_write(0x20000+displacement, pack("<Q", 0x1234))
        geo = 0x20000+offset
        u.mem_write(geo+0x48, pack("<QQf", 0x18000, 19, .8033))
        u.mem_write(0x18000, b"Z"*160)
        u.emu_start(site, site+length, count=500)
        assert u.reg_read(x.UC_X86_REG_RIP) == site+length
        assert u.reg_read(x.UC_X86_REG_RSP) == 0x30000
        assert u.reg_read(getattr(x, "UC_X86_REG_"+output)) == 0x1234
        pointer, count, width = unpack("<QQf", u.mem_read(geo+0x48, 20))
        assert (pointer, count) == (0x18000, 19)
        assert abs(width - (1.113 if selected else .8033)) < 1.e-6
        assert u.mem_read(0x18098, 8) == b"Z"*8
        if selected:
            contour = unpack("<38f", u.mem_read(pointer, 152))
            assert dist(contour[:2], (2.022885, -.411921)) < 1.e-5
            assert dist(contour[-2:], (-.077115, -.061921)) < 1.e-5
        else:
            assert u.mem_read(pointer, 152) == b"Z"*152


def run(exe):
    pe = pefile.PE(str(exe), fast_load=True)
    name = b"runtime-spawn-18-volvo-ec950el"
    other = name.replace(b"950", b"530")
    # XYZ targets are in the neutral upper frame after the coupler
    # correction baked into a3. Last two are measured curled poses.
    for pose, target in (
        ((-.091153845, -.080408163, -.065488225), (0., 2.492660, 5.208533)),
        ((-.09212, -1.9817625, -1.9439911), (0., 2.278272, 13.878863)),
        ((-.0921202, -2.08, -.1056443), (0., 1.128112, 12.439269)),
    ):
        frame = sample(pe, pose, 0, name)
        assert dist(frame[4:], target) < .00001, frame
        stock = sample(pe, pose, 0, other)
        assert frame[:4] == stock[:4] and dist(frame[4:], stock[4:]) > .2
        assert sample(pe, pose, 1, name) == sample(pe, pose, 1, other)
    # Bare attachment is a different frame in the renderer. The carrier
    # offset is baked into A3, so this must agree with its mesh pivot.
    rest = (-.091153845, -.080408163, -.065488225)
    for call in (0x434133d, 0x43414d9, 0x4341d42, 0x43888a9, 0x449d090, 0x4548d43):
        assert dist(sample(pe, rest, 1, name, call)[4:], (0., 1.789775, 6.170454)) < .00001
        assert sample(pe, rest, 1, other, call) == sample(pe, rest, 1, other)
    assert sample(pe, rest, 1, name, 0x75de0da) == sample(pe, rest, 1, other)
    # Differences between GPU instance origins and the rendered clods,
    # expressed in bucket coordinates in three full-bucket captures.
    for pose, observed in (
        ((-.1192777, -1.9068694, -.5929546), (-1.366536, -.626811)),
        ((-.3694679, -2.0495200, -.0715584), (-1.564556, -.399934)),
        ((-.3694679, -.9531624, -.0715584), (-.896499, 1.490400)),
    ):
        render = sample(pe, pose, 1, name, 0x4341d42)
        donor = sample(pe, pose, 1, other, 0x4341d42)
        dy, dz = render[5] - donor[5], render[6] - donor[6]
        c, s = 1 - 2*render[0]**2, 2*render[0]*render[3]
        assert dist((c*dy+s*dz, c*dz-s*dy), observed) < .007
    check_contents(pe, name, True)
    assert abs(payload_width(pe, name) - 1.1032175) < 1e-6
    for slug in (other, b"ex-76", b"runtime-spawn-x-volvo-ec950el"):
        check_contents(pe, slug, False)
        assert payload_width(pe, slug) == .775329053401947
    print("EC950 filled bucket attachment verified at 3 poses. Renderer pinned. Simulation mode 1 and EC530 preserved.")


if __name__ == "__main__":
    run(Path(sys.argv[1]))
