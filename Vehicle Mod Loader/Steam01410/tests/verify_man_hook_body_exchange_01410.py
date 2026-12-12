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
        self.w=create_string_buffer(0x3200); self.st=create_string_buffer(0x198)
        self.a=create_string_buffer(0x620); self.b=create_string_buffer(0x470)
        self.a_id=create_string_buffer(b'hooklift-probe-truck'); self.tip_id=create_string_buffer(name)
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

for name in (b'runtime-man-hooklift-flatbed-12',b'runtime-man-hooklift-tipper-2',
             b'runtime-low-loader-0',b'runtime-low-loader-1'):
    f=Scene(name); assert f.go()==7
    before=bytes(f.b[0x178:0x1e4]); assert f.go(7)==0
    assert (rd(f.b,0),rd(f.b,8),f.b[0x232][0],rf(f.b,0x1e4))==(1,0,4,1)
    assert bytes(f.b[0x178:0x1e4])==before
    assert rd(f.st,0x178)==addressof(f.b)
    assert f.go()==8; assert f.go(8)==0
    assert rd(f.st,0x178)==0
    assert rd(f.b,0)==0 and rd(f.b,8)==0 and bytes(f.b[0x178:0x1e4])==before
    assert f.b[0x232][0] == (4 if b'flatbed' in name or name.endswith(b'loader-1') else 0)
    assert f.go()==7 and f.go(7)==0
    vals=[f.actor_phase(1) for _ in range(80)]
    assert vals[0]<1 and vals[-1]==0 and rf(f.b,0x1e4)==0 and f.b[0x232]==b'\x02'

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
print('Four exact MAN variants lock, grounded release and relock without moving the deck; native reload actuator reaches phase 0.')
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
assert f.go()==8 and f.go(8)==0
assert abs(rf(f.b,0x18c)-.0908)<.001 and abs(rf(f.b,0x190)+9.7902)<.001
assert f.go()==7
print("Rigid solver round trip, impulse pause, seated transport, grounded release and pickup passed.")
