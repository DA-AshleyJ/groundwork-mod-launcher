"""Replay the Scania's three physics profiles, wheel constructor and hitch."""
from math import atan2, dist, hypot, isclose, radians, tan
from struct import calcsize, pack, unpack

from unicorn import x86_const as x
from verify_dealer_01410 import (
    BASE, RAX, RBX, RCX, RDI, R8, R9, R14, RBP, frame, world, order, identifier,
    image, returned, run, stack,
)
from scania_axle_physics_01410 import CONTACT_PROFILE_MARKER, DRIVE_SOLVER, STOCK_DRIVE

R10, R11, R13, R15, RSI = (x.UC_X86_REG_R10, x.UC_X86_REG_R11, x.UC_X86_REG_R13,
                          x.UC_X86_REG_R15, x.UC_X86_REG_RSI)
XT = b"runtime-spawn-11-scania-xt-6x4"


def xmm(i):
    return x.UC_X86_REG_XMM0+i


def bits(*values):
    return int.from_bytes(pack(f"<{len(values)}f", *values), "little")


def floats(cpu, index, count=1):
    data = cpu.reg_read(xmm(index)).to_bytes(16, "little")
    return unpack(f"<{count}f", data[:count*4])


def same(values, expected):
    assert len(values) == len(expected)
    assert all(isclose(a,b,abs_tol=1e-5) for a,b in zip(values, expected)), (values,expected)


def record(name, kind):
    return [
        (order+8,pack("<QQ",identifier,len(name))), (identifier,name),
        (order+0x616,bytes([kind])),
        (world+0x2e50,pack("<QQ",order,1)),
        (frame+0x6b30,pack("<Q",order)),
    ]


def hillside(profile, tyre_table, fitted):
    # Captured stopped pose at pitch +38.57°, roll -30.25°. A 520 kg rock
    # beneath the stock axle fully compressed the outer rear suspension.
    origin = (-247.608139,15.498694,216.646347)
    axes = ((.67985258,-.39381579,.61863526),(.67054294,.67539126,-.30695083),
            (-.29693877,.62350283,.72323689))
    stone = (-245.690002,12.791005,214.339996)
    _,_,x,z = unpack("<IIff",image.get_data(tyre_table+9*24,16))
    radius = unpack("<f",profile[0x108:0x10c])[0]
    hub = [o+sum(u*v for u,v in zip(column,(x,radius,z)))
           for o,column in zip(origin,zip(*axes))]
    if fitted:
        # Even the two bounding spheres must be clear at maximum droop.
        hub[1] -= .24
        assert dist(hub,stone) - hypot(radius,.19) - hypot(.65134,.5,.65134)/2 > .30
    else:
        hub[1] += .24
        assert dist(hub,stone) < .59


def steering(profile, fitted):
    """Run the native Ackermann function on the final controller profile."""
    def tangent(cpu):
        cpu.reg_write(xmm(0),bits(tan(floats(cpu,0)[0])))

    def angle(cpu):
        cpu.reg_write(xmm(0),bits(atan2(floats(cpu,0)[0],floats(cpu,1)[0])))

    length, track = (3.825,1.062) if fitted else (6.212,1.112)
    for speed,lock in ((0,42 if fitted else 34),(-2.5,42 if fitted else 34),
                       (7.5,26.44 if fitted else 22.44),(12.5,10.88),(20,10.88)):
        for side in (1,-1):
            cpu,_ = run(0x79702F0,[returned],{
                RCX:frame,x.UC_X86_REG_RDX:order,x.UC_X86_REG_RSP:stack+8,
                xmm(2):bits(side),xmm(3):bits(speed)},
                [(order,profile),(stack+8,pack("<Q",returned))],
                calls={BASE+0x94748BC:tangent,BASE+0x94748CE:angle})
            left,right,a,b = unpack("<4f",cpu.mem_read(frame,16))
            radius = length / tan(radians(lock))
            same([left,right,a,b],[side*atan2(length,radius-side*track),
                                   side*atan2(length,radius+side*track),0,0])
            if fitted and abs(speed)<=2.5:
                assert 4.24 < abs(length/tan(left)+track) < 4.26


