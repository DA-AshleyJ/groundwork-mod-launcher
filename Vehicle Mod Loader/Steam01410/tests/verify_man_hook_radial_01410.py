"""Exercise the exact baked Equipment dialog and game-thread key/radial handshake."""
from struct import pack,unpack
from man_drag_equipment_01410 import (
 DISPATCH_SITE,NATIVE_DISMISS,NATIVE_ROPE,NATIVE_SECONDARY,OPEN_SITES,OFFER_FRAME,OFFER_IDENTITY,
 OFFER_WORLD,OFFER_VEHICLE,REQUEST_ACTION,REQUEST_VEHICLE,REQUEST_WORLD,REQUEST_WHEEL,
 MENU_POINTER,MENU_IDENTITY,MENU_STEERING,OFFER_STEERING,MENU_HOOK_BODY_KEY,
 REQUEST_MENU_HOOK_BODY_KEY,WORLD_SLOT)
from man_pto_01410 import (
 MAN_BODY,MAN_POWER,HOOK_BODY_OFFER,HOOK_BODY_KEY,HOOK_BODY_WORLD,HOOK_BODY_TICK,
 HOOK_BODY_REQUEST,HOOK_BODY_REQUEST_WORLD,HOOK_BODY_REQUEST_KEY,HOOK_KEY_MAILBOX,HOOK_OFFER_HINT)
from pto_equipment_runtime_01410 import TICK_SITE
from verify_dealer_01410 import BASE,RAX,RBP,RCX,RDX,frame,identifier,run,world
from verify_man_pto_01410 import actor,body,captured_states,imports,phase,state,world_writes

read8=lambda c,m,n:c.mem_read(m+n,1)[0]
read64=lambda c,m,n:unpack('<Q',c.mem_read(m+n,8))[0]
def tick(*, offer=7,key=0,request=0,menu_key=123,tick_age=0,focus=True,wheel=0):
    def window(c):
        c.mem_write(c.reg_read(RDX),pack('<I',42))
        c.reg_write(RAX,1)
    callbacks={b'GetForegroundWindow':lambda c:c.reg_write(RAX,int(focus)),
               b'GetWindowThreadProcessId':window,b'GetCurrentProcessId':lambda c:c.reg_write(RAX,42),
               b'GroundworkHookliftPtoView':lambda c:None}
    body_live=offer==8
    writes=world_writes(owned=body_live)+captured_states(True)+[
       (state+MAN_BODY,pack('<Q',body if body_live else 0)),(actor+0x5e4,pack('<f',0.)),
       (state+MAN_POWER,b'\x01\x02\x01\x01'),(world+0x3168,pack('<Q',38)),
       (state+HOOK_BODY_OFFER,bytes((offer,))),
       (state+HOOK_BODY_KEY,pack('<QQQ',123,38-tick_age,world)),
       (state+REQUEST_WORLD,pack('<QQB',world,3,request)),
       (state+REQUEST_MENU_HOOK_BODY_KEY,pack('<Q',menu_key)),
       (state+REQUEST_WHEEL,bytes((wheel,))),
       (phase+0x180+HOOK_KEY_MAILBOX,pack('<I',key))]
    calls={}
    for i,(symbol,cb) in enumerate(callbacks.items()):
        addr=identifier+0x400+i*0x10; calls[addr]=cb
        writes.append((imports[symbol],pack('<Q',addr)))
    c,_=run(TICK_SITE,[BASE+TICK_SITE+7],{RBP:frame},writes,calls,limit=50000)
    assert read8(c,phase+0x180,HOOK_KEY_MAILBOX)==0
    if read8(c,state,HOOK_BODY_REQUEST):
       assert read64(c,state,HOOK_BODY_REQUEST_KEY)==123 and read64(c,state,HOOK_BODY_REQUEST_WORLD)==world
    return tuple(read8(c,m,n) for m,n in ((state,OFFER_STEERING),(state,HOOK_BODY_REQUEST),
                                           (phase+0x180,HOOK_OFFER_HINT)))
for action in (7,8):
    assert tick(offer=action)==(action,0,action)
    assert tick(offer=action,key=action)==(action,action,action)
    assert tick(offer=action,request=action)==(action,action,action)
    assert tick(offer=action,key=action,request=6)[1]==0
    assert tick(offer=action,key=action,wheel=1)[1]==0
    assert tick(offer=action,key=15)[1]==0
    assert tick(offer=action,key=action,focus=False)[1:]==(0,0)
    assert tick(offer=action,key=action,tick_age=2)[1:]==(0,0)
    assert tick(offer=action,request=action,menu_key=111)[1]==0

def select(mode,menu_key,offer_key,request=0,wheel=0):
    item=identifier+0x800
    writes=world_writes()+[(frame+WORLD_SLOT,pack('<Q',world)),
       (state+OFFER_WORLD,pack('<QQ',world,3)),(state+OFFER_FRAME,pack('<Q',38)),
       (state+OFFER_IDENTITY,pack('<Q',777)),(state+MENU_IDENTITY,pack('<Q',777)),
       (state+MENU_HOOK_BODY_KEY,pack('<Q',menu_key)),(state+HOOK_BODY_KEY,pack('<Q',offer_key)),
       (state+MENU_POINTER,pack('<Q',item)),(state+MENU_STEERING,bytes((mode,))),
       (state+OFFER_STEERING,bytes((mode,))),(item+0x18,b'\x01\x01'),
       (state+REQUEST_ACTION,bytes((request,))),(state+REQUEST_WHEEL,bytes((wheel,)))]
    c,_=run(DISPATCH_SITE,[BASE+x for x in (NATIVE_DISMISS,NATIVE_ROPE,NATIVE_SECONDARY)],
            {RBP:frame,RCX:item},writes,limit=12000)
    return read8(c,state,REQUEST_ACTION),read64(c,state,REQUEST_MENU_HOOK_BODY_KEY)

for action in (3,4,7,8):
    assert select(action,123,123)==(action,123)
    assert select(action,111,123)==(0,0)
    assert select(action,0,0)==(0,0)
    assert select(action,123,123,request=6)==(6,0)
    assert select(action,123,123,wheel=9)==(0,0)
print('Baked MAN Attach/Release offers, fresh keyboard/radial handshake, stale body generations and conflicting inputs passed.')
