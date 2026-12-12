"""Exercise replacement of native trailer storage during haulage. Pass fleet EXE."""
from math import cos, sin
from pathlib import Path
from struct import pack, unpack
import sys
import pefile
from verify_uk_cargo_01410 import Bed, parcel


def road(pe, speed, yaw_step, relocate_world=False):
    bed = Bed(pe, 1)
    bed.u.mem_write(bed.world+0x3178, pack("<Q", 1))
    bed.u.mem_write(0x20000+0x620+0x616, bytes([18]))
    name = b"runtime-aggregate-tipper-12"
    # Existing parcel near the rear plane from the incident, plus a front
    # and a side parcel, a loose one on the ground and a contained one.
    bed.place(bed.trailer, name, -130.)
    bed.particles([parcel(2.4, z=84.-3.141), parcel(2.4, z=84.+5.40),
                   parcel(2.4, x=-128.92), parcel(.2, z=84.+4.), parcel(2.3, phase=1)])
    v, _, n = bed.tick()
    assert n == 3
    off_bed = [bed.pos(i) for i in (3, 4)]
    px, pz = -130., 84.
    for step in range(1, 101):
        yaw = yaw_step*min(step, 70)
        travel = speed/30 if step <= 85 else 0.
        px += travel*sin(yaw)
        pz += travel*cos(yaw)
        if relocate_world:
            other = 0x10000 if step % 2 == 0 else 0x70000
            bed.u.mem_write(other, bytes(bed.u.mem_read(bed.world, 0x4000)))
            bed.world = other
        else:
            bed.trailer = 0x30000 if step % 2 == 0 else 0x44000
            bed.u.mem_write(bed.world+0x29f8, pack("<Q", bed.trailer))
        bed.u.mem_write(bed.world+0x3168, pack("<Q", step))
        bed.place(bed.trailer, name, px, yaw=yaw)
        bed.u.mem_write(bed.trailer+0x190, pack("<f", pz))
        got, discharged, count = bed.tick()
        assert (got, discharged, count) == (v, 0., n), (step, speed, got, discharged, count)
        assert off_bed == [bed.pos(i) for i in (3, 4)]
    rx, _, rz = bed.pos(0)
    assert abs((rx-px)*sin(yaw)+(rz-pz)*cos(yaw)+3.141) < .002
    print(f"PASS 100 steps {speed:.2f} m/s, {yaw_step:.3f} rad/tick, world switch {relocate_world}")


def identity_change(pe, change):
    bed = Bed(pe, 1)
    bed.place(bed.trailer, b"runtime-aggregate-tipper-12", -130.)
    bed.u.mem_write(bed.world+0x3168, pack("<Q", 100))
    bed.particles([parcel(2.4, z=84.-3.141)])
    assert bed.tick()[2] == 1
    old = bed.pos(0)
    name = b"runtime-aggregate-tipper-012" if change == 'id' else b"runtime-aggregate-tipper-12"
    bed.place(bed.trailer, name, -130.)
    bed.u.mem_write(bed.trailer+0x190, pack("<f", 94. if change == 'teleport' else 84.67))
    bed.u.mem_write(bed.world+0x3168, pack("<Q", 20 if change == 'reset' else 101))
    assert bed.tick()[2] == 0 and bed.pos(0) == old, change


def run(pe):
    for speed, yaw in ((4.35, .006), (20.12, .010), (-20.12, -.010), (4., -.026)):
        road(pe, speed, yaw)
    road(pe, 20.12, -.010, True)
    for reason in ("id", "teleport", "reset"):
        identity_change(pe, reason)
    print("PASS leading zero ID change, teleport, tick reset and ground exclusion")


if __name__ == "__main__":
    run(pefile.PE(str(Path(sys.argv[1])), fast_load=True))
