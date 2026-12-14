"""Production native MAN body-lock/grounded-release fixture (no desktop/game)."""
from ctypes import CDLL, addressof, c_float, c_void_p, create_string_buffer
from pathlib import Path
from struct import pack_into, unpack_from
import sys

dll, track = map(Path,sys.argv[1:3])
api=CDLL(str(dll)); step=api.ManHookBodyTick
step.argtypes=[c_void_p,c_void_p,c_void_p]; step.restype=None
cur=api.ManDragStep
cur.argtypes=[c_void_p,c_void_p,c_void_p,c_float]; cur.restype=c_void_p
table=create_string_buffer(track.read_bytes())
def word(p,o,a): pack_into('<Q',p,o,a)
def flt(p,o,a): pack_into('<f',p,o,a)
def rd(p,o): return unpack_from('<Q',p,o)[0]
def rf(p,o): return unpack_from('<f',p,o)[0]
def link(p,o,a): word(p,o,addressof(a))

class Scene:
    def __init__(self, name=b'runtime-man-hooklift-flatbed-12'):
        self.w=create_string_buffer(0x3200); self.st=create_string_buffer(0x1c8)
        self.a=create_string_buffer(0x620); self.b=create_string_buffer(0x470)
        self.a_id=create_string_buffer(b'runtime-spawn-0-man8'); self.tip_id=create_string_buffer(name)
        link(self.w,0x2e50,self.a); word(self.w,0x2e58,1); link(self.w,0x29f8,self.b); word(self.w,0x2a00,1)
        link(self.a,8,self.a_id); word(self.a,16,len(self.a_id.value))
        self.a[0x616]=b'\x09'; self.a[0x607]=b'\x01'
        link(self.st,0x58,self.w); link(self.st,0x60,self.a); word(self.st,0x78,1)
        self.st[0x80:0x84]=b'\x01\x02\x01\x01'
        word(self.st,0x108,1); flt(self.st,0x100,1)
        link(self.st,0x118,self.w)
        link(self.b,0x48,self.tip_id); word(self.b,0x50,len(name))
        flt(self.b,0x184,1)
        # Exact phased throat solved from the measured released rig.
        flt(self.b,0x18c,1.21790097-1.12714835)
        flt(self.b,0x190,-5.31664407-4.47355419)
        self.tick=0
    def go(self, action=None, *, stale=False, forged_key=False, consume_motion=False):
        self.tick+=1
        word(self.w,0x3168,self.tick); word(self.st,0x110,self.tick)
        word(self.st,0xc0,self.tick)
        if action is not None:
            self.st[0x131]=bytes((action,))
            word(self.st,0x150,0xdead if forged_key else rd(self.st,0x138))
            word(self.st,0x158,self.tick-(2 if stale else 0))
            link(self.st,0x160,self.w)
        step(addressof(self.w),addressof(self.st),addressof(table))
        return self.st[0x130][0]
    def actor_phase(self,speed):
        self.tick+=1
        word(self.w,0x3168,self.tick); word(self.st,0xc0,self.tick)
        flt(self.st,0x84,speed)
        cur(addressof(self.w),addressof(self.st),None,.1)
        return rf(self.st,0x100)

cargo_ids = tuple(b'runtime-man-hooklift-'+key+b'-12' for key in
                  (b'flatbed',b'dropside',b'cage',b'bolster'))
