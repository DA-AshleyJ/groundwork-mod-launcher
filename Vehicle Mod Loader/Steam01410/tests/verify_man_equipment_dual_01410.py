"""Verify the MAN Equipment dial runs PTO and hitch as independent selections."""
from struct import pack
from unicorn.x86_const import UC_X86_REG_R10 as R10, UC_X86_REG_R13 as R13

from man_drag_equipment_01410 import (
    DISPATCH_SITE, MENU_IDENTITY, MENU_POINTER, MENU_PRIMARY, NATIVE_DISMISS,
    OFFER_FRAME, OFFER_IDENTITY, REQUEST_ACTION, REQUEST_WORLD, offer_bytes,
)
from verify_dealer_01410 import BASE, RAX, RBP, RCX, R8, fleet, frame, identifier, image, run, world

parts={s.Name.rstrip(b"\0"):s for s in image.sections}
state=BASE+parts[b".gdstate"].VirtualAddress+0x20
menu=identifier
native=bytearray(0x24)
native[0x14]=1
valid=[
    (frame+0x2b30,pack("<Q",world)),
    (world+0x3178,pack("<Q",2)),(world+0x2e58,pack("<Q",3)),
    (state,offer_bytes(world,2,5,2)),(menu,native),
]
for site,reg,resume in ((0x4925ED1,R8,0x4925ED8),(0x492AF43,R13,0x492AF48)):
    cpu,_=run(site,[BASE+resume],{RBP:frame,RCX:frame+0x100,RAX:45,reg:menu},valid)
    assert cpu.mem_read(state+MENU_PRIMARY,2)==b"\x05\x02"
    assert cpu.mem_read(menu+0x16,4)==b"\x01\0\x01\0"

for secondary,action in [(True,2),(False,5)]:
    selection=b"\x01\0\x01\x01" if secondary else b"\x01\x01\x01\0"
    values=valid+[(menu+0x16,selection),(state+MENU_POINTER,pack("<Q",menu)),
                  (state+MENU_PRIMARY,b"\x05\x02")]
    cpu,_=run(DISPATCH_SITE,[BASE+NATIVE_DISMISS],{RBP:frame,RCX:menu},values)
    assert cpu.mem_read(state+REQUEST_ACTION,1)==bytes((action,))
for site,resume,text in ((0x3E5A90A,0x3E5A917,b"UNHITCH DRAWBAR"),
                         (0x3E5A941,0x3E5A94E,b"ENGAGE PTO")):
    values=valid+[(state+MENU_POINTER,pack("<Q",menu)),(state+MENU_PRIMARY,b"\x05\x02")]
    cpu,_=run(site,[BASE+resume],{RBP:frame,R10:menu},values)
    assert image.get_data(cpu.reg_read(RAX)-BASE,len(text))==text
print("MAN Equipment keeps separate PTO and hitch options and publishes the chosen native request")


# The renderer and simulation use separate world buffers.
snapshot = world + 0x4000
machine = fleet + 0xc40
name = b"runtime-spawn-0-man8"
fingerprint = 0x811c9d09
for byte in name:
    fingerprint = ((fingerprint ^ byte) * 0x01000193) & 0xffffffff
fingerprint |= 1 << 32
different_world = [
    (frame+0x2b30,pack("<Q",snapshot)),
    (snapshot+0x3178,pack("<Q",2)),(snapshot+0x2e50,pack("<QQ",fleet,3)),
    (snapshot+0x3168,pack("<Q",99)),(machine+0x616,b"\x09"),
    (machine+8,pack("<QQ",identifier+0x200,len(name))),(identifier+0x200,name),
    (state,offer_bytes(world,2,5,2)),
    (state+OFFER_IDENTITY,pack("<QQ",fingerprint,100)),
    (state+MENU_IDENTITY,pack("<Q",fingerprint)),(menu,native),
]
cpu,_=run(0x4925ED1,[BASE+0x4925ED8],{RBP:frame,RCX:frame+0x100,RAX:45,R8:menu},different_world)
assert cpu.mem_read(menu+0x16,4)==b"\x01\0\x01\0"
for extra, accepted in (([],True), ([(identifier+0x200,b"x")],False),
                        ([(snapshot+0x3168,pack("<Q",93))],False)):
    values=different_world+[(menu+0x16,b"\x01\x01\x01\0"),
                           (state+MENU_POINTER,pack("<Q",menu)),(state+MENU_PRIMARY,b"\x05\x02")]+extra
    cpu,_=run(DISPATCH_SITE,[BASE+NATIVE_DISMISS],{RBP:frame,RCX:menu},values)
    assert cpu.mem_read(state+REQUEST_ACTION,1)==bytes([5 if accepted else 0])
    if accepted:
        assert cpu.mem_read(state+REQUEST_WORLD,8)==pack("<Q",world)
print("The Equipment dial matches a distinct rendering snapshot and rejects stale or different vehicles")
