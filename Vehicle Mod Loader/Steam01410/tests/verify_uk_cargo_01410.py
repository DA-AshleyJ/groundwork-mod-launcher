"""Replay the UK bed and soil renderer inside a prepared Steam 0.1.4.10 fleet."""
import json
import mmap
from math import cos, sin
from pathlib import Path
from struct import pack, unpack
import sys
import zlib

import pefile
import unicorn as uc
from unicorn import x86_const as x


def cpu_for(pe):
    u = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_64)

    def page(cpu, op, addr, size, val, _):
        if addr < 0x500000 or addr >= pe.OPTIONAL_HEADER.SizeOfImage:
            return False
        cpu.mem_map(addr & ~4095, 4096)
        cpu.mem_write(addr & ~4095, pe.get_data(addr & ~4095, 4096))
        return True

    u.hook_add(uc.UC_HOOK_MEM_UNMAPPED, page)
    u.mem_map(0x10000, 0x390000)
    return u


class Bed:
    def __init__(self, pe, count=2):
        self.u = u = cpu_for(pe)
        self.world, machine, trailers = 0x10000, 0x20000, 0x30000
        self.trailer = trailers + (count-1)*0x238
        self.start = 0x740d803 + unpack("<i", pe.get_data(0x740d7ff, 4))[0]
        self.state = next(s.VirtualAddress for s in pe.sections if s.Name.startswith(b".ptodata")) + 0x80
        u.mem_write(self.world+0x29f8, pack("<QQ", trailers, count))
        u.mem_write(self.world+0x2e50, pack("<QQ", machine, 2))
        u.mem_write(self.world+0x3178, pack("<Q", 0))
        u.mem_write(machine+0x594, pack("<fff", -130, 0, 84))
        u.mem_write(machine+0x616, b"\x19")
        self.place(self.trailer, b"runtime-aggregate-tipper-12", -130)
        self.place(trailers, b"runtime-man-hooklift-tipper-0", -127, kind=0)
        # Only the world update is stubbed. Feed its resulting native particle
        # arrays into the installed UK trailer wrapper and cargo routine.
        u.mem_write(0x2f0008, pack("<Q", 0x101000))
        u.mem_map(0x7486000, 4096)
        u.mem_write(0x74864b0, b"\xc3")

    def place(self, addr, name, origin_x, kind=1, yaw=0.):
        u = self.u
        u.mem_write(addr, pack("<QQ", 1, 1))
        u.mem_write(addr+0x48, pack("<QQ", addr+0xa0000, len(name)))
        u.mem_write(addr+0xa0000, name)
        u.mem_write(addr+0x178, pack("<7f", 0, sin(yaw/2), 0, cos(yaw/2), origin_x, 0, 84))
        u.mem_write(addr+0x1e4, pack("<f", 1.))
        u.mem_write(addr+0x230, bytes([kind]))

    def particles(self, rows):
        fields = ((8, "3f"), (0x20, "3f"), (0x50, "f"), (0x68, "f"), (0x1d0, "B"))
        for i, (record, fmt) in enumerate(fields):
            addr = 0x160000 + i*0x20000
            self.u.mem_write(self.world+0x1e20+record, pack("<QQ", addr, len(rows)))
            self.u.mem_write(addr, b"".join(pack("<"+fmt, *row[i]) for row in rows))

    def tick(self):
        u = self.u
        u.reg_write(x.UC_X86_REG_RDX, self.world)
        u.reg_write(x.UC_X86_REG_RCX, 0x2f0300)
        u.reg_write(x.UC_X86_REG_XMM2, int.from_bytes(pack("<f", 1/30), "little"))
        u.reg_write(x.UC_X86_REG_RSP, 0x2f0008)
        u.emu_start(self.start, 0x101000, count=10000000)
        assert u.reg_read(x.UC_X86_REG_RIP) == 0x101000
        return unpack("<ffI", u.mem_read(self.state+40, 12))

    def pos(self, i):
        return unpack("<3f", self.u.mem_read(0x160000+12*i, 12))

    def visible_soil(self, record=None, *, hidden=False):
        u = self.u
        name = b"Platform_Trailer_Ramp_7"
        u.mem_write(0x2f0500, name)
        u.mem_write(0x2f0060, pack("<Q", 0x2f0500))
        u.mem_write(0x2f00c8, pack("<Q", 0x2f0580))
        u.reg_write(x.UC_X86_REG_RSP, 0x2f0000)
        u.reg_write(x.UC_X86_REG_RSI, record or self.trailer)
        u.reg_write(x.UC_X86_REG_R9, len(name))
        stop = 0x3ae1d9d if hidden else 0x3ae2a57
        u.emu_start(0x3ae1967, stop, count=2000)
        if hidden:
            assert u.reg_read(x.UC_X86_REG_RIP) == stop
            return
        assert u.reg_read(x.UC_X86_REG_RIP) == 0x3ae2a57
        return unpack("<2f", u.reg_read(x.UC_X86_REG_XMM6).to_bytes(16, "little")[:8])[1]


