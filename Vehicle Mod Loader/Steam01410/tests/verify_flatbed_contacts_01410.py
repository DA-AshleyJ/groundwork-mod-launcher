"""Check the real native contact query on a built MAN fleet runtime."""

from math import cos, sin
from struct import pack, unpack
from verify_dealer_01410 import BASE, RCX, RAX, identifier, order, returned, run
from unicorn.x86_const import (
    UC_X86_REG_XMM0 as X0, UC_X86_REG_XMM1 as X1, UC_X86_REG_XMM2 as X2,
)


def bits(value):
    return unpack("<I", pack("<f", value))[0]


def query(identity, x, z, yaw=0, origin=(0, 0, 0)):
    # The CRT trigonometry leaves are substituted with their exact input angle
    # results. The native deck/contact implementation itself executes unchanged.
    calls = {
        BASE + 0x94748B0: lambda cpu: cpu.reg_write(X0, bits(sin(yaw))),
        BASE + 0x94748DA: lambda cpu: cpu.reg_write(X0, bits(cos(yaw))),
    }
    world_x = origin[0] + x * cos(yaw) + z * sin(yaw)
    world_z = origin[2] - x * sin(yaw) + z * cos(yaw)
    cpu, _ = run(0x791AF10, [returned], {RCX: order, X1: bits(world_x), X2: bits(world_z)}, [
        (order + 0x48, pack("<QQ", identifier, len(identity))),
        (identifier, identity),
        (order + 0x178, pack("<4f", 0, sin(yaw / 2), 0, cos(yaw / 2))),
        (order + 0x188, pack("<3f", *origin)),
        (order + 0x1E0, pack("<f", yaw)),
    ], calls=calls, limit=6000)
    return cpu.reg_read(RAX), unpack("<f", pack("<I", cpu.reg_read(X0) & 0xffffffff))[0]


for identity in (b"runtime-low-loader-1", b"runtime-man-hooklift-flatbed-3",
                 b"runtime-man-hooklift-flatbed-123"):
    for yaw in (0, .7, 2.8):
        for origin in ((0, 0, 0), (-118, 53.28, 273)):
            for x, z in ((0, -8), (0, -6.5), (0, -3), (1.35, 0)):
                assert query(identity, x, z, yaw, origin)[0] == 0, (identity, x, z, yaw)
            for x, z in ((0, 0), (1, 0), (0, 3)):
                valid, height = query(identity, x, z, yaw, origin)
                assert valid == 1 and abs(height - origin[1] - (.50709218 - .03825238*z)) < 1e-4
            for z in (-2.4, -2, -1.5):
                assert query(identity, 0, z, yaw, origin)[0] == 1

for identity in (b"stock-low-loader", b"runtime-low-loader-0",
                 b"runtime-man-hooklift-flatbed-x", b"runtime-man-hooklift-flatbed-3-extra"):
    valid, height = query(identity, 0, -8)
    assert valid == 1 and abs(height - 1.218) < 1e-5

print("MAN flatbed rear and side ghost contacts rejected at three headings and two world positions.")
print("Visible deck support, stock low-loader, MAN tipper and unrelated identities retained.")


def query_solids(identity, mode, coupled=False, phase=.5):
    from verify_dealer_01410 import RDX, R8, frame, scratch

    next_allocation = [scratch + 0x16000]
    def allocate(cpu):
        address = next_allocation[0]
        next_allocation[0] += (cpu.reg_read(R8) + 15) // 16 * 16
        cpu.reg_write(RAX, address)
    def reserve(cpu):
        vector = cpu.reg_read(RCX)
        capacity, old, length = unpack("<3Q", cpu.mem_read(vector, 24))
        capacity = max(4, capacity * 2)
        address = next_allocation[0]
        next_allocation[0] += capacity * 24
        cpu.mem_write(address, bytes(cpu.mem_read(old, length * 24)))
        cpu.mem_write(vector, pack("<3Q", capacity, address, length))
    calls = {BASE + 0x8F5ACC0: allocate, BASE + 0x94BCA30: reserve,
             returned+0x100:lambda cpu: cpu.reg_write(RAX,1),
             returned+0x110:lambda cpu: cpu.reg_write(RAX,1)}
    cpu, _ = run(0x7918BB0, [returned], {RCX: frame, RDX: order}, [
        (order + 0x48, pack("<QQ", identifier, len(identity))), (identifier, identity),
        (order + 0x178, pack("<4f", 0, 0, 0, 1)),
        (order,pack("<Q",coupled)),
        (order + 0x232, bytes((mode,))), (order + 0x1E4, pack("<f", phase)),
        (BASE+0x9878C18,pack("<Q",returned+0x100)),
        (BASE+0x9878C10,pack("<Q",returned+0x110)),
    ], calls=calls, limit=15000)
    capacity,pointer,count=unpack("<3Q",cpu.mem_read(frame,24))
    assert count<=capacity
    return [unpack("<10f", cpu.mem_read(pointer + i * 60 + 16, 40)) for i in range(count)]


for identity in (b"runtime-low-loader-1", b"runtime-man-hooklift-flatbed-3"):
    for mode in (0, 2, 3, 5):
        boxes = query_solids(identity, mode)
        assert len(boxes) == 6
        for x, y, z, qx, qy, qz, qw, hx, hy, hz in boxes:
            assert z > -2 and z < 4.545
            assert abs(x) + hx < 1.232
            assert hx > 0 and hy > 0 and hz > 0
for identity in (b"stock-low-loader", b"runtime-low-loader-0",
                 b"runtime-man-hooklift-flatbed-x"):
    assert any(box[2]-box[9]<-8 for box in query_solids(identity, 0))
for identity in (b"runtime-low-loader-1", b"runtime-man-hooklift-flatbed-3"):
    floor, mid, loaded = [query_solids(identity,mode,True,p)[0] for mode,p in ((4,1),(5,.5),(2,0))]
    assert abs(floor[2]-1.73)<.01 and abs(loaded[2]-8.52606)<.001, (floor,loaded)
    assert floor[2] < mid[2] < loaded[2] and loaded[1]>1.1
    assert abs(loaded[3])<1e-5 and abs(mid[3])>.2
print("Native solid box generation uses six model-fitted boxes through loading and transport.")
