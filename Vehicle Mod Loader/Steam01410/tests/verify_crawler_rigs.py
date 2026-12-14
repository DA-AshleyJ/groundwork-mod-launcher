"""Replay the shared EX-76 sites against all three simultaneously installed rig packages."""
import json
from math import isclose, tau
from pathlib import Path
from struct import pack, unpack
import sys
from zipfile import ZipFile

import pefile
from unicorn import x86_const as x

from verify_ec950_bucket_frame import emulator, payload_width
from verify_ec950_ram import run as verify_ram
from verify_ec950_tooth_route import run as verify_contact

MODELS = {
    "volvo-ec950el": (b"!GWS_VOLVO_950EL", 1.113, None),
    "fellward-f30x": (b"!GWS_FELLWARD_30", .545, (-.67, 3.151823, -1.988653)),
    "fellward-f46x": (b"!GWS_FELLWARD_46", .785, (-.848, 3.439, -1.823)),
}
MACHINE, NAME, FRAME, STACK, TREE, WORLD = 0x11000, 0x12000, 0x18000, 0x28000, 0x31000, 0x40000


def setup(image, name):
    u = emulator(image)
    u.mem_map(0x10000, 0x40000)
    u.mem_write(NAME, name)
    u.mem_write(MACHINE+8, pack("<QQ", NAME, len(name)))
    u.mem_write(MACHINE+0x616, bytes([25]))
    for reg in (x.UC_X86_REG_RSI, x.UC_X86_REG_RDI, x.UC_X86_REG_R14, x.UC_X86_REG_R15):
        u.reg_write(reg, MACHINE)
    u.reg_write(x.UC_X86_REG_RSP, STACK)
    u.reg_write(x.UC_X86_REG_RBP, FRAME)
    return u


def replay(u, start, stop):
    u.emu_start(start, stop, count=1500)
    assert u.reg_read(x.UC_X86_REG_RIP) == stop, hex(start)
    assert u.reg_read(x.UC_X86_REG_RSP) == STACK, hex(start)


def check_constructor(image, marker, rig):
    u = setup(image, marker)
    u.mem_write(TREE+0x16a, pack("<H", 1))
    u.mem_write(TREE+0x10, pack("<QQ", NAME, len(marker)))
    u.mem_write(FRAME+0x750, pack("<QQ", TREE, 0))
    u.mem_write(FRAME+0xa50, pack("<Q", TREE))
    u.mem_write(FRAME+0x9e0, bytes(8))
    replay(u, 0x47FD37F, 0x47FD386)
    if rig:
        cylinders = rig["hydraulics"]
        lifts = sorted((cylinders["lift_left"], cylinders["lift_right"]), key=lambda c: c["base"][0])
        for offset, cylinder in zip((0x850, 0x880, 0x8b0, 0x8e0), (*lifts, cylinders["stick"], cylinders["bucket"])):
            assert u.mem_read(FRAME+offset, 24) == pack("<6f", *cylinder["base"], *cylinder["rod"])
            if rig["id"] == "fellward-f46x":
                assert u.mem_read(FRAME+offset+28, 4) == pack("<f", .00001)
            else:
                assert u.mem_read(FRAME+offset+28, 4) == bytes(4)
    else:
        assert not any(u.mem_read(FRAME+0x850, 0xc0))
    replay(u, 0x47FD405, 0x47FD40D)
    if rig:
        for name, pos in rig["wheel_centres"].items():
            offset = FRAME + 0x390 + int(name.split("_")[-1])*0x20
            assert u.mem_read(offset, 12) == pack("<3f", *pos)
    else:
        assert not any(u.mem_read(FRAME+0x390, 0x340))


def check_numbered(image, name, rig):
    u = setup(image, name)
    key = rig["id"]
    _, width, pipe = MODELS[key]
    assert isclose(payload_width(image, name), rig["linkage_measurements"]["bucket_inside_width_m"]*.5-.025,
                   abs_tol=1.e-6)
    for site, stop, offset in ((0x3fdc95a, 0x3fdc961, 0x170), (0x3fdd9f4, 0x3fdd9fa, -0x40),
                               (0x434146a, 0x4341471, 0x970), (0x4341c9d, 0x4341ca4, 0x970)):
        target = FRAME + offset
        u.mem_write(target+0x48, pack("<QQf", TREE, 19, .8033))
        u.mem_write(TREE, b"Z"*160)
        replay(u, site, stop)
        assert u.mem_read(target+0x48, 20) == pack("<QQf", TREE, 19, width)
        assert u.mem_read(TREE, 152) != b"Z"*152 and u.mem_read(TREE+152, 8) == b"Z"*8
    replay(u, 0x739F42A, 0x739F431)
    addr = u.reg_read(x.UC_X86_REG_RAX)
    assert u.mem_read(addr, 300) == b"".join(pack("<3f", *p) for p in rig["bucket_linkage"]["collision_contour"])
    replay(u, 0x739F48D, 0x739F495)
    assert u.reg_read(x.UC_X86_REG_XMM0) == int.from_bytes(pack("<2f", rig["linkage_measurements"]["bucket_width_m"], 1), "little")
    u.mem_write(WORLD+0x2e50, pack("<QQ", MACHINE, 1))
    u.mem_write(FRAME+0x7d88, pack("<Q", WORLD))
    u.reg_write(x.UC_X86_REG_R8, TREE)
    replay(u, 0x7465881, 0x7465888)
    motor = rig["slew"]
    speed = motor["max_rpm"]*tau/60
    assert u.mem_read(TREE+8, 16) == pack("<4f", speed, speed, motor["acceleration_seconds"], motor["brake_seconds"])
    u.reg_write(x.UC_X86_REG_RDI, WORLD)
    replay(u, 0x753BBDA, 0x753BBE9)
    for reg, value in zip((x.UC_X86_REG_XMM15, x.UC_X86_REG_XMM6), rig["bucket_linkage"]["travel_rad"]):
        assert u.reg_read(reg) == int.from_bytes(pack("<f", value), "little")
    u.reg_write(x.UC_X86_REG_R13, MACHINE)
    replay(u, 0x3F4B32A, 0x3F4B331)
    assert u.mem_read(FRAME+0x3b0, 12) == (pack("<3f", *pipe) if pipe else bytes(12))


def run(exe, directory):
    image = pefile.PE(str(exe), fast_load=True)
    for key, (marker, _, _) in MODELS.items():
        path = directory / (key + ".gwsvehicle")
        with ZipFile(path) as archive:
            rig = json.loads(archive.read("excavator.rig.json"))
        verify_ram(str(exe), path, key.encode())
        verify_contact(exe, path, key.encode())
        check_constructor(image, marker, rig)
        for number in (0, 731, 12345678901234567890):
            check_numbered(image, f"runtime-spawn-{number}-{key}".encode(), rig)
        for bad in ("x", "", "123456789012345678901"):
            assert isclose(payload_width(image, f"runtime-spawn-{bad}-{key}".encode()), .775329, abs_tol=1.e-6)
    check_constructor(image, b"!GWS_FELLWARD_00", None)
    print("X96, FW30X and FW46X mounts, wheels, linkage, contacts, contents, slew, stops and exhaust passed.")


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]))