for name in (*cargo_ids,b'runtime-man-hooklift-tipper-2',
             b'runtime-low-loader-0',b'runtime-low-loader-1'):
    for mode,travel in ((0,.995238),(4,1.)):
        stale=Scene(name)
        stale.b[0x232]=bytes((mode,))
        flt(stale.b,0x1e4,travel)
        pose=bytes(stale.b[0x178:0x1e4])
        assert stale.go()==7 and stale.b[0x232][0]==0 and rf(stale.b,0x1e4)==0
        assert bytes(stale.b[0x178:0x1e4])==pose and rd(stale.b,0)==0
    f=Scene(name); assert f.go()==7
    before=bytes(f.b[0x178:0x1e4]); assert f.go(7)==0
    assert (rd(f.b,0),rd(f.b,8),f.b[0x232][0],rf(f.b,0x1e4))==(1,0,4,1)
    assert bytes(f.b[0x178:0x1e4])==before
    assert rd(f.st,0x178)==addressof(f.b)
    assert f.go()==8; assert f.go(8)==0
    assert rd(f.st,0x178)==0
    assert rd(f.b,0)==0 and rd(f.b,8)==0 and bytes(f.b[0x178:0x1e4])==before
    assert f.b[0x232][0]==0 and rf(f.b,0x1e4)==0
    assert f.go()==7 and f.go(7)==0
    vals=[f.actor_phase(1) for _ in range(80)]
    assert vals[0]<1 and vals[-1]==0 and rf(f.b,0x1e4)==0 and f.b[0x232]==b'\x02'

# Controller run in the yard. Reject the buried bar, then accept once
# the game has settled the released body at normal ground height.
f=Scene()
pack_into('<4f',f.a,0x594,-220.7968445,-.01606869,132.47424,-.24132)
pack_into('<7f',f.b,0x178,.000036,0.,-.00041,1.,-219.5021667,-.3453523,123.033188)
flt(f.b,0x1e4,.995238)
word(f.b,8,7)
assert f.go()==0 and rf(f.b,0x1e4)==0 and rd(f.b,8)==7
flt(f.b,0x18c,.0627)
assert f.go()==7 and f.go(7)==0 and rd(f.b,0)==1

cases=[
 ('outside pickup longitudinal envelope',lambda f:flt(f.b,0x190,rf(f.b,0x190)+1.05)),
 ('above capture tolerance',lambda f:flt(f.b,0x18c,rf(f.b,0x18c)+.2)),
 ('wrong trailer heading',lambda f:(flt(f.b,0x17c,1),flt(f.b,0x184,0))),
 ('duplicate eligible candidate',lambda f:(f.b.__setitem__(slice(0x238,0x470),bytes(f.b[:0x238])),word(f.w,0x2a00,2))),
 ('unparked',lambda f:f.a.__setitem__(0x607,b'\0')),
 ('other owner',lambda f:(word(f.b,0,1),word(f.b,8,1))),
 ('moving truck',lambda f:flt(f.a,0x5b4,.1)),
 ('arm moving',lambda f:flt(f.st,0x84,.3)),
 ('arm not fully lowered',lambda f:flt(f.st,0x100,.7)),
 ('clipped out-of-range world',lambda f:word(f.w,0x2a00,513)),
 ('not seated',lambda f:f.w.__setitem__(0x100c,b'\x01')),
 ('focus lost',lambda f:f.st.__setitem__(0x83,b'\0')),
 ('trailer moving',lambda f:flt(f.b,0x194,.5)),
]
for name,edit in cases:
    f=Scene(); edit(f); assert f.go()==0,name
for other in (b'runtime-man-hooklift-flatbed-extra',b'runtime-man-hooklift-flatbed-0x',b'runtime-low-loader-2',b'runtime-aggregate-tipper-1'):
    assert Scene(other).go()==0,other
f=Scene(); assert f.go()==7; assert f.go(7,stale=True)==7 and not rd(f.b,0)
assert f.go(7,forged_key=True)==7 and not rd(f.b,0)
flt(f.b,0x190,rf(f.b,0x190)+1.05); assert f.go(7)==0 and not rd(f.b,0)
print('All seven MAN identities lock, grounded release and relock without moving the deck; native reload actuator reaches phase 0.')
print('All disallowed identities, pose, speed, proximity, owner, focus, duplicate and stale request cases fail closed.')

# Advisory states must never submit a request, grant an offer, or move the body.
for why, change in [
    (1, lambda f:f.a.__setitem__(0x607,b'\0')),
    (2, lambda f:flt(f.st,0x100,.7)),
    (3, lambda f:flt(f.a,0x5b4,.1)),
    (4, lambda f:flt(f.b,0x190,rf(f.b,0x190)+2.1)),
    (5, lambda f:flt(f.b,0x190,rf(f.b,0x190)+1.05)),
    (6, lambda f:(f.b.__setitem__(slice(0x238,0x470),bytes(f.b[:0x238])),word(f.w,0x2a00,2))),
]:
    f=Scene(); change(f); before=bytes(f.b)
    assert f.go()==0 and f.st[0x133][0]==why and bytes(f.b)==before, why
    f.w[0x100c]=b'\x01'
    assert f.go()==0 and f.st[0x133][0]==0, 'hint clears on seat exit'
