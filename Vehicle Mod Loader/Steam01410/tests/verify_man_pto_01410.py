"""Verify the real MAN input and Equipment publisher without desktop access."""
from struct import pack

from unicorn.x86_const import (
    UC_X86_REG_R13 as R13, UC_X86_REG_RSP as RSP, UC_X86_REG_XMM9 as XMM9,
)

from man_drag_equipment_01410 import OFFER_PRIMARY, REQUEST_WORLD
from man_pto_01410 import (
    MAN_ACTOR, MAN_AXIS, MAN_AUTO_PARK_RELEASE, MAN_BODY, MAN_FOCUS, MAN_ID,
    MAN_NEUTRAL, MAN_OWNER, MAN_PANEL, MAN_POWER, MAN_TIP_INPUT, MAN_WORLD,
    PROFILE_TIP_ONLY, TIPPER_ID, WORLD_FRAME,
)
from man_tipper_visual_01410 import MAN_MODEL_NODE, STOCK_HOIST, STOCK_HOIST_SITE
from pto_equipment_runtime_01410 import TICK_SITE, WORLDFRAME
from verify_dealer_01410 import BASE, RAX, RBP, RCX, RDX, R8, R9, fleet, frame, identifier, image, run, world

sections={s.Name.rstrip(b"\0"):s for s in image.sections}
state=BASE+sections[b".gdstate"].VirtualAddress+0x20
phase=BASE+sections[b".ptodata"].VirtualAddress
actor=fleet+0x1800
body=fleet
name_ptr=identifier
body_id_ptr=identifier+0x200
pid=1433
image.parse_data_directories(directories=[1])
wanted=(b"GroundworkHookliftPtoView",b"GetForegroundWindow",b"GetCurrentProcessId",b"GetWindowThreadProcessId")
imports={sym.name:sym.address for dll in image.DIRECTORY_ENTRY_IMPORT for sym in dll.imports if sym.name in wanted}
rawbits=lambda value:int.from_bytes(pack("<f",value),"little")

def world_writes(*,park=True,owned=True,body_id=TIPPER_ID,actor_id=MAN_ID):
    return [
        (frame+WORLD_FRAME,pack("<Q",world)),(frame+WORLDFRAME,pack("<Q",world)),
        (world+0x3178,pack("<Q",2)),(world+0x2e50,pack("<QQ",actor-2*0x620,3)),
        (world+0x29f8,pack("<QQ",body,1)),(actor+0x616,b"\x09"),
        (actor+0x607,bytes((park,))),(actor+0x5e4,pack("<f",.35)),
        (actor+8,pack("<QQ",name_ptr,len(actor_id))),(name_ptr,actor_id),
        (body,pack("<QQ",1 if owned else 0,2)),(body+0x230,b"\0"),
        (body+0x232,b"\x02"),(body+0x48,pack("<QQ",body_id_ptr,len(body_id))),
        (body_id_ptr,body_id),
    ]

def captured_states(power,focus=True,neutral=False):
    return [
        (state+MAN_WORLD,pack("<QQQ",world,actor,body)),(state+MAN_OWNER,pack("<Q",3)),
        (state+MAN_POWER,bytes((power,0,neutral,focus))),
    ]

def verify_tick():
    for request,prior,parked,focused,owned,foreign,expected in (
        (0,False,True,True,True,False,(5,0,[])),
        (5,False,True,True,True,False,(6,1,[(PROFILE_TIP_ONLY|2,350,0)])),
        (6,True,True,True,True,False,(5,0,[(PROFILE_TIP_ONLY,0,0)])),
        (5,False,True,False,True,False,(0,0,[])),
        (0,False,False,True,True,False,(5,0,[])),
        (5,False,False,True,True,False,(6,1,[(PROFILE_TIP_ONLY|2,350,0)])),
        (5,False,True,True,False,False,(6,1,[(0x402,0,0)])),
        (5,False,True,True,True,True,(5,0,[])),
    ):
        observed=[]
        def front(cpu): cpu.reg_write(RAX,int(focused)*777)
        def window(cpu):
            assert cpu.reg_read(RCX)==777
            cpu.mem_write(cpu.reg_read(RDX),pack("<I",pid))
            cpu.reg_write(RAX,5)
        def process(cpu): cpu.reg_write(RAX,pid)
        def panel(cpu):
            assert cpu.reg_read(R9)==world
            assert cpu.mem_read(cpu.reg_read(RSP)+0x28,8)==pack("<Q",phase+0x180)
            observed.append(tuple(cpu.reg_read(reg)&0xffffffff for reg in (RCX,RDX,R8)))
        funcs=(panel,front,process,window)
        calls={}
        slots=[]
        for i,(name,func) in enumerate(zip(wanted,funcs,strict=True)):
            cb=frame+0x1000+16*i
            calls[cb]=func
            slots.append((imports[name],pack("<Q",cb)))
        values=slots+world_writes(park=parked,owned=owned)+captured_states(prior)
        values += [
            (state+MAN_PANEL,bytes((prior,))),
            (state+REQUEST_WORLD,pack("<QQB",world,3+foreign,request)),
        ]
        cpu,_=run(TICK_SITE,[BASE+TICK_SITE+7],{RBP:frame},values,calls,limit=30000)
        got=(cpu.mem_read(state+OFFER_PRIMARY,1)[0],cpu.mem_read(state+MAN_POWER,1)[0],observed)
        assert got==expected,(request,prior,expected,got)
        if not parked and got[1]:
            assert cpu.mem_read(actor+0x607,1)==b"\x01"
    print("Equipment offers PTO while stationary, sets the brake on engagement and checks ownership and focus")

