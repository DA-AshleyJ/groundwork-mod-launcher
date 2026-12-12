"""Check actual wheel controller and transforms on a synthetic seven-node vehicle.

Usage (Windows): verify_ewr_drive.py ABSOLUTE_PATH_TO_BUILT_EwrWheels.dll
"""
import ctypes as c
from math import asin, degrees, isclose
from pathlib import Path
from struct import pack_into, unpack_from
import sys

dll = c.WinDLL(str(Path(sys.argv[1]).resolve(strict=True)))
dll.EwrBind.argtypes = [c.c_void_p, c.c_uint64, c.c_void_p, c.c_uint64]
dll.EwrBind.restype = c.c_void_p
dll.EwrRender.argtypes = [c.c_void_p, c.c_void_p, c.c_uint64, c.c_uint32, c.c_void_p]
dll.EwrRender.restype = None
buffer = c.create_string_buffer
addr = c.addressof
world, node, sim, record = buffer(0x200), buffer(0x200), buffer(0x3200), buffer(0x620)
names = [buffer(name) for name in sorted([b"!GWS_EWR130E____", b"EWR_FL", b"EWR_FR", b"EWR_RL",
                                         b"EWR_RR", b"EWR_SteerL", b"EWR_SteerR"])]
entries, table, column = buffer(7*24), buffer(72), buffer(48)
transforms, ticks, index = buffer(7*48), buffer(7*4), buffer(8)
pack_into("<QQ", world, 8, addr(entries), 7)
pack_into("<Q", world, 0x28, 1)
pack_into("<QQ", world, 0x170, addr(table), 1)
pack_into("<QQQ", table, 0x10, 7, addr(column), 1)
pack_into("<QQ", table, 0x38, addr(index), 1)
pack_into("<q", index, 0, -1)
pack_into("<QQ", column, 8, 48, addr(transforms))
pack_into("<Q", column, 0x28, addr(ticks))
pack_into("<QQ", sim, 0x2E50, addr(record), 1)
for i, name in enumerate(names):
    pack_into("<QQ", node, 0x10+i*0x18, addr(name), len(name.value))
    pack_into("<Q", node, 0x110+i*8, 0x1FFFFFFFF-i)
    pack_into("<Ii8xI", entries, 24*i, 1, ~i, 1)
pack_into("<H", node, 0x16A, 6)
assert not dll.EwrBind(world, 0, node, 0)
pack_into("<H", node, 0x16A, 7)
pointer = dll.EwrBind(world, 0, node, 0)
assert pointer
drive = c.CFUNCTYPE(None, c.c_void_p, c.c_float, c.c_float, c.c_float, c.c_float)(pointer)


def advance(speed, differential, steps):
    c.memset(addr(record), 0, len(record))
    for _ in range(steps):
        drive(record, speed, differential, 1 / 60, 0)
    return tuple(unpack_from("<f", record, i)[0] for i in (0x5A0, 0x5B4, 0x5BC))


assert isclose(advance(1, 0, 300)[1]*3.6, 30, abs_tol=.01)
assert isclose(advance(-1, 0, 300)[1]*3.6, -15, abs_tol=.01)
assert advance(0, -.5, 60)[:2] == (0., 0.)
left, right = advance(.5, .5, 60), advance(.5, -.5, 60)
assert left[0] < 0 < right[0] and isclose(left[0], -right[0])
assert isclose(degrees(right[2]), 34, abs_tol=.01)
for tick in (1, 2):
    pack_into("<f", record, 0x5B8, tick*.1)
    dll.EwrRender(world, sim, 0, tick, None)
angles = [degrees(2*asin(unpack_from("<f", transforms, i*48 + (4 if i>4 else 0))[0]))
          for i in range(1, 7)]
assert 0 < angles[0] < angles[1] and 0 < angles[2] < angles[3]
assert angles[4] > 34 > angles[5] > 0
assert unpack_from("<6I", ticks, 4) == (2, 2, 2, 2, 1, 1)
print("EWR130E controller passed 30/15 km/h, no pivot turn, symmetric steering, wheel roll and Ackermann.",
      [round(a, 2) for a in angles])
