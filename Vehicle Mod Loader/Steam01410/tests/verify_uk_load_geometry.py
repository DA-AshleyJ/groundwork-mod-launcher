"""Compare UK tipper geometry in existing reviewed game-mod fixtures; no game or saves."""

from math import cos, sin
from struct import pack, unpack
from verify_dealer_01410 import BASE, RCX, RAX, identifier, order, returned, run
from unicorn.x86_const import (
    UC_X86_REG_XMM0 as X0, UC_X86_REG_XMM1 as X1, UC_X86_REG_XMM2 as X2,
)


def bits(value):
    return unpack("<I", pack("<f", value))[0]


def query(identity, x, z, yaw=0, origin=(0, 0, 0), kind=1, phase=1.0):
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
        (order+0x230,bytes((kind,))), (order+0x1E4,pack("<f",phase)),
    ], calls=calls, limit=6000)
    return cpu.reg_read(RAX), unpack("<f", pack("<I", cpu.reg_read(X0) & 0xffffffff))[0]


def query_solids(identity, mode, kind=1, phase=1.0):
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
        (order + 0x230, bytes((kind,))), (order + 0x232, bytes((mode,))), (order + 0x1E4, pack("<f", phase)),
        (BASE+0x9878C18,pack("<Q",returned+0x100)),
        (BASE+0x9878C10,pack("<Q",returned+0x110)),
    ], calls=calls, limit=15000)
    capacity,pointer,count=unpack("<3Q",cpu.mem_read(frame,24))
    assert count<=capacity
    return [unpack("<10f", cpu.mem_read(pointer + i * 60 + 16, 40)) for i in range(count)]


# Published GLB coordinates: kingpin y=1.160m; axles z=(.188,-1.082,-2.352)m.
import sys
from verify_dealer_01410 import RBP, fleet, image
from drawbar_calibration_01410 import STOCK_ROW

uk=b"runtime-aggregate-tipper-0"
fallback=b"stock-low-loader"
site,end=0x791242D,0x7912438

def selected_calibration(tag):
    cpu,_=run(site,[BASE+end],{RBP:fleet,RAX:1},[
        (fleet+0x230,b"\x01"),(fleet+0x48,pack("<QQ",identifier,len(tag))),
        (identifier,tag),
    ])
    return image.get_data(cpu.reg_read(RAX)-BASE,0x94)

expected=bytes(image.get_data(STOCK_ROW,0x94))
assert selected_calibration(fallback)==expected, "stock low-loader changed"
row=selected_calibration(uk)
measured=tuple(round(unpack("<f", row[i:i+4])[0],3) for i in (0x34,0x60,0x64,0x68,0x74))
print("selected native UK calibration: kingpin height, axle pivots, tyre radius =",measured)
for mode in (0,2,5):
    boxes=query_solids(uk,mode)
    print("mode",mode,"stock/UK box count",len(query_solids(fallback,mode)),len(boxes),
          "UK centres z bounds", (round(min(b[2]-b[9] for b in boxes),3),round(max(b[2]+b[9] for b in boxes),3)))
    if sys.argv[2]=="candidate":
        assert len(boxes)==6 and all(b[2]-b[9]>-3.7 and b[2]+b[9]<6.1 for b in boxes)
        # The bottom rail stops at the landing legs. The bed stays solid
        # above the kingpin for the full length of the load.
        assert abs(boxes[5][2]+boxes[5][9]-2.65)<.002
        assert boxes[0][2]+boxes[0][9]>5.5
        raised=query_solids(uk,mode,phase=0)
        assert raised[0][3]<-.30 and raised[5]==boxes[5]
    else:
        assert boxes==query_solids(fallback,mode)
print("rear unsupported point (z=-6.5): UK",query(uk,0,-6.5),"stock",query(fallback,0,-6.5))
if sys.argv[2]=="candidate":
    assert measured==(1.160,.188,-1.082,-2.352,.526)
    for yaw in (0,.7,-.8):
        for origin in ((0,0,0),(-118,53.28,273)):
            assert query(uk,0,-6.5,yaw,origin)[0]==0
            valid,y=query(uk,0,1,yaw,origin)
            assert valid==1 and abs(y-origin[1]-1.555)<.002
            # Neither the headboard nor the floor is road surface under
            # the overhang. Reverse from clear of the tub to the coupled
            # Scania rear axle at 5.278 + (-2.40 - -2.00).
            for x in (-1.062, -.715, .715, 1.062):
                for z in (6., 5.58, 5.278, 4.878):
                    assert query(uk,x,z,yaw,origin)[0]==0, (x,z,yaw)
            # Swept rear corner of either a Scania or TT-64 in a turn.
            for offset in (1.20,1.831):
                for turn in (-.8,0,.8):
                    for x in (-1.15,1.15):
                        x1=x*cos(turn)-offset*sin(turn)
                        z1=5.278-offset*cos(turn)-x*sin(turn)
                        assert query(uk,x1,z1,yaw,origin)[0]==0
    assert query_solids(b"runtime-aggregate-tipper-0extra",2)==query_solids(fallback,2)
    print("PASS: exact UK model-fit calibration, transport solids, raised-bed rotation and off-body rejection.")
else:
    assert row==expected
    assert query(uk,0,-6.5)[0]==1
    print("REPRODUCED: stock kingpin/axles and invisible rear contact in the UK trailer.")
