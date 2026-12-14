"""Verify native truck and hitched drawbar PTO target isolation in Steam 0.1.4.10."""
from struct import pack

from unicorn.x86_const import UC_X86_REG_R10 as R10, UC_X86_REG_R13 as R13

from man_drag_equipment_01410 import (
    DISPATCH_SITE, MENU_POINTER, MENU_PRIMARY, NATIVE_DISMISS, OFFER_FRAME, OFFER_PRIMARY,
    REQUEST_ACTION, REQUEST_WORLD, SELECT_DRAWBAR_PTO, SELECT_TRUCK_PTO, offer_bytes,
)
from man_drawbar_01410 import (
    DRAWBAR_ID, DRAWBAR_PHASE, DRAWBAR_READY, DRAWBAR_READY_FRAME,
    DRAWBAR_READY_RECORD, DRAWBAR_READY_WORLD, LEGACY_ID,
)
from man_drag_equipment_01410 import REQUEST_MENU_HOOK_BODY_KEY
from man_pto_01410 import (
    HOOK_BODY_OFFER, HOOK_BODY_KEY, HOOK_BODY_REQUEST, HOOK_BODY_REQUEST_KEY,
    MAN_AXIS, MAN_AUTO_PARK_RELEASE, MAN_BODY, MAN_DRAG, MAN_PANEL, MAN_POWER, MAN_SWITCH_KEY,
    MAN_TARGET, MAN_TIP_INPUT, PROFILE_DRAWBAR, PROFILE_TIP_ONLY, SIMULATION_FRAME,
    TARGET_DRAWBAR, TARGET_TRUCK,
)
from pto_equipment_runtime_01410 import TICK_SITE
from verify_dealer_01410 import BASE, RAX, RBP, RCX, RDX, R8, R9, RSP, frame, identifier, image, run, world
from verify_man_pto_01410 import XMM9, actor, body, captured_states, phase, rawbits, state, world_writes

DRAG = body + 0x238
DRAG_ID_PTR = identifier + 0x400


def trailer(*, own=True, mode=2, ready=True, name=DRAWBAR_ID, progress=0.375, age=0):
    return [
        (world+0x2a00,pack("<Q",2)),
        (DRAG,pack("<QQ",1,2 if own else 1)),(DRAG+0x230,b"\x01"),
        (DRAG+0x232,bytes([mode])),
        (DRAG+0x48,pack("<QQ",DRAG_ID_PTR,len(name))),(DRAG_ID_PTR,name),
        (DRAG+0x1e4,pack("<f",progress)),
        (world+SIMULATION_FRAME,pack("<Q",113)),
        (state+OFFER_FRAME,pack("<Q",112)),
        (state+DRAWBAR_READY,bytes([ready])),
        (state+DRAWBAR_READY_WORLD,pack("<Q",world)),
        (state+DRAWBAR_READY_FRAME,pack("<Q",113-age)),
        (state+DRAWBAR_READY_RECORD,pack("<Q",DRAG)),
        (state+DRAWBAR_PHASE,pack("<f",progress)),
    ]


def simulate(*, latch=0, menu_key=123, latch_age=0, mounted=True, powered=False, target=TARGET_TRUCK, assigned=True,
             request=0, f7=False, held=False, focused=True, parked=True,
             own=True, ready=True, mode=2, name=DRAWBAR_ID, near=0.375, foreign=False, age=0):
    posts=[]
    key_checks=[]

    def flag(cpu, value):
        cpu.reg_write(RAX,value)

    def window(cpu):
        assert cpu.reg_read(RCX)==650
        cpu.mem_write(cpu.reg_read(RDX),pack("<I",381))
        flag(cpu,5)

    def key(cpu):
        assert cpu.reg_read(RCX)==0x76
        key_checks.append(True)
        flag(cpu,0x8000 if f7 else 0)

    def panel(cpu):
        assert cpu.reg_read(R9)==world
        assert cpu.mem_read(cpu.reg_read(RSP)+0x28,8)==pack("<Q",phase+0x180)
        posts.append(tuple(cpu.reg_read(reg)&0xffffffff for reg in (RCX,RDX,R8)))

    names={
        b"GroundworkHookliftPtoView":panel, b"GetForegroundWindow":lambda c: flag(c,650 if focused else 0),
        b"GetCurrentProcessId":lambda c: flag(c,381), b"GetWindowThreadProcessId":window,
        b"GetAsyncKeyState":key,
    }
    callbacks={}
    values=[]
    for imp in (i for dll in image.DIRECTORY_ENTRY_IMPORT for i in dll.imports if i.name in names):
        address=frame+0x1000+16*len(callbacks)
        callbacks[address]=names[imp.name]
        values.append((imp.address,pack("<Q",address)))
    assert len(callbacks)==len(names)
    values += world_writes(owned=mounted,park=parked)+trailer(
        own=own,ready=ready,mode=mode,name=name,progress=near,age=age,
    )
    if assigned:
        values += captured_states(powered,True,True) + [
            (state+MAN_DRAG,pack("<Q",DRAG)),
            (state+MAN_TARGET,bytes([target])),
            (state+MAN_PANEL,bytes([target+1 if powered else 0])),
            (state+MAN_SWITCH_KEY,bytes([held])),
            (state+MAN_AXIS,pack("<f",0.75 if powered else 0)),
        ]
        if not mounted:
            values.append((state+MAN_BODY,bytes(8)))
    values.append((state+REQUEST_WORLD,pack("<QQB",world,3+foreign,request)))
    if latch:
        values.extend([(state+HOOK_BODY_OFFER,bytes([latch])),
                       (state+HOOK_BODY_KEY,pack("<QQQ",123,113-latch_age,world)),
                       (state+REQUEST_MENU_HOOK_BODY_KEY,pack("<Q",menu_key))])
    cpu,_=run(TICK_SITE,[BASE+TICK_SITE+7],{RBP:frame},values,callbacks,limit=50000)
    if latch:
        accepted=cpu.mem_read(state+HOOK_BODY_REQUEST,1)[0]
        if accepted:
            assert bytes(cpu.mem_read(state+HOOK_BODY_REQUEST_KEY,8))==pack("<Q",123)
        return tuple(cpu.mem_read(state+OFFER_PRIMARY,2)),accepted
    return (
        tuple(cpu.mem_read(state+OFFER_PRIMARY,2)),
        tuple(cpu.mem_read(state+MAN_POWER,3)),
        posts, len(key_checks),
    )


