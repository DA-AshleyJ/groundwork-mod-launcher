"""Verify a shared, exact drawbar calibration across native poses and render rows."""
from struct import pack, unpack

from unicorn.x86_const import UC_X86_REG_R15 as R15, UC_X86_REG_RSI as RSI

from drawbar_calibration_01410 import CALIBRATION, STOCK_ROW
from man_drawbar_01410 import DRAWBAR_ID, LEGACY_ID
from verify_dealer_01410 import BASE, R14, R8, RAX, RBP, RDI, fleet, identifier, image, run

stock=image.get_data(STOCK_ROW,0x94)
authored=bytearray(stock)
for offset,value in CALIBRATION.items():
    authored[offset:offset+4]=pack("<f",value)

for site,end,registers,destination in (
    (0x791242D,0x7912438,{RBP:fleet,RAX:1},RAX),
    (0x7914B57,0x7914B62,{RSI:fleet,R8:1},RDI),
    (0x3AF8458,0x3AF8463,{R15:fleet,R14:1},RSI),
):
    for name,expected in ((DRAWBAR_ID,authored),(LEGACY_ID,authored),
                          (b"z"*len(DRAWBAR_ID),stock),(b"z"*len(LEGACY_ID),stock)):
        cpu,_=run(site,[BASE+end],registers,[
            (fleet+0x230,b"\x01"),(fleet+0x48,pack("<QQ",identifier,len(name))),
            (identifier,name),
        ])
        assert image.get_data(cpu.reg_read(destination)-BASE,0x94)==expected
print("Native hitch, tow solver and renderer select the exact authored eye and axle calibration")
