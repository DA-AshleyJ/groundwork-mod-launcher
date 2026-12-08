"""Execute the integrated Equipment-to-PTO branch with checked call ABI."""
from struct import pack

from unicorn.x86_const import (
    UC_X86_REG_R13 as R13, UC_X86_REG_XMM0 as XMM0,
    UC_X86_REG_XMM2 as XMM2, UC_X86_REG_XMM9 as XMM9,
)

from man_drag_equipment_01410 import OFFER_PRIMARY, REQUEST_ACTION, REQUEST_WORLD
from man_pto_01410 import MAN_TIP_INPUT
from pto_equipment_runtime_01410 import PHASE_DLL, RADIAL_DLL, TICK_SITE, TRAILER_LAST, UK_AXIS, WORLDFRAME
from uk_tipper_dealer_01410 import UK_PREFIX
from verify_dealer_01410 import BASE, RAX, RBP, RCX, RDX, R9, fleet, frame, identifier, image, run, world

sections={s.Name.rstrip(b"\0"):s for s in image.sections}
phase=BASE+sections[b".ptodata"].VirtualAddress
state=BASE+sections[b".gdstate"].VirtualAddress+0x20
image.parse_data_directories(directories=[1])
dll=next(dll for dll in image.DIRECTORY_ENTRY_IMPORT if dll.dll==b"GroundworkPTO.dll")
imports={entry.name.decode():entry.address for entry in dll.imports}
phase_api=frame+0x1000
radial_api=frame+0x1010
float_integer = lambda value:int.from_bytes(pack("<f",value),"little")

def exercise(identity, owner, previous, request, expectation, *, blocked=False, journal=False,
             request_world=world, matching_driver=True):
    observed=[]
    def phase_step(cpu):
        assert cpu.reg_read(RDX)==phase+0x180
        assert cpu.reg_read(R9)==0
        snapshot=cpu.mem_read(phase+0x18c,8)
        driver=int.from_bytes(snapshot[:4],"little")
        if expectation is None:
            assert driver==0 and snapshot[4:]==bytes(4)
        else:
            assert driver!=0 and snapshot[:4]==snapshot[4:]
            assert cpu.reg_read(XMM0)==float_integer(.75)
            assert cpu.reg_read(XMM2)==float_integer(3.25)
            assert cpu.mem_read(phase+UK_AXIS,4)==pack("<f",.75 if matching_driver else 0)
        observed.append(("phase",driver!=0))
        cpu.reg_write(XMM0,float_integer(.625))
    def radial(cpu):
        action=cpu.reg_read(RCX)
        observed.append(("radial",action))
        cpu.reg_write(RAX,int(action==1))
    values=[
        (imports[PHASE_DLL],pack("<Q",phase_api)),(imports[RADIAL_DLL],pack("<Q",radial_api)),
        (frame+WORLDFRAME,pack("<Q",world)),(world+0x3178,pack("<Q",2)),
        (world+0x2e50,pack("<QQ",frame+0xe000,8)),(world+0x29f8,pack("<QQ",fleet,1)),
        (fleet,pack("<QQ",1,owner)),(fleet+0x230,b"\x01"),(fleet+0x1e4,pack("<f",.75)),
        (fleet+0x48,pack("<QQ",identifier,len(identity))),(identifier,identity),
        (phase+0x80,pack("<Q",world)),(phase+0xa8,pack("<f",3.25)),
        (phase+0x178,pack("<Q",fleet)),
        (phase+UK_AXIS,pack("<fQ",.75,frame+0xe000+2*0x620+int(not matching_driver))),
        (phase+0x3f0,bytes((blocked,journal))),
        (state+REQUEST_WORLD,pack("<QQB",request_world,3,request)),
        (state+TRAILER_LAST,pack("<Q",previous)),
    ]
    cpu,_=run(TICK_SITE,[BASE+TICK_SITE+7],{RBP:frame,RAX:777,XMM0:456},values,
              {phase_api:phase_step,radial_api:radial})
    assert cpu.reg_read(RAX)==777 and cpu.reg_read(XMM0)==456
    assert cpu.mem_read(state+REQUEST_ACTION,1)==b"\0"
    assert cpu.mem_read(phase+UK_AXIS+4,8)==bytes(8)
    if expectation is None:
        assert cpu.mem_read(state+OFFER_PRIMARY,1)==b"\0"
        assert observed==([("phase",False)] if previous else [])
        assert cpu.mem_read(fleet+0x1e4,4)==pack("<f",.75)
    else:
        assert observed==[("phase",True),("radial",expectation)]
        assert cpu.mem_read(state+OFFER_PRIMARY,1)==(b"\x06" if expectation==1 else b"\x05")
        assert cpu.mem_read(fleet+0x1e4,4)==pack("<f",.625)
        assert cpu.mem_read(phase+8,8)==pack("<Q",fleet)

valid=UK_PREFIX+b"58"
for axis in (.75,0,-.5):
    cpu,_=run(MAN_TIP_INPUT,[BASE+MAN_TIP_INPUT+9],
              {RBP:frame,R13:fleet,XMM9:float_integer(axis),XMM0:123})
    assert cpu.mem_read(phase+UK_AXIS,12)==pack("<fQ",axis,fleet)
    assert cpu.mem_read(frame+0x5e84,4)==pack("<f",axis)
    assert cpu.reg_read(XMM0)==123

exercise(valid,2,0,0,0)
exercise(valid,2,fleet,5,1)
exercise(valid,2,fleet,6,2)
exercise(valid,2,fleet,0,0,matching_driver=False)
exercise(valid,2,fleet,5,0,request_world=world+8)
exercise(valid,2,fleet+0x238,5,0)
exercise(valid,3,fleet,5,None)
exercise(valid,2,fleet,5,None,blocked=True)
exercise(valid,2,fleet,5,None,journal=True)
exercise(UK_PREFIX+b"58a",2,0,5,None)
exercise(b"man-hooklift-drag-0",2,0,5,None)
print("UK radial PTO publishes, applies and dismisses through the native phase call. Hitch, identity and stale-request gates pass.")
