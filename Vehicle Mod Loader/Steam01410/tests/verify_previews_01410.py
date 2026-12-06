"""Verify custom preview routing keeps stable stock rows and private images."""
from struct import pack

from unicorn.x86_const import UC_X86_REG_R10 as R10

from verify_dealer_01410 import BASE, RAX, RBX, RCX, RDI, RDX, RBP, R9, frame, identifier, image, run, returned

for category,kind,row,slug in ((0,2,40,b"gwm00"),(0,28,41,b"gwm01"),(2,0xfe,42,b"gwm02")):
    cpu,_=run(0x4c57a38,[BASE+0x4c57b1c],{RDI:category,RBX:kind})
    assert cpu.reg_read(RAX)==row
    cpu,_=run(0x4c80b40,[returned],{RCX:category,RDX:kind})
    assert image.get_data(cpu.reg_read(RAX)-BASE,cpu.reg_read(RDX))==slug
for category,kind in ((0,9),(0,15),(2,0),(0,0xfe),(2,2)):
    run(0x4c80b40,[BASE+0x4c80b47],{RCX:category,RDX:kind})
for kind,row in ((0xfe,42),(0,22)):
    for site,expected,reg,writes in (
        (0x4c920db,0x4c92100,RDX,[(frame+0x798,bytes((kind,)))]),
        (0x3ea18b0,0x3ea1903,R9,[(identifier+1,bytes((kind,)))]),
        (0x3ea18cb,0x3ea1951,R9,[(frame+0x38,pack("<Q",identifier)),(identifier+0x227,bytes((kind,)))]),
    ):
        cpu,_=run(site,[BASE+expected],{RBP:frame,R9:identifier},writes)
        assert cpu.reg_read(reg)==row
print("MAN, Volvo and UK dealer preview keys and late trailer texture rows pass")