f=Scene(); assert f.go()==7 and f.go(7)==0
f.b[0x232]=b'\x02'
assert f.go()==0 and f.st[0x133][0]==7
print('MAN approach hint identifies seven blockers without writing the body.')

for mode,progress in ((2,0.),(3,.45),(4,1.),(5,.65)):
    f=Scene()
    word(f.st,0x108,0)
    f.st[0x80]=bytes(1)
    word(f.b,0,1)
    flt(f.b,0x1e4,progress)
    f.b[0x232]=bytes((mode,))
    assert f.go()==0 and rd(f.st,0x178)==addressof(f.b)
    assert abs(rf(f.st,0x100)-progress)<1e-5
print("Reload preserves an attached deck's hydraulic phase without turning on PTO.")

f=Scene()
assert f.go()==7 and f.go(7)==0
for i in range(75):
    # Reproduce native rigid seat dispatch, including the temporary mode.
    link(f.st,0x188,f.b)
    flt(f.st,0x190,rf(f.b,0x1e4))
    f.st[0x194]=f.b[0x232]
    f.b[0x232]=bytes((2,))
    flt(f.b,0x1e4,0)
    flt(f.a,0x5b4,-1.8 if i==1 else 0)
    previous=rf(f.st,0x100)
    level=f.actor_phase(1)
    if i==1: assert level==previous
    assert not rd(f.st,0x188) and rf(f.b,0x1e4)==level
assert level==0 and f.b[0x232]==bytes((2,))
for i in range(75): level=f.actor_phase(-1)
assert level==1
f.actor_phase(0)  # Return the valve to neutral before release.
flt(f.b,0x18c,.3984)
flt(f.b,0x190,-9.8193)
# Native independent axle speed persisted on the stationary, rigid chassis.
for at in (0x194,0x1c8): pack_into('<3f',f.b,at,-.221,-7.906665,.704)
assert f.go()==8 and f.go(8)==0
assert not any(f.b[0x194:0x1ac]+f.b[0x1c8:0x1e0])
assert abs(rf(f.b,0x18c)-.0908)<.001 and abs(rf(f.b,0x190)+9.7902)<.001
assert f.go()==7
print("Rigid solver round trip, impulse pause, seated transport, grounded release and pickup passed.")

begin=api.ManCargoBegin
begin.argtypes=[c_void_p,c_void_p,c_void_p]
begin.restype=c_void_p
for name in (*cargo_ids,b'runtime-low-loader-1'):
    f=Scene(name)
    f.a=create_string_buffer(3*0x620)
    link(f.w,0x2e50,f.a)
    word(f.w,0x2e58,3)
    link(f.a,8,f.a_id)
    word(f.a,16,len(f.a_id.value))
    f.a[0x616]=bytes((9,))
    f.a[0x620+0x616]=bytes((4,))
    f.a[2*0x620+0x616]=bytes((5,))
    word(f.b,0,1)
    word(f.b,0x88,1)
    f.b[0xb8]=bytes((4,))
    extra=create_string_buffer(0x38)
    link(f.b,0x60,extra)
    word(f.b,0x68,1)
    word(extra,0,2)
    extra[0x30]=bytes((5,))
    before=bytes(f.b)
    saved=create_string_buffer(28)
    for mode,phase,z in ((4,1,.0291),(5,.5,None),(2,0,6.8419)):
        f.b[0x232]=bytes((mode,))
        flt(f.b,0x1e4,phase)
        assert begin(addressof(f.w),addressof(table),addressof(saved))==addressof(f.b)
        delta=rf(f.b,0x190)-rf(saved,24)
        assert abs(delta-z)<.001 if z is not None else .03<delta<6.84
        assert bytes(saved)==before[0x178:0x194]
        f.b[0x178:0x194]=bytes(saved)
        assert bytes(f.b[:0x178])==before[:0x178]
    word(f.b,0x88,0)
    assert not begin(addressof(f.w),addressof(table),addressof(saved))
