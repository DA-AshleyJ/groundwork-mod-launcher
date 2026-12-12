"""Verify the MAN's normal empty-arm transport through the native input hook."""
from struct import pack
import sys

from man_drag_equipment_01410 import OFFER_FRAME
from man_pto_01410 import (
    HOOK_OWNER, HOOK_PHASE, MAN_AUTO_PARK_RELEASE, MAN_BODY, MAN_DRAG,
    MAN_ID, MAN_WORLD, MAN_POWER, MAN_TIP_INPUT, TARGET_HOOKLIFT,
)
from verify_dealer_01410 import BASE, RAX, RBP, frame, identifier, run, world
from verify_man_pto_01410 import R13, XMM9, actor, body, captured_states, rawbits, state, world_writes


def fixture(vector, *, speed=0, phase=.6, attached=False, cached_body=False,
            owner=3, focus=True, pto=False, actor_id=MAN_ID, tipped=0,
            world_active=True, pending=False, age=0):
    writes = world_writes(owned=attached, actor_id=actor_id) + captured_states(pto, focus)
    writes += [
        (state + MAN_BODY, pack("<Q", body if cached_body else 0)),
        (state + MAN_DRAG, pack("<Q", 0)),
        (state + MAN_POWER, bytes((pto, TARGET_HOOKLIFT, 1, focus))),
        (state + OFFER_FRAME, bytes(8)),
        (world + 0x3168, pack("<Q",age)),
        (state + MAN_WORLD, pack("<Q",world+0x800)),
        (state + HOOK_OWNER, pack("<Q", owner)),
        (state + HOOK_PHASE, pack("<f", phase)),
        (actor + 0x5b4, pack("<f", speed)),
        (actor + 0x5e4, pack("<f", tipped)),
        (frame + 0x5e70, pack("<4f", *vector)),
        (world + 0x100c, bytes((0 if world_active else 1,))),
    ]
    if pending:
        # Fresh live ownership absent from the preceding MAN_BODY sample.
        writes += [(body, pack("<QQ", 1, 2)), (body+0x232,b"\x05"),
                   (body+0x48,pack("<QQ",identifier+0x200,10)),
                   (identifier+0x200,b"other-body")]
    return writes


def step(vector, **opts):
    writes = fixture(vector, **opts)
    cpu,_ = run(MAN_TIP_INPUT, [BASE+MAN_TIP_INPUT+9],
                {RBP:frame,R13:actor,XMM9:rawbits(.15)}, writes, limit=12000)
    assert cpu.mem_read(actor+0x607,1) == b"\x01", "Do not rewrite the parking brake"
    return bytes(cpu.mem_read(frame+0x5e70,16))

reverse = (0.,.9,0.,.9)
result=step(reverse)
if len(sys.argv)>2 and sys.argv[2]=="baseline":
    assert result==bytes(16)
    print("Reproduced: closing PTO with an empty raised arm zeroes the native reverse command.")
    sys.exit(0)

def want(vector, expected, **opts):
    actual=step(vector,**opts)
    assert actual==pack("<4f",*expected),(vector,opts,actual.hex())

for vector in (reverse, (0.,.21,0.,-.8), (.52,0.,0.,.8), (.42,.66,0.,.8), (0.,.8,.54,.12), (0.,0.,1.,0.)):
    for speed in (-12., -.6, 0., .6, 15.):
        want(vector, vector, speed=speed)
for phase in (.0001, .5, .9999, 1.):
    for vector in (reverse, (0., 0., 1., 0.)):
        want(vector, vector, phase=phase)
want(reverse,reverse,phase=1,age=1,tipped=4e-33)
want(reverse,reverse,phase=1,age=400,speed=-1.)
want(reverse,(0.,0.,0.,0.),attached=True)
want(reverse,(0.,0.,0.,0.),cached_body=True)
want(reverse,(0.,0.,0.,0.),pending=True)
want(reverse,(0.,0.,0.,0.),owner=2)
want(reverse,(0.,0.,0.,0.),focus=False)
want(reverse,(0.,0.,0.,0.),world_active=False)
want(reverse,(0.,0.,0.,0.),tipped=.1)
want(reverse,(0.,0.,0.,0.),pto=True)
want(reverse,(0.,0.,0.,0.),phase=float("inf"))
want(reverse,reverse,phase=0)
want(reverse,reverse,actor_id=b"k440")

# Stock park release stays intact for the unpowered, detached truck.
cpu,_=run(MAN_AUTO_PARK_RELEASE,[BASE+MAN_AUTO_PARK_RELEASE+7],
          {RBP:frame,RAX:actor},fixture(reverse),limit=12000)
assert cpu.mem_read(actor+0x607,1)==b"\x00"
print("MAN empty-hook transport: normal forward/reverse, steering and braking; exact identity and live-link lock passed.")
