"""Exercise the MAN hooklift's Equipment choice and signed stick input."""
from struct import pack

from man_drag_equipment_01410 import ENGAGE_TRUCK_HOOKLIFT, OFFER_FRAME, REQUEST_WORLD
from man_pto_01410 import HOOK_LINK, HOOK_OWNER, HOOK_PHASE, MAN_AXIS, MAN_BODY, MAN_POWER, MAN_TIP_INPUT, TARGET_HOOKLIFT
from pto_equipment_runtime_01410 import TICK_SITE
from verify_dealer_01410 import BASE, RAX, RBP, RDX, frame, run, world
from verify_man_pto_01410 import R13, XMM9, actor, body, captured_states, imports, rawbits, state, world_writes


def choose_hooklift(mounted, request=ENGAGE_TRUCK_HOOKLIFT, tip=0.0, *, linked=None, speed=0., powered_target=None):
    def window(cpu):
        cpu.mem_write(cpu.reg_read(RDX), pack("<I", 42))
        cpu.reg_write(RAX, 1)

    callbacks = {
        b"GetForegroundWindow": lambda cpu: cpu.reg_write(RAX, 1),
        b"GetWindowThreadProcessId": window,
        b"GetCurrentProcessId": lambda cpu: cpu.reg_write(RAX, 42),
        b"GroundworkHookliftPtoView": lambda _: None,
    }
    writes = world_writes(owned=mounted) + [
        (actor + 0x5e4, pack("<f", tip)),
        (state + REQUEST_WORLD, pack("<QQB", world, 3, request)),
    ]
    if linked:
        writes += world_writes(owned=True,body_id=linked) + captured_states(True,neutral=True) + [
            (state + MAN_BODY, bytes(8)),
            (state + MAN_POWER, bytes((1,TARGET_HOOKLIFT,1,1))),
            (actor + 0x5e4, bytes(4)), (actor+0x5b4,pack("<f",speed)),
            (state + HOOK_OWNER,pack("<Q",3)), (state+HOOK_PHASE,pack("<f",1.)),
            (state + HOOK_LINK,pack("<Q",body)), (body+0x232,bytes((4,))),
            (body+0x1e4,pack("<f",1.))]
    if powered_target is not None:
        writes += captured_states(True,neutral=True) + [
            (state+MAN_POWER,bytes((1,powered_target,1,1))),
            (state+HOOK_OWNER,pack("<Q",3)),(state+HOOK_LINK,pack("<Q",body))]
    calls = {}
    for index, (name, callback) in enumerate(callbacks.items()):
        address = frame + 0x1000 + 16 * index
        calls[address] = callback
        writes.append((imports[name], pack("<Q", address)))
    cpu, _ = run(TICK_SITE, [BASE + TICK_SITE + 7], {RBP: frame}, writes, calls, limit=50000)
    if linked:
        assert cpu.mem_read(state+MAN_POWER,3)==bytes((1,TARGET_HOOKLIFT,1))
        assert cpu.mem_read(state+0x10,1)==bytes((6,))
        return bytes(cpu.mem_read(state,0x188))
    if powered_target is not None:
        return bytes(cpu.mem_read(state,0x188))
    if not request:
        assert cpu.mem_read(state + 0x10, 2) == bytes((5, 0))
        assert cpu.mem_read(actor + 0x5e4, 4) == bytes(4)
        return
    assert cpu.mem_read(state + MAN_POWER, 2) == bytes((1, TARGET_HOOKLIFT))
    return bytes(cpu.mem_read(state, 0x120))


for target,action,destination in ((0,13,2),(2,12,0)):
    offered=choose_hooklift(True,request=0,powered_target=target)
    assert offered[0x10:0x12]==bytes((6,action)),offered[0x10:0x12]
    chosen=choose_hooklift(True,request=action,powered_target=target)
    assert chosen[MAN_POWER:MAN_POWER+3]==bytes((1,destination,0)),chosen[MAN_POWER:MAN_POWER+4]
print("Tipper and hooklift swap on the radial with a neutral reset.")
choose_hooklift(False, request=0, tip=.0625)
choose_hooklift(False, request=5, tip=.0625)
for mounted in (False, True):
    mode = choose_hooklift(mounted)
    assert bool(int.from_bytes(mode[MAN_BODY:MAN_BODY + 8], "little")) == mounted
    for stick in (-0.75, 0.75):
        writes = world_writes(owned=mounted) + [
            (actor + 0x5e4, pack("<f", 0.0)),
            (state, mode),
            (state + MAN_POWER + 2, b"\x01"),
            (state + OFFER_FRAME, bytes(8)),
            (frame + 0x5e70, pack("<4f", .25, .25, .25, stick)),
        ]
        cpu, _ = run(MAN_TIP_INPUT, [BASE + MAN_TIP_INPUT + 9],
                     {RBP: frame, R13: actor, XMM9: rawbits(.4)}, writes, limit=10000)
        assert cpu.mem_read(state + MAN_AXIS, 4) == pack("<f", -stick)
        assert cpu.mem_read(frame + 0x5e70, 24) == bytes(24)
    # A neutral stick delegates to the game's signed tipper raise/lower axis.
    for keyboard in (-1.0, 1.0):
        writes = world_writes(owned=mounted) + [
            (actor + 0x5e4, pack("<f", 0.0)),
            (state, mode),
            (state + MAN_POWER + 2, b"\x01"),
            (state + OFFER_FRAME, bytes(8)),
            (frame + 0x5e70, pack("<4f", .25, .25, .25, 0.0)),
        ]
        cpu, _ = run(MAN_TIP_INPUT, [BASE + MAN_TIP_INPUT + 9],
                     {RBP: frame, R13: actor, XMM9: rawbits(keyboard)}, writes, limit=10000)
        assert cpu.mem_read(state + MAN_AXIS, 4) == pack("<f", keyboard)
        assert cpu.mem_read(frame + 0x5e70, 24) == bytes(24)