print("Primary and secondary machine restraints track all deck variants. Owner cannot restrain itself.")

# Native parcels belong to the tub, never the invisible stock K440 bed.
tub=api.ManTubStep
tub.argtypes=[c_void_p,c_void_p,c_void_p,c_float]
tub.restype=None
f=Scene(b'runtime-man-hooklift-tipper-0')
cache=create_string_buffer(0x1c8)
word(f.b,0,1)
f.b[0x232]=bytes((2,))
flt(f.b,0x18c,.3984)
flt(f.b,0x190,-9.8193)
coords=create_string_buffer(36)
speed=create_string_buffer(36)
volumes=create_string_buffer(12)
radii=create_string_buffer(12)
phases=create_string_buffer(3)
for at,obj in ((8,coords),(0x20,speed),(0x50,volumes),(0x68,radii),(0x1d0,phases)):
    link(f.w,0x1e20+at,obj)
    word(f.w,0x1e28+at,3)
for i in range(3):
    pack_into('<3f',coords,12*i,0.,2.,-1.5)
    flt(volumes,i*4,.1)
    flt(radii,i*4,.2)
flt(coords,12,-2.)
phases[2]=bytes((1,))
unchanged=bytes(coords[12:])
def tub_step(tilt):
    f.tick+=1
    word(f.w,0x3168,f.tick)
    flt(f.a,0x5e4,tilt)
    tub(addressof(f.w),addressof(cache),addressof(table),.05)
    assert bytes(coords[12:])==unchanged
    assert rf(f.a,0x5e8)==0  # never synthesise a second stock load
    return rf(cache,0x1c4)
assert abs(tub_step(0)-.1)<1e-5
for i in range(1,51):
    flt(f.b,0x188,i*.1)
    assert abs(tub_step(0)-.1)<1e-5
assert abs(rf(coords,0)-5)<.001
for i in range(1,51):
    flt(f.b,0x1e4,i/50)
    f.b[0x232]=bytes((3,))
    assert abs(tub_step(0)-.1)<1e-5, i
for i in reversed(range(50)):
    flt(f.b,0x1e4,i/50)
    f.b[0x232]=bytes((5,))
    assert abs(tub_step(0)-.1)<1e-5
f.b[0x232]=bytes((2,))
for i in range(61): reading=tub_step(min(1,i/40))
assert reading==0 and rf(speed,4)<0 and rf(speed,8)<0
assert abs(rf(volumes,0)-.1)<1e-6
print("Tub carries its own native parcel through transport, set-down, lift and discharge. Unrelated and bucket cargo stayed untouched.")

# Exercise the production drawing callback with the same mounted body.
visual=CDLL(str(dll.with_name("man_tipper_visual.dll")))
draw=visual.ManTipperDraw
draw.argtypes=[c_void_p]*6
scene=Scene(b"runtime-man-hooklift-tipper-0")
word(scene.b,0,1)
scene.b[0x232]=bytes((2,))
def surface(slot,fill,tip):
    name=create_string_buffer(b"Lowboy_Trailer_ArmAnim%d"%slot)
    shape=create_string_buffer(32)
    flt(shape,28,fill)
    flt(scene.a,0x5e4,tip)
    if draw(addressof(scene.b),addressof(name),len(name.value),addressof(scene.w),addressof(shape),None):
        return unpack_from("<7f",shape)
assert surface(21,0.,0.) is None
for level in (.1,4.45,11.):
    for tilt in (0.,.25,.75,1.):
        tub_pose=surface(11,level,tilt)
        mask=surface(21,level,tilt)
        assert tub_pose[:4]==mask[:4]
        h=.34+.09*level
        assert abs(mask[5]-tub_pose[5]-h*(1-2*tub_pose[0]**2))<.0001
        assert abs(mask[6]-tub_pose[6]-h*2*tub_pose[0]*tub_pose[3])<.0001