def geometry(name, kind, fitted):
    positions = (2.10,-1.05,-2.40) if fitted else (2.684,-2.86,-4.196)
    radius = .55225 if fitted else .57
    plate_z = -2.0 if fitted else -3.279
    rows = record(name,kind)
    # Exercise the actual kind-18 switch, including its dedicated wrapper,
    # and the separate non-player fleet step. Check the final physics input
    # and return, including arguments which the wrapper copies on the stack.
    for site,stop,regs in (
            (0x7469325,0x7469C09,{R13:order, RSI:18}),
            (0x7420DA6,0x7420DBC,{RDI:order,R8:order+0x50})):
        captured = []
        args = bytes(range(104))
        def solver(cpu):
            sp = cpu.reg_read(x.UC_X86_REG_RSP)
            assert sp % 16 == 8
            assert cpu.reg_read(x.UC_X86_REG_RDX) == order+0x50
            if site == 0x7420DA6:
                assert cpu.mem_read(sp+0x28,len(args)) == args
            else:
                assert cpu.reg_read(R8) == frame+0x58f0
                assert unpack("<Q",cpu.mem_read(sp+0x38,8))[0] == frame+0x6b58
            address = cpu.reg_read(RCX)
            assert (address != BASE+STOCK_DRIVE) == fitted
            data = (cpu.mem_read(address,0x1c0) if fitted
                    else image.get_data(STOCK_DRIVE,0x1c0))
            captured.append(data)
        cpu,_ = run(site,[BASE+stop],{RBP:frame,**regs},
                    rows+[(stack+0x20,args)],calls={BASE+DRIVE_SOLVER:solver})
        assert cpu.reg_read(x.UC_X86_REG_RSP) == stack
        data, = captured
        steering(data, fitted)
        # Replay the real final velocity clamp for each dispatched profile,
        # including a lower cruise setting, a downhill overrun and reverse.
        for speed, target, gear in ((19., 25., 8), (25., 25., 8), (25., 12., 6), (6., 4.5, -3)):
            inputs = [(frame+0x1070,pack("<Q",order)),(order,bytes(data)),
                      (world+0x3f9,pack("<b",gear)),
                      (world+0x394,pack("<3f",.6*speed,2.,-.8*speed))]
            regs = {RBP:frame, RDI:world, xmm(0):bits(speed), xmm(1):bits(target), xmm(7):bits(target)}
            final,_ = run(0x7980679,[BASE+0x79806a6],regs,inputs)
            limit = min(speed, target, 20.1168 if fitted and gear >= 0 else target)
            same(floats(final,7), [min(target, 20.1168) if fitted and gear >= 0 else target])
            same(unpack("<3f",final.mem_read(world+0x394,12)),[.6*limit,2.,-.8*limit])
        same(unpack("<3f",data[0x104:0x110]),[radius]*3)
        same(unpack("<f",data[0x198:0x19c]),[plate_z])
        same(unpack("<f",data[0x174:0x178]),[-.1185 if fitted else -.92])
        assert data[0x40:0x60] == image.get_data(STOCK_DRIVE+0x40,32)
        tyre = unpack("<Q",data[0x70:0x78])[0]-BASE
        hillside(data,tyre,fitted)
        for i in range(10):
            axle,_,_,z = unpack("<IIff",image.get_data(tyre+24*i,16))
            same([z],[positions[axle]])
    # The helper receives a selector in R10 from either native caller.
    for site,reg in [(0x74207E7,RDI),(0x7469E71,R13)]:
        cpu,_ = run(site,[BASE+0x7971400],{reg:order},rows)
        marker = cpu.reg_read(R10)
        assert marker == (CONTACT_PROFILE_MARKER if fitted else 0)
    rows += [(stack+0x3e0,pack("<Q",marker))]
    for start,stop,registers,axle,tyre,box,centre,radii,tow in (
        (0x746A8DB,0x746A981,{R13:order,RBP:frame},R9,R10,RDI,6,13,15),
        (0x75660BA,0x7566166,{RDI:world,RSI:0,RBP:frame},R8,R9,R14,5,15,1),
        (0x7972C4F,0x7972CEF,{},R10,R11,RBX,5,12,14),
    ):
        cpu,_ = run(start,[BASE+stop],registers,rows)
        def table(reg,offset,fmt):
            return unpack(fmt,image.get_data(cpu.reg_read(reg)-BASE+offset, calcsize(fmt)))
        same(table(axle,0,"<3f"),positions)
        same(floats(cpu,tow),[plate_z])
        same(floats(cpu,centre,4),(1.38,-.1185 if fitted else -.92,1.9,1))
        same(floats(cpu,radii,4),(14000,radius,radius,radius))
        same(floats(cpu,centre-1,4),(1,42 if fitted else 34,1.9,1.9))
        reduction = (unpack("<2f",cpu.mem_read(frame+0x1480,8)) if start==0x75660BA
                     else floats(cpu,4 if start==0x746A8DB else 2,2))
        same(reduction,(1-10.88/42 if fitted else .68,.82))
        for i in range(10):
            a,_,lateral,z = table(tyre,i*24,"<IIff")
            same([z],[positions[a]])
            if fitted:
                same([abs(lateral)],[.715 if i in (3,4,7,8) else 1.062])
        solids = [table(box,i*28,"<6fI") for i in range(3)]
        same([min(b[2]-b[5] for b in solids),max(1.38+b[1]+b[4] for b in solids)],
             [-3.2,3.853] if fitted else [-5.11,2.86])
        if fitted:
            front,mid,rear = positions
            rear_group = (mid+rear)/2
            centre_z = floats(cpu,centre,2)[1]
            same([(centre_z-rear_group)/(front-rear_group)],[.42])
        else:
            assert cpu.reg_read(box) == BASE+0xB3C4208
    cpu,_ = run(0x73F5366,[BASE+0x73f538c],{RBP:frame},rows)
    same([unpack("<f",cpu.mem_read(frame+offset,4))[0] for offset in (0x6ae0,0x6be0)],
         [radius,radius])
    cpu,_ = run(0x798507F,[BASE+0x79850A9],{RBP:frame,RDI:order},rows)
    same(floats(cpu,6,2),[.19,radius])
    same(floats(cpu,9),[radius])
    if kind == 18:
        plate_y = 1.34 if fitted else 1.219
        cpu,_ = run(0x79182B4,[BASE+0x79182D4],{RDI:order},rows)
        same(floats(cpu,8,4),[plate_y,plate_z,plate_z,0])
        cpu,_ = run(0x791BA71,[BASE+0x791BA7E],{RDI:order},rows)
        same(floats(cpu,2),[plate_y])
        same(unpack("<f",pack("<I",cpu.reg_read(RAX))),[plate_z])


