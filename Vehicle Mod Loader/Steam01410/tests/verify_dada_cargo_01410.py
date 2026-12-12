"""Exercise the built game's native tyre sweeps and cargo eligibility queries."""
import sys
from struct import pack, unpack

import pefile
from unicorn import x86_const as x
from verify_uk_cargo_01410 import Bed


def run(path):
    bed = Bed(pefile.PE(path, fast_load=True), 1)
    u, t = bed.u, bed.trailer
    deck = bed.state + 4096
    tag = b"runtime-dada-low-loader-2"
    bed.place(t, tag, 0.)
    stack = 0x2f0008
    # Use the actual stock solver with a wheel axis along local X.
    def tyre(z, y, lateral=.994):
        for reg, val in ((x.UC_X86_REG_RSP, stack), (x.UC_X86_REG_RCX, 0x40000),
                         (x.UC_X86_REG_RDX, t), (x.UC_X86_REG_R8, 0x41000),
                         (x.UC_X86_REG_R9, 0x42000)):
            u.reg_write(reg, val)
        u.mem_write(0x41000, pack("<3f", lateral, y, 84+z))
        u.mem_write(0x42000, pack("<3f", 1., 0., 0.))
        u.mem_write(stack, pack("<Q", 0x101000))
        u.mem_write(stack+40, pack("<f4xf4xf", .25, .95, 1.4))
        u.emu_start(0x7910B30, 0x101000, count=50000)
        assert u.reg_read(x.UC_X86_REG_RIP) == 0x101000
        result = unpack("<I7f", u.mem_read(0x40000, 32))
        return result[2] if result[0] == 1 else None

    # Map the data page through the same PE as the native code.
    assert abs(tyre(-2, 1.88)-.93) < .001
    for stop in range(13):
        length = stop*.511
        u.mem_write(deck+16+20*2, pack("<ff", length, .7))
        u.mem_write(t+0x1e4, pack("<f", 1.))
        assert tyre(-8.5-length, 1.2) is not None
        ramp = tyre(-7-length, 1.45)
        assert ramp is not None and .48 < ramp < .58, (stop, ramp)
        assert tyre(-5.5-length, 1.8) > .85
        for axle in (1.348, -1.697, -3.356):
            for lateral in (.994, -.983):
                height = tyre(axle-1-length, 1.88, lateral)
                assert height is not None and abs(height-.93) < .001, (stop, axle, height)
        assert tyre(-2-length, 1.88, 1.8) is not None
        u.mem_write(t+0x1e4, pack("<f", 0.))
        # Outside the tyre radius of the hinge, only an open ramp supports it.
        assert tyre(-8.5-length, 1.2) is None
    for other in (b"runtime-dada-low-loader-1", b"runtime-dada-low-loader-02",
                  b"runtime-dada-low-loader-28", b"runtime-platform-trailer-2"):
        bed.place(t, other, 0.)
        assert tyre(-13, 1.45) is None
        assert tyre(-2, 1.88, 1.8) is None
    print("PASS native ramps, deck, width, six Liebherr tyres at 13 stops and isolated IDs")