def verify_input():
    for power,park,focus,neutral,tip,steer,owned,expected_axis,expected_tip,restored in (
        (False,True,True,True,0,.75,True,0,0,True),
        (True,True,True,False,0,.75,True,0,0,False),
        (True,True,True,True,0,.75,True,-.75,-.75,False),
        (True,True,True,True,0,-.6,True,.6,.6,False),
        (True,True,True,True,.55,0,True,.55,.55,False),
        (True,True,True,True,.55,.75,True,-.75,-.75,False),
        (True,True,True,True,.55,-.6,True,.6,.6,False),
        (True,False,True,True,.55,.75,True,0,.55,True),
        (True,True,False,True,.55,.75,True,0,.55,True),
        (True,True,True,True,.55,.75,False,0,.55,True),
    ):
        values=world_writes(park=park,owned=owned)+captured_states(power,focus,neutral)+[
            (frame+0x5e70,pack("<4f",.25,.25,.25,steer)),
        ]
        cpu,_=run(MAN_TIP_INPUT,[BASE+MAN_TIP_INPUT+9],{RBP:frame,R13:actor,XMM9:rawbits(tip)},values)
        assert cpu.mem_read(frame+0x5e84,4)==pack("<f",expected_tip)
        assert cpu.mem_read(state+MAN_AXIS,4)==pack("<f",expected_axis)
        assert cpu.mem_read(frame+0x5e70,16)==(pack("<4f",.25,.25,.25,steer) if restored else bytes(16))
        assert cpu.reg_read(XMM9)==rawbits(tip)
    for power,focus,selected in ((True,True,True),(False,True,True),(True,False,True),(True,True,False)):
        blocks=power and focus and selected
        rax=actor if selected else body
        site=BASE+(0x745D8CE if blocks else MAN_AUTO_PARK_RELEASE+7)
        values=world_writes()+captured_states(power,focus)+[(rax+0x607,b"\x01")]
        cpu,_=run(MAN_AUTO_PARK_RELEASE,[site],{RBP:frame,RAX:rax},values)
        assert bool(cpu.mem_read(rax+0x607,1)[0])==blocks
    print("MAN PTO captures live analogue steering or native tip input, then restores stock drive and focus behaviour")

def verify_hoist_scope():
    root = identifier + 0x800
    leaf = identifier + 0xa00
    marker = MAN_MODEL_NODE[:-1]
    for keys, depth, suppressed in (
        ((marker,), 0, True),
        ((b"tipper",), 1, True),
        ((b"body", b"tipper"), 0, False),
        ((marker + b"Extra",), 0, False),
        ((marker[:-1],), 0, False),
    ):
        values = [(frame + 0x9c0, pack("<Q", root)), (frame + 0x970, pack("<Q", depth)),
                  (root + 0x16a, pack("<H", len(keys))), (root + 0x170, pack("<Q", leaf)),
                  (leaf + 0x16a, pack("<H", 1)), (leaf + 0x10, pack("<QQ", identifier, len(marker))),
                  (identifier, marker)]
        for index, name in enumerate(keys):
            address = identifier + 0x100 + index*0x30
            values += [(root + 0x10 + index*0x18, pack("<QQ", address, len(name))), (address, name)]
        expected = BASE + (STOCK_HOIST_SITE + 5 if suppressed else STOCK_HOIST)
        _, stop = run(STOCK_HOIST_SITE, [BASE+STOCK_HOIST, BASE+STOCK_HOIST_SITE+5],
                      {RBP:frame}, values)
        assert stop == expected, keys
    print("Only the MAN render model skips the stock front hoist")


if __name__ == "__main__":
    verify_tick()
    verify_input()
    verify_hoist_scope()
