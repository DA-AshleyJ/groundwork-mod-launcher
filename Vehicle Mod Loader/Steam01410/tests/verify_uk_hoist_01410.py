"""Check the fitted UK tipper GLB against the installed 0.1.4.10 renderer."""
import json
from math import dist
from pathlib import Path
from struct import pack, unpack_from
import sys

import pefile
from unicorn import x86_const as x
from verify_uk_cargo_01410 import Bed


def apply(pose, point):
    x, y, z, w, a, b, c = pose
    i, j, k = point
    u, v, t = 2*(y*k-z*j), 2*(z*i-x*k), 2*(x*j-y*i)
    return (a+i+w*u+y*t-z*v, b+j+w*v+z*u-x*t, c+k+w*t+x*v-y*u)


def render(bed, name, bind):
    # Include the mixed-fleet dispatch and the native ECS transform write.
    cpu, stack = bed.u, 0x2f0000
    cpu.mem_write(stack+0x500, name.encode("ascii"))
    cpu.mem_write(stack+0x580, pack("<10f",*bind,1,1,1))
    cpu.mem_write(stack+0x600, bytes(48))
    for off, value in ((0x60,stack+0x500),(0x68,stack+0x600),(0xc8,stack+0x580),
                       (0xd8,len(name)),(0xf0,stack+0x800)):
        cpu.mem_write(stack+off,pack("<Q",value))
    cpu.mem_write(stack+0x80,pack("<2f",*bind[4:6]))
    cpu.mem_write(stack+0xa0,pack("<f",bind[6]))
    cpu.mem_write(stack+0x240,pack("<2f",1,1))
    cpu.mem_write(stack+0x140,pack("<f",1))
    cpu.reg_write(x.UC_X86_REG_RSP,stack)
    cpu.reg_write(x.UC_X86_REG_RSI,bed.trailer)
    cpu.reg_write(x.UC_X86_REG_XMM12,int.from_bytes(pack("<4f",*bind[:4]),"little"))
    cpu.emu_start(0x3ae148a,0x3ae0cd2,count=5000)
    assert cpu.reg_read(x.UC_X86_REG_RIP) == 0x3ae0cd2
    return unpack_from("<7f",cpu.mem_read(stack+0x600,28))


def run(path):
    pe = pefile.PE(str(path),fast_load=True)
    data = pe.__data__
    marker = data.find(b"Platform_Trailer_Ramp_7")
    start = data.rfind(b"glTF\x02\0\0\0",0,marker)
    assert marker >= 0 and start >= 0
    size, = unpack_from("<I",data,start+12)
    doc = json.loads(data[start+20:start+20+size])
    nodes = doc["nodes"]
    names = {n.get("name"):i for i,n in enumerate(nodes)}
    parents = {child:i for i,n in enumerate(nodes) for child in n.get("children",[])}
    bind = [tuple(n.get("rotation",(0,0,0,1)))+tuple(n.get("translation",(0,0,0)))
            for n in nodes]
    poses = bind.copy()
    bed = Bed(pe)
    prefix = "Platform_Trailer_Ramp_"

    def point(name,p=(0,0,0)):
        index = names[name]
        while index is not None:
            p = apply(poses[index],p)
            index = parents.get(index)
        return p

    def bounds(name):
        mesh = doc["meshes"][nodes[names[name]]["mesh"]]
        return doc["accessors"][mesh["primitives"][0]["attributes"]["POSITION"]]

    # Both pivots belong to the fixed frame. The coupling pin's mesh centre
    # sits 4 mm below its actual attachment node.
    assert dist(point("Platform_Trailer_Kingpin"),(0,1.16,5.278)) < .0001
    assert dist(point("Fifth wheel coupling pin"),(0,1.16,5.278)) < .005
    lower = point("Lower ram mounting cross pin")
    hinge = point("Tipping hinge pin")[1:]
    assert dist(hinge,(1.358,-3.352)) < .0001
    prior_length = 0
    for step in range(41):
        bed.u.mem_write(bed.trailer+0x1e4,pack("<f",1-step/40))
        for suffix in "LR0123456":
            name = prefix+suffix
            poses[names[name]] = render(bed,name,bind[names[name]])
        assert dist(point("Body hinge eye")[1:],hinge) < .0001
        assert dist(point(prefix+"R")[1:],point("Tailgate top hinge barrel")[1:]) < .0001
        upper = point("Upper ram mounting cross pin")
        length = dist(lower,upper)
        assert length > prior_length
        prior_length = length
        if step == 0:
            assert abs(length-1.57191) < .0001
        if step == 40:
            assert 9.29 < length < 9.30
        for stage in range(7):
            name = prefix+str(stage)
            mesh = bounds(name)
            bottom,top = [point(name,(0,mesh[key][1],0)) for key in ("min","max")]
            for endpoint in (bottom,top):
                fraction = dist(lower,endpoint)/length
                target = [a+(b-a)*fraction for a,b in zip(lower,upper)]
                assert dist(endpoint,target) < .0001
            if stage:
                assert dist(lower,bottom)+.15 < previous_top
            else:
                assert dist(lower,bottom) < bounds("Lower ram mounting cross pin")["max"][0]
            previous_top = dist(lower,top)
        assert dist(top,upper) < .0001
    print("UK hoist, seven nested stages, pivot, gate and coupling passed at 41 positions.")


if __name__ == "__main__":
    run(Path(sys.argv[1]))