def restraints(path):
    """Run the actual cargo writer, transport update and release in the built PE."""
    import math
    import unicorn as uc

    pe = pefile.PE(path, fast_load=True)
    bed = Bed(pe, 1)
    u, t, fleet = bed.u, bed.trailer, 0x20000
    m = fleet + 14*0x620
    deck = bed.state + 4096
    stack = 0x2f0008

    page = deck & ~4095
    u.mem_map(page, 4096)
    u.mem_write(page, pe.get_data(page, 4096))

    def trig(cpu, pc, size, fn):
        def arg(reg):
            return unpack("<f", pack("<I", cpu.reg_read(reg) & 0xffffffff))[0]
        args = [arg(x.UC_X86_REG_XMM0)]
        if fn in (math.atan2, math.hypot):
            args.append(arg(x.UC_X86_REG_XMM1))
        cpu.reg_write(x.UC_X86_REG_XMM0, int.from_bytes(pack("<f", fn(*args)), "little"))
        sp = cpu.reg_read(x.UC_X86_REG_RSP)
        cpu.reg_write(x.UC_X86_REG_RSP, sp+8)
        cpu.reg_write(x.UC_X86_REG_RIP, unpack("<Q", cpu.mem_read(sp, 8))[0])

    for pc, fn in ((0x9474946, math.asin), (0x94748b0, math.sin), (0x94748da, math.cos),
                   (0x94748ce, math.atan2), (0x94748c8, math.hypot)):
        u.hook_add(uc.UC_HOOK_CODE, trig, fn, begin=pc, end=pc)
    # Use fixed scratch buffers for the wheel vector and contact groups.
    for pc, code in ((0x8f5acc0, "b800001800c3"), (0x94bc560, "48c7011000000048c7410800001900c3")):
        u.mem_map(pc & ~4095, 4096)
        u.mem_write(pc, bytes.fromhex(code))
    u.mem_map(0x9878000, 0x3000)
    u.mem_write(0x50000, b"\xc3")
    for call in (0x791ace5, 0x791acfa, 0x791ad7b, 0x791ad89):
        dest = call+6+unpack("<i", pe.get_data(call+2, 4))[0]
        u.mem_write(dest, pack("<Q", 0x50000))  # no heap cleanup in the fixture

    def invoke(site, rcx, rdx, r8):
        for reg, val in ((x.UC_X86_REG_RSP, stack), (x.UC_X86_REG_RCX, rcx),
                         (x.UC_X86_REG_RDX, rdx), (x.UC_X86_REG_R8, r8),
                         (x.UC_X86_REG_R9, 16)):
            u.reg_write(reg, val)
        u.mem_write(stack, pack("<Q", 0x101000))
        u.emu_start(site, 0x101000, count=200000)
        assert u.reg_read(x.UC_X86_REG_RIP) == 0x101000

    def secure():
        invoke(0x791c7d0, t, 14, m)
        return unpack("<I", u.mem_read(t+0x90, 4))[0] != 2

    u.mem_write(t+0x90, pack("<I", 2))
    u.mem_write(m+0x616, bytes([20]))
    u.mem_write(m+0x607, bytes([1]))
    name = b"runtime-spawn-14-liebherr-ltm1050"
    u.mem_write(m+8, pack("<QQ", 0x60000, len(name)))
    u.mem_write(0x60000, name)
    u.mem_write(m+0x3fc, pack("<4f", 0., 0., 0., 1.))
    for stop in range(13):
        length = stop*.511
        bed.place(t, b"runtime-dada-low-loader-2", 0.)
        u.mem_write(t+0x1e0, pack("<ff", 0., 1.))
        u.mem_write(deck+56, pack("<ff", length, 0.))
        row = deck+1920+160*2
        u.mem_write(row+12, pack("<f", -6.192-length))
        u.mem_write(row+0x44, pack("<3f", 8.97+length, -1.6-length*.5, 2.55))
        for lateral, height, z in ((0., 1.11, -5-length), (1., 1.11, -1-length),
                                   (0., 0., -1-length), (0., 2., -1-length)):
            u.mem_write(m+0x594, pack("<3f", lateral, height, 84+z))
            assert not secure(), (stop, lateral, height, z)
        u.mem_write(m+0x594, pack("<3f", 0., 1.11, 83-length))
        u.mem_write(m+0x607, bytes([0]))
        assert not secure()
        u.mem_write(m+0x607, bytes([1]))
        u.mem_write(m+0x5b4, pack("<f", 3.))
        assert not secure()
        u.mem_write(m+0x5b4, pack("<f", 0.))
        u.mem_write(0x60000, b"X")
        assert not secure()
        u.mem_write(0x60000, name)
        assert secure(), stop
        assert unpack("<Q", u.mem_read(t+0x88, 8))[0] == 14
        assert unpack("<f", u.mem_read(t+0xa4, 4))[0] == 26500
        u.mem_write(t+0x188, pack("<3f", 4., 0., 90.))
        invoke(0x791cf40, t, fleet, 16)
        pos = unpack("<3f", u.mem_read(m+0x594, 12))
        assert max(abs(a-b) for a, b in zip(pos, (4., 1.11, 89-length))) < .001, pos
        invoke(0x791cbb0, 0x52000, t, fleet)
        assert unpack("<I", u.mem_read(t+0x90, 4))[0] == 2
    print("PASS native secure, tow, release at 13 lengths, brake, speed, identity and support gates")


if __name__ == "__main__":
    run(sys.argv[1])
    restraints(sys.argv[1])