assert simulate(request=5)==((6,SELECT_DRAWBAR_PTO),(1,0,0),[(PROFILE_TIP_ONLY|2,350,0)],1)
assert simulate(request=5,mounted=False,assigned=False)==((6,0),(1,1,0),[(PROFILE_DRAWBAR|2,625,0)],0)
assert simulate(request=SELECT_DRAWBAR_PTO,powered=True)==(
    (6,SELECT_TRUCK_PTO),(1,1,0),[(PROFILE_DRAWBAR|2,625,0)],1)
assert simulate(request=SELECT_TRUCK_PTO,powered=True,target=TARGET_DRAWBAR)==(
    (6,SELECT_DRAWBAR_PTO),(1,0,0),[(PROFILE_TIP_ONLY|2,350,0)],1)
assert simulate(request=6,powered=True,target=TARGET_DRAWBAR)==((5,0),(0,1,0),[(PROFILE_DRAWBAR,0,0)],1)
assert simulate(f7=True,powered=True)==((6,SELECT_TRUCK_PTO),(1,1,0),[(PROFILE_DRAWBAR|2,625,0)],1)
assert simulate(f7=True,held=True,powered=True)==(
    (6,SELECT_DRAWBAR_PTO),(1,0,1),[(PROFILE_TIP_ONLY|2,350,0xffffffff)],1)
assert simulate(f7=True)==((5,0),(0,0,1),[],1)
assert simulate(request=SELECT_DRAWBAR_PTO,powered=True,foreign=True)==(
    (6,SELECT_DRAWBAR_PTO),(1,0,1),[(PROFILE_TIP_ONLY|2,350,0xffffffff)],1)
assert simulate(f7=True,powered=True,focused=False)==((0,0),(0,0,0),[(PROFILE_TIP_ONLY,0,0)],0)
assert simulate(f7=True,powered=True,parked=False)==((0,0),(0,0,0),[(PROFILE_TIP_ONLY,0,0)],0)
for changed in (dict(ready=False),dict(own=False),dict(mode=0),
                dict(name=b"other-platform-trailer"),dict(age=1)):
    assert simulate(request=SELECT_DRAWBAR_PTO,powered=True,target=TARGET_DRAWBAR,**changed)==(
        (5,0),(0,0,0),[(PROFILE_DRAWBAR,0,0)],0)
assert simulate(request=5,mounted=False,assigned=False,name=LEGACY_ID)==(
    (6,0),(1,1,0),[(PROFILE_DRAWBAR|2,625,0)],0)
print("Real drawbar eligibility, radial and F7 switching, live travel, focus and lost-carrier abort verified")


for mounted,ready,own,mode,target,neutral,tip,stick,cmd,native_tip in (
    (True,True,True,2,TARGET_TRUCK,True,0,.7,-.7,-.7),
    (False,True,True,2,TARGET_DRAWBAR,True,0,.7,-.7,0),
    (False,True,True,2,TARGET_DRAWBAR,True,0,-.4,.4,0),
    (False,True,True,2,TARGET_DRAWBAR,False,0,.7,0,0),
    (False,True,True,2,TARGET_DRAWBAR,True,.6,0,.6,0),
    (False,True,True,2,TARGET_DRAWBAR,True,.6,-.5,.5,0),
    (False,True,True,2,TARGET_DRAWBAR,True,-.6,.5,-.5,0),
    (True,False,True,2,TARGET_DRAWBAR,True,.6,0,0,.6),
    (True,True,False,2,TARGET_DRAWBAR,True,.6,0,0,.6),
    (True,True,True,0,TARGET_DRAWBAR,True,.6,0,0,.6),
):
    values=world_writes(owned=mounted)+trailer(ready=ready,own=own,mode=mode)+captured_states(True,True,neutral)
    values+=[(state+MAN_TARGET,bytes([target])),(state+MAN_DRAG,pack("<Q",DRAG)),
             (frame+0x5e70,pack("<4f",.25,.25,0,stick))]
    cpu,_=run(MAN_TIP_INPUT,[BASE+MAN_TIP_INPUT+9],{RBP:frame,R13:actor,XMM9:rawbits(tip)},values)
    assert cpu.mem_read(state+MAN_AXIS,4)==pack("<f",cmd)
    assert cpu.mem_read(frame+0x5e84,4)==pack("<f",native_tip)
    assert cpu.reg_read(XMM9)==rawbits(tip)
