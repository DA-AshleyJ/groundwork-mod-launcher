"""Check solid tyre selection against the same axle table used on the ground."""
from struct import pack, unpack
from verify_dealer_01410 import BASE, RCX, RDI, RDX, R8, identifier, order, run, image
from unicorn.x86_const import UC_X86_REG_R15 as R15

for site, record, target in ((0x7984681,RCX,R8),(0x7985087,RDI,R15)):
    for identity,kind,expected in (
        (b"runtime-spawn-11-scania-xt-6x4",18,(2.10,-1.05,-2.40)),
        (b"runtime-spawn-0-scania-xt-6x4",18,(2.10,-1.05,-2.40)),
        (b"tt-64",18,(2.684,-2.860,-4.196)),
        (b"runtime-spawn-x-scania-xt-6x4",18,(2.684,-2.860,-4.196)),
        (b"runtime-spawn-11-scania-xt-6x4",9,(2.684,-2.860,-4.196)),
    ):
        cpu,_=run(site,[BASE+site+7],{record:order,RDX:7},[
            (order+8,pack("<QQ",identifier,len(identity))),(identifier,identity),
            (order+0x616,bytes((kind,))),
        ])
        table=cpu.reg_read(target)
        tyres=[unpack("<IIffII",image.get_data(table-BASE+i*24,24)) for i in range(10)]
        for axle,unused,x,z,flags,material in tyres:
            assert abs(z-expected[axle])<1e-5,(hex(site),identity,axle,z)
        assert cpu.reg_read(record)==order and cpu.reg_read(RDX)==7

print("Both solid tyre paths match the Scania front and tandem axles; stock and unrelated records retained.")