def parcel(y, x=-130., z=85., volume=.02, speed=-4., phase=0):
    return ((x, y, z), (0., speed, 0.), (volume,), (.1,), (phase,))


def verify_mask(path):
    with path.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as buf:
        node = b"Platform_Trailer_Ramp_7"
        key = buf.find(node)
        assert key != -1, "The UK trailer is missing its cargo surface"
        addr = buf.rfind(b"glTF\x02\x00\x00\x00", 0, key)
        assert addr != -1
        size = unpack("<I", buf[addr+12:addr+16])[0]
        model = json.loads(buf[addr+20:addr+20+size])
        index, = (i for i, n in enumerate(model["nodes"]) if n.get("name") == node.decode())
        assert index in model["scenes"][model.get("scene", 0)]["nodes"]
        mesh = model["meshes"][model["nodes"][index]["mesh"]]
        primitive, = mesh["primitives"]
        surface = model["accessors"][primitive["attributes"]["POSITION"]]
        assert surface["count"] == 481
        assert surface["min"][0] >= -1.145 and surface["max"][0] <= 1.145
        assert surface["min"][2] >= -3.33 and surface["max"][2] <= 5.51
        material = model["materials"][primitive["material"]]
        assert material.get("doubleSided") is True
        texture = material["pbrMetallicRoughness"]["baseColorTexture"]["index"]
        image = model["images"][model["textures"][texture]["source"]]
        view = model["bufferViews"][image["bufferView"]]
        start = addr+28+size+view["byteOffset"]
        png = buf[start:start+view["byteLength"]]
        assert image["mimeType"] == "image/png" and png[12:16] == b"IHDR"
        assert unpack(">IIBB", png[16:26]) == (128, 128, 8, 6)
        assert png[37:41] == b"IDAT"
        raw = zlib.decompress(png[41:41+unpack(">I", png[33:37])[0]])
        assert len(raw) == 128*513 and not any(raw[::513])
        assert all(raw[i+4:i+513:4] == b"\xff"*128 for i in range(0, len(raw), 513))



