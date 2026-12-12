"""Exercise native Scania overlap solids, world pin pose and trailer tyre sweeps."""
from math import cos, sin
from struct import pack, unpack
from unicorn.x86_const import UC_X86_REG_XMM0 as X0
from verify_dealer_01410 import (
    BASE, RAX, RCX, RDX, R8, R9, frame, identifier, order, returned, run, scratch, stack,
)


def trig(function):
    def call(cpu):
        angle = unpack("<f", pack("<I", cpu.reg_read(X0) & 0xffffffff))[0]
        cpu.reg_write(X0, int.from_bytes(pack("<f",function(angle)), "little"))
    return call


math_calls = {BASE+0x94748b0:trig(sin), BASE+0x94748da:trig(cos)}
scania = b"runtime-spawn-15-scania-xt-6x4"
trailer = b"runtime-aggregate-tipper-0"


def machine(name):
    return [(order+8,pack("<QQ",identifier,len(name))), (identifier,name),
            (order+0x616,bytes([18]))]


def solids(name):
    def allocate(cpu):
        assert cpu.reg_read(R8) == 22*60
        cpu.reg_write(RAX,scratch+0x16000)
    cpu,_ = run(0x77d98f0,[returned],{RCX:frame,RDX:order,R8:1},machine(name),
                calls={**math_calls, BASE+0x8f5acc0:allocate},limit=40000)
    capacity,address,count = unpack("<3Q",cpu.mem_read(frame,24))
    assert capacity == count == 22
    return [unpack("<10f",cpu.mem_read(address+i*60+16,40)) for i in range(count)]


def sweep(name,site,xyz,attached):
    writes = [
        (order+0x48,pack("<QQ",identifier,len(name))), (identifier,name),
        (order+0x230,bytes([1])), (order+0x178,pack("<4f",0,0,0,1)),
        (order,pack("<QQ",attached,15)), (order+0x1e4,pack("<f",1)),
        (frame+80,pack("<3f",*xyz)), (frame+100,pack("<3f",1,0,0)),
    ]
    for i,value in enumerate((.19,.55225,.72)):
        writes.append((stack+0x20+8*i,pack("<f",value)))
    cpu,_ = run(site,[BASE+site+5],{RCX:frame,RDX:order,R8:frame+80,R9:frame+100},
                writes,limit=4000)
    return unpack("<I7f",cpu.mem_read(frame,32))


# The native coupling solver builds a separate, more detailed model than
# the three corner support boxes used on the ground.
fitted = solids(scania)
stock = solids(b"tt-64")
assert stock == solids(b"runtime-spawn-x-scania-xt-6x4")
assert min(b[2]-b[9] for b in stock) < -5.10
assert abs(min(b[2]-b[9] for b in fitted)+3.2) < .001
assert abs(max(b[1]+b[8] for b in fitted)-3.853) < .001


# Above the fifth wheel there is a single stack behind the cab.
def contains(point):
    return any(all(abs(point[i]-box[i]) <= box[7+i] for i in range(3)) for box in fitted)


for p in ((-.914, 3.522, .730), (-.910, 2.750, .748)):
    assert contains(p)
    assert not contains((-p[0], *p[1:]))
assert not contains((1.030, 2.100, .650))

# With a straight hitch the landing frame ends at -4.628 in tractor space.
assert all(b[2]-b[9] > -7.278+2.65 for b in fitted)
assert all(b[1]+b[8] < 1.34 for b in fitted if b[2]-b[9] < -1.55)

# Replay the saved pitched tractor pose. The measured, rotated trailer
# kingpin must still coincide with the world plate to millimetre accuracy.
record = machine(scania)+[(order+0x594,pack("<6f",-231.786346,.992663,120.742775,
                                           -2.886621,-.371227,.132492))]
cpu,_ = run(0x7918250,[returned],{RCX:frame,RDX:order,R8:1},record,calls=math_calls)
plate = unpack("<3f",cpu.mem_read(frame,12))
assert all(abs(a-b)<.001 for a,b in zip(plate,(-231.266507,2.955961,122.035374))),plate

# The 3D sweep bypasses the flat X/Z query. It would otherwise expose a
# stock raised drive-on platform even after the UK surface was corrected.
for site in (0x737508c,0x7375167):
    for point in ((.715,1.85,4.878),(-1.062,1.45,-4.0)):
        expected = sweep(b"runtime-platform-trailer-0",site,point,1)
        assert expected[0] == 1 and expected[2] > .92
        assert sweep(trailer+b"x",site,point,1) == expected
        for attached in (0,1):
            assert sweep(trailer,site,point,attached)[0] == 0
            assert sweep(b"runtime-aggregate-tipper-12",site,point,attached)[0] == 0
for site in (0x741f9e5,0x791a5f1):
    assert sweep(trailer,site,(.715,1.85,4.878),1)[0] == 1
print("Scania articulated solids, tilted pin alignment and UK wheel clearance passed.")