for frames,expected in ((1,-0.5),(2,0)):
    values=world_writes()+trailer(age=frames)+captured_states(True,True,True)
    values += [(state+MAN_TARGET,bytes([TARGET_DRAWBAR])),(state+MAN_DRAG,pack("<Q",DRAG)),
               (frame+0x5e7c,pack("<f",.5))]
    cpu,_=run(MAN_TIP_INPUT,[BASE+MAN_TIP_INPUT+9],{RBP:frame,R13:actor},values)
    assert cpu.mem_read(state+MAN_AXIS,4)==pack("<f",expected)
print("Drawbar stick and native controls do not move the MAN tipper")

for progress,attached,name,blocked in (
    (0.375,True,DRAWBAR_ID,True),
    (1.0,True,LEGACY_ID,True),
    (0.0,True,DRAWBAR_ID,False),
    (0.375,False,DRAWBAR_ID,False),
    (0.375,True,b"other-platform-trailer",False),
):
    values = world_writes()+trailer(own=attached,name=name,progress=progress,ready=False)
    values += captured_states(False,False,False)
    drive_input = pack("<4f",.45,.12,0,.3)
    cpu,_=run(MAN_TIP_INPUT,[BASE+MAN_TIP_INPUT+9],{RBP:frame,R13:actor,XMM9:rawbits(0.4)},
              values+[(frame+0x5e70,drive_input)])
    assert cpu.mem_read(frame+0x5e70,16)==(bytes(16) if blocked else drive_input)
    assert cpu.mem_read(frame+0x5e84,4)==pack("<f",.4)
    following=BASE+(0x745D8CE if blocked else MAN_AUTO_PARK_RELEASE+7)
    cpu,_=run(MAN_AUTO_PARK_RELEASE,[following],{RBP:frame,RAX:actor},values)
    assert cpu.mem_read(actor+0x607,1)==bytes([blocked])
print("A lowered attached drawbar prevents driving with PTO off until the deck seats")


menu=identifier
menu_data=bytearray(0x24)
menu_data[0x14]=1
for action,text in ((SELECT_DRAWBAR_PTO,b"CONTROL DRAWBAR"),(SELECT_TRUCK_PTO,b"TIPPER PTO")):
    values=[(frame+0x2b30,pack("<Q",world)),(world+0x3178,pack("<Q",2)),
            (world+0x2e58,pack("<Q",3)),(state,offer_bytes(world,2,6,action)),(menu,menu_data)]
    for site,reg,resume in ((0x4925ED1,R8,0x4925ED8),(0x492AF43,R13,0x492AF48)):
        cpu,_=run(site,[BASE+resume],{RBP:frame,RCX:frame+0x100,RAX:45,reg:menu},values)
        assert cpu.mem_read(state+MENU_PRIMARY,2)==bytes([6,action])
    snapshot=values+[(state+MENU_POINTER,pack("<Q",menu)),(state+MENU_PRIMARY,bytes([6,action]))]
    cpu,_=run(0x3E5A90A,[BASE+0x3E5A917],{RBP:frame,R10:menu},snapshot)
    assert image.get_data(cpu.reg_read(RAX)-BASE,len(text))==text
    cpu,_=run(DISPATCH_SITE,[BASE+NATIVE_DISMISS],{RBP:frame,RCX:menu},
              snapshot+[(menu+0x16,b"\x01\x00\x01\x01")])
    assert cpu.mem_read(state+REQUEST_ACTION,1)==bytes([action])
print("Both target captions and outcomes use the native keyboard and controller Equipment dial")

for action in (3,4):
    opts=dict(powered=True,target=TARGET_DRAWBAR,latch=action,near=1.)
    assert simulate(**opts)==((6,action),0)
    assert simulate(**opts,request=action)==((6,action),action)
    for invalid in (dict(menu_key=111),dict(foreign=True),dict(focused=False),dict(parked=False),
                    dict(latch_age=2),dict(target=TARGET_TRUCK),dict(powered=False)):
        assert simulate(**(opts|invalid),request=action)[1]==0
print("Drawbar dial requires the exact body, circuit, frame, owner, focus and brake.")