def road_test(pe, count=20):
    # The live 0.1.4.10 EC950 dump released twenty parcels of this size.
    # Also test a full 3.28 m3 bucket equivalent at the same parcel size.
    # Exercise a bootstrapped trailer, a 90-degree bend, then braking.
    bed = Bed(pe)
    bed.particles([((-130 + .13*(i%5-2), 2.4, 84 + .25*((i//5)%6)), (0., -4., 0.),
                    (.0079474729,), (.13082,), (0,)) for i in range(count)])
    volume, _, settled = bed.tick()
    assert settled == count and abs(volume-count*.0079474729)<.00005
    px,pz,yaw = -130.,84.,0.
    for step in range(210):
        speed = min(10., step/3., (209-step)/3.)
        if 60 <= step < 150:
            yaw += 1.57079632679 / 90
        px += speed*sin(yaw)/30
        pz += speed*cos(yaw)/30
        bed.u.mem_write(bed.trailer+0x178, pack("<7f",0,sin(yaw/2),0,cos(yaw/2),px,0,pz))
        carried, discharged, settled = bed.tick()
        assert (carried,discharged,settled)==(volume,0.,count), (step,carried,discharged,settled)
        assert abs(bed.visible_soil()-(1.662+.103*volume))<.001
    print(f"UK cargo solver kept {count} parcels through a simulated bend and stop.")


def switch_test(pe):
    # Switch hitch to a second numbered trailer then return to the previous
    # one. Cargo stays in world space, unrelated MAN bodies stay untouched.
    bed = Bed(pe, 3)
    other = 0x30238
    bed.place(other, b"runtime-aggregate-tipper-2", -100.)
    bed.particles([parcel(2.4, volume=.125)]*24 + [parcel(2.5, x=-100., volume=.25)])
    assert bed.tick() == (3., 0., 24)
    old_positions = [bed.pos(i) for i in range(24)]
    bed.u.mem_write(other+8, pack("<Q", 0))
    assert bed.tick() == (.25, 0., 1)
    assert unpack("<Q", bed.u.mem_read(bed.state+248, 8))[0] == other
    assert old_positions == [bed.pos(i) for i in range(24)]
    assert bed.pos(24)[0] == -100.
    bed.u.mem_write(other+8, pack("<Q", 1))
    assert bed.tick() == (3., 0., 24)
    assert bed.pos(24)[0] == -100.
    assert all(abs(bed.pos(i)[0]+130.) < 1.145 for i in range(24))


def run(path):
    verify_mask(path)
    pe = pefile.PE(str(path), fast_load=True)
    road_test(pe)
    road_test(pe, 413)
    switch_test(pe)
    bed = Bed(pe, 18)
    bed.place(0x30238, b"runtime-aggregate-tipper-0", -90)
    bed.particles([parcel(2.35), parcel(2.35, x=-127), parcel(2.35, phase=1),
                   parcel(3.8), parcel(2.4, speed=3), parcel(2.5, z=90), parcel(.15)])
    volume, _, count = bed.tick()
    assert count == 1 and abs(volume-.02) < .00001 and abs(bed.pos(0)[1]-1.655) < .0001
    assert bed.visible_soil() > 1.555
    clone = 0x43000
    bed.place(clone, b"runtime-aggregate-tipper-12", -130)
    assert bed.visible_soil(clone) == bed.visible_soil()
    for suffix in (b"1", b"012", b"13", b"120", b"12000000000000000000"):
        bed.place(clone, b"runtime-aggregate-tipper-" + suffix, -130)
        bed.visible_soil(clone, hidden=True)
    assert unpack("<H", bed.u.mem_read(bed.state+246, 2))[0] == 3
    assert all(abs(bed.pos(i)[1]-y) < .0001 for i, y in enumerate((2.35, 2.35, 3.8, 2.4, 2.5, .15), 1))
    # The turning trailer's front is now roughly along world X.
    bed = Bed(pe)
    bed.place(bed.trailer, b"runtime-aggregate-tipper-0", -130, yaw=1.57)
    bed.particles([parcel(2.3, x=-126, z=84), parcel(2.3, x=-130, z=88)])
    assert bed.tick()[2] == 1 and abs(bed.pos(0)[1]-1.655) < .0001
    assert abs(bed.pos(1)[1]-2.3) < .0001
    # Carry repeated free parcels at capacity and exercise the discharge path.
    bed = Bed(pe)
    bed.particles([parcel(2.35, volume=.25)]*64)
    assert bed.tick() == (15.5, 0., 62)
    assert abs(bed.visible_soil()-3.182) < .001
    bed.u.mem_write(bed.trailer+0x188, pack("<f", -129.5))
    assert bed.tick() == (15.5, 0., 62)
    assert abs(bed.pos(0)[0]+129.5) < .001
    bed.u.mem_write(bed.trailer+0x1e4, pack("<f", .4))
    for _ in range(10):
        volume, discharged, _ = bed.tick()
        if discharged:
            break
    assert discharged > 0 and abs(volume+discharged-15.5) < .001
    print("UK tipper passed RGBA soil, mixed-fleet loading, 15.5 m3 limit, transport and tipping.")


if __name__ == "__main__":
    run(Path(sys.argv[1]))