print("Soil surface follows the tub hinge, volume and pitch, hidden when empty.")

# Drawbar belongs to the truck. Its flatbed is nested equipment, never
# another truck hitch. Exercise the production C tick with native API doubles.
from ctypes import CFUNCTYPE, c_ubyte, c_uint, c_uint64, cast, memmove
Bind=CFUNCTYPE(c_ubyte,c_void_p,c_uint,c_void_p,c_uint64,c_void_p,c_void_p,c_float,c_float,c_ubyte)
Remove=CFUNCTYPE(None,c_void_p,c_void_p,c_uint64)
Ground=CFUNCTYPE(c_float,c_void_p,c_float,c_float)
exchange=api.ManEquipmentTick
exchange.argtypes=[c_void_p]*4
exchange.restype=None
f=Scene()
draw_id=create_string_buffer(b'runtime-man-hooklift-drawbar-2')
record=0x238
track=create_string_buffer(258*32)
for row in range(258):
    pack_into('<8f',track,row*32,0,0,0,1,0,.09075,-8.752*row/256,0)
restraint=create_string_buffer(0x48)
draw=addressof(f.b)+record
link(f.b,record+0x48,draw_id)
word(f.b,record+0x50,len(draw_id.value))
word(f.w,0x2a00,2)
word(f.b,record,1)
f.b[record+0x230:record+0x233]=bytes([1,0,2])
for base in (0,record):
    pack_into('<I',f.b,base+0x90,2)
    flt(f.b,base+0x184,1.)
flt(f.b,record+0x1e4,1.)
flt(f.b,0x190,-8.752)
word(f.st,0x70,draw)
f.st[0x81]=bytes([1])
calls=[]
@Bind
def bind(tr,kind,name,n,xyz,rot,mass,zero,flag):
    calls.append((tr,kind,name,n,mass,zero,flag))
    link(f.b,record+0x78,restraint)
    word(f.b,record+0x80,1)
    word(restraint,8,name)
    word(restraint,16,n)
    restraint[0x40]=bytes([kind])
    memmove(addressof(restraint)+0x1c,rot,16)
    memmove(addressof(restraint)+0x30,xyz,12)
    return 14
@Remove
def remove(vec,key,n):
    calls.append((vec,tuple((c_uint64*4).from_address(key)),n))
    word(f.b,record+0x80,0)
height=Ground(lambda ctx,x,z:0.)
callbacks=(c_void_p*4)(addressof(track),*[cast(v,c_void_p) for v in (bind,remove,height)])
def draw_step(action=0,axis=0.,age=0):
    f.tick+=1
    word(f.w,0x3168,f.tick)
    word(f.st,0xc0,f.tick)
    flt(f.st,0x84,axis)
    f.st[0x131]=bytes([action])
    word(f.st,0x150,rd(f.st,0x138))
    word(f.st,0x158,f.tick-age)
    link(f.st,0x160,f.w)
    cur(f.w,f.st,track,.1)
    exchange(f.w,f.st,table,callbacks)
    return f.st[0x130][0]
assert draw_step()==3
assert draw_step(3,age=2)==3 and not calls
flt(f.b,0x188,.8)
assert draw_step(3)==0 and not calls
flt(f.b,0x188,0.)
assert draw_step()==3
f.a[0x607]=bytes([0])
assert draw_step(3)==0 and not calls
f.a[0x607]=bytes([1])
assert draw_step()==3 and draw_step(3)==0
assert calls==[(draw,2,addressof(f.tip_id),len(f.tip_id.value),1800.,0.,1)]
assert draw_step()==4 and not rd(f.b,0)
assert draw_step(4,axis=1.)==0 and len(calls)==1
assert rf(f.b,record+0x1e4)<1 and rf(restraint,0x38)>-8.75
assert draw_step(axis=-1.)==0
assert draw_step()==4 and draw_step(4)==0
assert calls[-1]==(draw+0x70,(2,0,addressof(f.tip_id),len(f.tip_id.value)),1)
assert draw_step()==3 and not rd(f.b,record+0x80)
print('Drawbar pickup, nested travel, grounded release, relock and stale/alignment/brake guards passed.')
