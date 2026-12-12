"""Replay the fifth-wheel command queue and joint pass on a mixed runtime."""
from math import cos, dist, sin
from struct import pack,unpack
from verify_dealer_01410 import BASE,RAX,RCX,RDX,R8,R9,RBP,run,stack,frame,order,identifier,world,fleet
from unicorn import x86_const as x
from scania_plate_01410 import ATTACH,POSE,PLATE


def construct(marked,alt=False):
    vec = world+0x500
    buf = world+0x900
    first,second = (vec,0) if not alt else (0,vec)
    name = b"Semi_Day_Cab_Fifth_Wheel"
    tag = b"!GWS_SCANIA_AXLE" if marked else b"!GWS_stok__AXLE!"
    def compare(cpu):
        a = name[:cpu.reg_read(R8)]
        b = cpu.mem_read(cpu.reg_read(RDX),cpu.reg_read(R8))
        cpu.reg_write(RAX,(a>b)-(a<b))
    def string(cpu):
        cpu.mem_write(cpu.reg_read(RCX),bytes(32))
    rows=[
        (order+0x10,pack("<QQ",identifier,16)),(identifier,tag),
        (order+0x28,pack("<QQ",identifier+32,len(name))),(identifier+32,name),
        (order+0x16a,pack("<H",2)),(order+0x118,pack("<Q",99)),
        (frame+0x970,bytes([18])),(frame+0x9e0,pack("<Q",order)),
        (frame+0x9a0,pack("<Q",100)),
        (frame+0xa38,pack("<QQ",world,15)),
        (frame+0xa28,pack("<Q",fleet)),
        (fleet,pack("<16f",*[1 if i%5==0 else 0 for i in range(16)])),
        (world+8,pack("<QQQ",world+0x100,first,second)),
        (world+0x100,pack("<Q",world+0x200)),
        (world+0x200+0xd8,pack("<I",300)),
        (frame+0xa58,pack("<QQ",second,first)),(vec,pack("<QQQ",0x1000,buf,0)),
        (stack+0x20,pack("<4Q",identifier+32,len(name),100,fleet+0x100))]
    cpu,_=run(ATTACH,[BASE+ATTACH+5],{RCX:first,RDX:second,R8:order,R9:0,RBP:frame},
              rows,calls={BASE+0x947485C:compare,BASE+0x40A9A20:string})
    def q(a):
        return unpack("<Q",cpu.mem_read(a,8))[0]
    if marked:
        assert q(vec+16)==0x1a0
        assert q(buf)==BASE+0x538EA20
        assert q(buf+0xb8)==BASE+0x528E440
        assert q(buf+0xc0)==((18<<56)|(PLATE<<8))
        assert q(buf+0x78)==15
        assert q(buf+0xd0)==BASE+0x5675B40
        assert q(buf+0xd0+0x38)==100
        pivot=q(buf+0xd0+0x58)
        assert q(buf+0xc8)==pivot==q(buf+0xa8)
        assert dist(unpack("<3f",cpu.mem_read(buf+0xd0+0x18,12)),(0,1.34,-2))<1.e-5
        buf+=0x138
        assert dist(unpack("<3f",cpu.mem_read(buf+0x18,12)),(0,-1.34,2))<1.e-5
    else:
        assert q(vec+16)==0x68
        pivot=100
    assert q(buf+0x38)==pivot and q(buf+0x58)==99

construct(True)
construct(False)
construct(True,True)

def rotate(q,p):
    x,y,z,w=q
    i,j,k=p
    u,v,t=2*(y*k-z*j),2*(z*i-x*k),2*(x*j-y*i)
    return (i+w*u+y*t-z*v,j+w*v+z*u-x*t,k+w*t+x*v-y*u)

def tilt(connected,tag=PLATE,body=b"runtime-aggregate-tipper-0"):
    name=b"runtime-spawn-15-scania-xt-6x4"
    qc=(-.26515299,-.26091272,-.30331215,.87728)
    qt=(-.12660912,-.34232578,-.16036563,.91709644)
    initial=(0.,0.,0.,1.)
    rows=[(frame+0x248,pack("<Q",order)),(frame+0x228,pack("<Q",world)),
          (frame+0x1c0,pack("<Q",15)),(frame+0x70,pack("<Q",identifier+0x300)),
          (frame+0x90,pack("<Q",identifier+0x380)),
          (frame+0xe0,pack("<I",18)),(frame+0x110,pack("<I",18)),
          (frame-0x20,pack("<4f",*initial)),(order+8,pack("<QQ",identifier,len(name))),
          (order+0x616,bytes([18])),(order+0x3fc,pack("<4f",*qc)),(identifier,name),
          (identifier+0x100,pack("<IHB",tag,0,18)),
          (fleet+0x238+0x48,pack("<QQ",identifier+0x400,len(body))),(identifier+0x400,body),
          (world+0x29f8,pack("<QQ",fleet,2)),(fleet+0x238,pack("<QQ",1,15 if connected else 3)),
          (fleet+0x238+0x230,b"\x01"),(fleet+0x238+0x178,pack("<4f",*qt))]
    def trig(f):
        def callback(cpu):
            reg=x.UC_X86_REG_XMM0
            value,=unpack("<f",cpu.reg_read(reg).to_bytes(16,'little')[:4])
            cpu.reg_write(reg,int.from_bytes(pack("<f",f(value)),"little"))
        return callback
    cpu,_=run(POSE,[BASE+0x3fb62a7],{RBP:frame,x.UC_X86_REG_R13:identifier+0x100,
              x.UC_X86_REG_R14:identifier+0x200},rows,
              calls={BASE+0x94748b0:trig(sin),BASE+0x94748da:trig(cos)})
    result=unpack("<4f",cpu.mem_read(identifier+0x200,16))
    if connected and tag==PLATE and body.endswith(b"tipper-0"):
        assert dist(rotate(qc,rotate(result,(0,1,0))),rotate(qt,(0,1,0))) < 1.e-5
    else:
        assert result==initial

tilt(True)
tilt(False)
tilt(True,20)
tilt(True,body=b"runtime-platform-trailer-0")
print("Scania plate parent, both queues, grade tilt, uncoupling and stock fallbacks passed.")