print("The hooklift uses the signed stick or mapped tipper keys without also tipping.")


for linked in (b"runtime-man-hooklift-flatbed-0", b"runtime-man-hooklift-tipper-2"):
    mode = choose_hooklift(True, request=0, linked=linked, speed=-1.8)
    for speed, expected in ((-1.8,0.),(-.27,0.),(0.,1.)):
        writes = world_writes(owned=True,body_id=linked)+[
            (state,mode),(state+OFFER_FRAME,bytes(8)), (actor+0x5e4,bytes(4)),
            (actor+0x5b4,pack("<f",speed)), (body+0x232,bytes((5,))),
            (frame+0x5e70,pack("<4f",0.,0.,0.,-1.))]
        cpu,_ = run(MAN_TIP_INPUT,[BASE+MAN_TIP_INPUT+9],
                    {RBP:frame,R13:actor,XMM9:0},writes,limit=12000)
        assert cpu.mem_read(state+MAN_AXIS,4)==pack("<f",expected)
        assert cpu.mem_read(state+MAN_POWER,3)==bytes((1,TARGET_HOOKLIFT,1))
        mode = bytes(cpu.mem_read(state,0x188))
print("The attached flatbed and tipper keep PTO through a hitch impulse and resume held raise.")

# The game must see a rigid seat at the first low-loader solver dispatch.
from verify_dealer_01410 import RDI
for linked,owned,expected in ((True,True,2),(False,True,5),(True,False,5)):
    writes = world_writes(owned=owned,body_id=b"runtime-man-hooklift-flatbed-0") + [
        (state+HOOK_LINK,pack("<Q",body if linked else 0)), (state+HOOK_OWNER,pack("<Q",3)),
        (body+0x232,bytes((5,))), (body+0x1e4,pack("<f",.995))]
    cpu,_=run(0x73ed31e,[BASE+0x73ed325],{RBP:frame,RDI:body},writes,limit=500)
    assert cpu.mem_read(body+0x232,1)==bytes((expected,))
    assert cpu.mem_read(body+0x1e4,4)==pack("<f",0 if expected==2 else .995)
    if expected==2:
        assert cpu.mem_read(state+0x188,13)==pack("<QfB",body,.995,5)
print("Native solver sees a seated frame during the lift only on the linked body.")

# Stock vehicles retain their own cargo solver and HUD, even on a shared chassis.
from unicorn.x86_const import UC_X86_REG_RCX as RCX
for name,kind in ((b"runtime-spawn-0-man8",23),(b"runtime-spawn-1-man8",9),(b"stock",9)):
    writes=world_writes(actor_id=name)+[(state+0x1c4,pack("<f",3.)),(actor+0x5e8,pack("<f",3.))]
    cpu,_=run(0x728512a,[BASE+0x7285131],{RDX:actor+0x620,RCX:actor+0x620},writes,limit=250)
    assert cpu.reg_read(RCX)==kind and cpu.mem_read(actor+0x616,1)==bytes((9,))
print("Only the MAN skips rigid cargo collection.")
from unicorn.x86_const import UC_X86_REG_R12 as R12, UC_X86_REG_XMM0 as XMM0
for name,amount,capacity in ((b"runtime-spawn-0-man8",7.25,11.51),(b"runtime-spawn-1-man8",3.,22.)):
    writes=world_writes(actor_id=name)+[(state+0x1c4,pack("<f",7.25)),(frame+0xf50,pack("<f",3.)),
                                      (actor+0x5e8,pack("<f",0.))]
    cpu,_=run(0x4baf522,[BASE+0x4baf527],{R12:actor,RCX:BASE+0xa238908,RAX:9,RBP:frame,XMM0:rawbits(3.)},writes,limit=250)
    assert abs(cpu.reg_read(XMM0)-rawbits(amount/capacity))<=1
    assert cpu.mem_read(frame+0xf50,4)==pack("<f",amount)
    assert cpu.mem_read(actor+0x5e8,4)==pack("<f",0.)
print("MAN truck HUD formats volume and normalised load without creating a second bed.")