def wheels(fitted):
    marker = b"!GWS_SCANIA_AXLE" if fitted else b"stock_wheel_part"
    rows = [(frame+0x9e0,pack("<Q",order)),(order+0x16a,pack("<H",1)),
            (order+0x10,pack("<QQ",identifier,len(marker))), (identifier,marker)]
    for i in range(6):
        parent = (2.684,-2.86,-4.196)[i//2]
        side = -1 if i%2 else 1
        stock_x = side*(1.112 if i<2 else .932)
        cpu,_ = run(0x47F8FE9,[BASE+0x47F9003],{
            RBP:frame,R13:i+1,xmm(6):bits(stock_x),xmm(7):bits(parent),
            xmm(8):bits(parent)},rows)
        expected = (side*1.062,.55,(2.1,-1.05,-2.4)[i//2]) if fitted else (stock_x,.57,parent)
        same(unpack("<3f",cpu.mem_read(frame+0x950,12)),expected)
        cpu,_ = run(0x47F91BC,[BASE+0x47F91C4],{
            xmm(j):cpu.reg_read(xmm(j)) for j in (7,8)})
        same(floats(cpu,2,2),[.55225 if fitted else .57,.19])
        for site in (0x47F9262,0x47F92E8):
            child,_ = run(site,[BASE+site+8],{RAX:frame,RSI:0,xmm(7):bits(expected[2]-parent)})
            y = .57+unpack("<f",child.mem_read(frame+0x1c,4))[0]
            same([y],[.55225 if fitted else .57])


for name,kind,fitted in [(XT,18,True),(b"tt-64",18,False),
                         (XT,9,False),(XT.replace(b"11",b"x"),18,False)]:
    geometry(name,kind,fitted)
wheels(True)
wheels(False)
print("Scania wheel centres, radii, front load, body limits, hitch and stock fallbacks passed.")
