"""Exercise the installed Dada deck and lamps without starting the game."""
import json
import sys
from struct import pack, unpack

import pefile
from unicorn import x86_const as x

from drawbar_lights_01410 import KEY_SITE, KEY_RESTART, TABLE_SITE, TABLE_STOCK, TABLE_ADDRESS, TABLE_SIZE
from verify_uk_cargo_01410 import Bed
from verify_uk_hoist_01410 import render


def check(got, expected):
    assert len(got) == len(expected)
    assert max(abs(a-b) for a, b in zip(got, expected)) < .00005, (got, expected)


def run(path):
    pe = pefile.PE(path, fast_load=True)
    bed = Bed(pe, 1)
    cpu, world, trailer = bed.u, bed.world, bed.trailer
    tag = b"runtime-dada-low-loader-0"
    bed.place(trailer, tag, 0.)
    cpu.mem_write(world+0x3178, pack("<Q", 1))
    cpu.mem_write(trailer+0x190, pack("<f", 0.))
    cpu.mem_write(trailer+0x1e4, pack("<f", 0.))
    cpu.mem_write(trailer+0x90, pack("<I", 2))  # Native empty cargo option
    deck = bed.state + 4096
    # The existing Bed fixture stubs the native physics call. Simulate
    # foreground, process and key state so no actual Windows input is read.
    cpu.mem_map(159875512 & ~4095, 8192)
    for i, (slot, body) in enumerate(((159875240, "b801000000c3"), (159875408, "c70201000000c3"),
                                      (159877664, "b801000000c3"), (159875512, "0fb68100000600c1e00fc3"))):
        stub = 0x50000 + 64*i
        cpu.mem_write(slot, pack("<Q", stub))
        cpu.mem_write(stub, bytes.fromhex(body))

    def step(*keys):
        cpu.mem_write(0x60000, bytes(int(key in keys) for key in range(256)))
        bed.tick()
        return unpack("<ff", cpu.mem_read(deck+16, 8))

    home, wider, narrower = 0x24, 0x21, 0x22
    check(step(), (0., 0.))
    for _ in range(45):
        length, width = step(home, wider)
    check((length, width), (0., .7))
    for i in range(1, 181):
        position = i*6.132/180
        cpu.mem_write(trailer+0x190, pack("<f", position))
        check(step(home), (position, .7))
        axles = unpack("<3f", cpu.mem_read(deck+1920+0x60, 12))
        check(axles, tuple(z-position for z in (-1.493, -2.772, -4.039)))
    step()
    step(home)
    for i in range(179, -1, -1):
        position = i*6.132/180
        cpu.mem_write(trailer+0x190, pack("<f", position))
        check(step(home), (position, .7))
    for _ in range(45):
        length, width = step(narrower)
    check((length, width), (0., 0.))
    # Releasing Home mid-hole must catch the next stop, then stay secured.
    step(home)
    for i in range(1, 19):
        cpu.mem_write(trailer+0x190, pack("<f", i*.04))
        length, width = step(home) if i <= 4 else step()
    check((length, width), (.511, 0.))
    cpu.mem_write(trailer+0x1e4, pack("<f", 1.))
    check(step(home, wider), (.511, 0.))
    cpu.mem_write(trailer+0x1e4, pack("<f", 0.))
    # A secured machine, additional load or nested trailer locks both controls.
    for field, full, empty in ((0x90, 1, 2), (0x68, 1, 0), (0x10, 1, 0), (0x80, 1, 0)):
        cpu.mem_write(trailer+field, pack("<I", full))
        check(step(home, wider), (.511, 0.))
        assert unpack("<I", cpu.mem_read(deck+28, 4))[0] == 0
        cpu.mem_write(trailer+field, pack("<I", empty))
    check(step(home, wider), (.511, .55/30))
    check(step(narrower), (.511, 0.))
    print("PASS Dada cargo interlock and adjustment after release")
    print("PASS Dada extension, retraction, axle travel, width, pin catch and ramp gate")

    root, obj, lamp, stack = 0x140000, 0x150000, 0x160000, 0x2f0008
    cpu.mem_write(root+0x300, pack("<Q", world))
    cpu.mem_write(root+0x2c8, pack("<Q", obj))
    cpu.mem_write(obj, pack("<QQB", 0x8000000000000000, 0, 1))

    def execute(begin, end):
        cpu.reg_write(x.UC_X86_REG_RBP, root)
        cpu.reg_write(x.UC_X86_REG_RSP, stack)
        cpu.emu_start(begin, end, count=1200)
        assert cpu.reg_read(x.UC_X86_REG_RIP) == end
        assert cpu.reg_read(x.UC_X86_REG_RSP) == stack

    def select(name, stock=False):
        cpu.mem_write(trailer+0x48, pack("<QQ", 0x40000, len(name)))
        cpu.mem_write(0x40000, name)
        cpu.reg_write(x.UC_X86_REG_RDX, obj)
        execute(KEY_SITE, KEY_SITE+7 if stock else KEY_RESTART)
        if not stock:
            # The selector returns a pointer to a static key by LEA. Unicorn
            # maps pages on emulated loads, not on Python mem_read calls.
            # Read the returned RVA from the same PE as the lamp table.
            addr = cpu.reg_read(x.UC_X86_REG_RAX)
            size = cpu.reg_read(x.UC_X86_REG_R12)
            assert 0 < size <= 128 and 0 < addr <= pe.OPTIONAL_HEADER.SizeOfImage - size
            key = pe.get_data(addr, size)
            assert len(key) == size
            return key.decode("ascii")

    def position(light):
        cpu.mem_write(lamp+12, pack("<4f", *light["position"], light["yaw_degrees"]))
        cpu.reg_write(x.UC_X86_REG_R12, lamp)
        cpu.reg_write(x.UC_X86_REG_RSI, obj)
        cpu.reg_write(x.UC_X86_REG_XMM1, 0x3f800000)
        execute(0x3c46945, 0x3c46977)
        return unpack("<ff", cpu.mem_read(root+0x2b0, 8)) + unpack("<f", cpu.mem_read(root+0x280, 4))

    def pose(part):
        if not part:
            return (0, 0, 0)
        return render(bed, "Platform_Trailer_Ramp_"+part, (0, 0, 0, 1, 0, 0, 0))[4:]

    execute(TABLE_SITE, TABLE_SITE+len(TABLE_STOCK))
    ptr, size = unpack("<QQ", cpu.mem_read(root+0x18, 16))
    data = json.loads(pe.get_data(ptr, size))
    key = select(tag)
    assert key == "dada-lowloader03.glb"
    lights = data.pop(key)
    assert all(data[k] == v for k, v in json.loads(pe.get_data(TABLE_ADDRESS, TABLE_SIZE)).items())
    assert len(lights) == len(data["platform-trailer.glb"]) == 16
    carriers = "T BJPDDTT AIOCCT"
    for travel in [i*.511 for i in range(13)] + [.151, 1.1, 2.8, 3.51, 4.9, 6.055]:
        for width in (0, .35, .7):
            cpu.mem_write(deck+16, pack("<ff", travel, width))
            for part, light in zip(carriers, lights, strict=True):
                offset = pose(part.strip())
                check(position(light), tuple(a+b for a, b in zip(light["position"], offset)))
            check(pose("N"), (0, 0, -travel/2))
            check(pose("M"), (0, 0, -travel))
            check(pose("G"), (width, 0, -travel/2))
            check(pose("H"), (-width, 0, -travel/2))
    select(b"runtime-platform-trailer-0", stock=True)
    for light in lights:
        check(position(light), light["position"])
    # With the deck extended, verify that the other fitted trailers
    # still select their own layouts and keep their original coordinates.
    for sibling, layout in ((b"runtime-aggregate-tipper-0", "aggregate-tipper.glb"),
                            (b"runtime-man-hooklift-drawbar-0", "man-drawbar-drag.glb")):
        if layout in data:
            assert select(sibling) == layout and data[layout]
            for light in data[layout]:
                check(position(light), light["position"])
            print(f"PASS {layout} selector and {len(data[layout])} lamp positions")
    assert select(tag[:-1]+b"12") == key
    cpu.mem_write(deck+16+20*12, pack("<ff", 2.044, .5))
    check(position(lights[5]), (-1.778, .693, -2.8806))
    check(position(lights[0]), (-1.017, .388, -8.27))
    check(position(lights[1]), (-1.060, 1.464, 6.515))
    print("PASS 912 Dada lamp coordinates, 13 stops, unlocked travel, stock trailer and independent trailer 12")


if __name__ == "__main__":
    run(sys.argv[1])
