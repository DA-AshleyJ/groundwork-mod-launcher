"""Emulate MAN Equipment, native hitch ownership checks and seating in Unicorn.

Only platform operations (window focus, memcpy, scalar math) are substituted.
The loaded executable supplies the stock socket, gates, owner and mode writes.
Optional --baseline demonstrates the old preview rejection on the same fixture.
"""
from math import atan2, cos, hypot, sin
from struct import pack, unpack
import sys

from unicorn.x86_const import (
    UC_X86_REG_RSI as RSI, UC_X86_REG_R13 as R13, UC_X86_REG_RDI as RDI,
    UC_X86_REG_XMM0 as X0, UC_X86_REG_XMM1 as X1,
    UC_X86_REG_XMM8 as X8, UC_X86_REG_XMM9 as X9, UC_X86_REG_XMM11 as X11,
)
from preserve_mod_hitches import SITES
from man_drag_equipment_01410 import (
    OFFER_FRAME, OFFER_PRIMARY, OFFER_STEERING, OFFER_VEHICLE, OFFER_WORLD, REQUEST_WORLD,
)
from man_drawbar_01410 import (
    DRAWBAR_ID, DRAWBAR_PREFIX, HITCH_FUNCTION, LEGACY_ID, MAN_ID,
    NATIVE_HITCH_ACTION, OFFER_HITCH_RECORD, SELECTED_VEC,
)
from pto_equipment_runtime_01410 import TICK_SITE, WORLDFRAME
from verify_dealer_01410 import (
    BASE, RAX, RBP, RBX, RCX, RDX, RSP, R8, R9, R12,
    delivery_flag, fleet, frame, identifier, image, returned, run, stack, world,
)

STATE = delivery_flag + 0x20
ACTOR = fleet + 0x1800
OWNER = 2
TRUCK_BASE = ACTOR - OWNER * 0x620
DRAG = fleet
VECTOR = frame + 0x1500
NUMBERED = DRAWBAR_PREFIX + b"47"
# Level fixture: calibrated MAN socket Z=-4.74 and drawbar offset Z=+5.278.
PARKED_Z = -10.018


def f32(value):
    return pack("<f", value)


def bits(value):
    return int.from_bytes(f32(value), "little")


def float_reg(cpu, reg):
    return unpack("<f", (cpu.reg_read(reg) & 0xffffffff).to_bytes(4, "little"))[0]


def math_call(fn, arity):
    def apply(cpu):
        cpu.reg_write(X0, bits(fn(*(float_reg(cpu, r) for r in (X0, X1)[:arity]))))
    return apply


def copy(cpu):
    dst, src, length = (cpu.reg_read(r) for r in (RCX, RDX, R8))
    cpu.mem_write(dst, bytes(cpu.mem_read(src, length)))
    cpu.reg_write(RAX, dst)


CALLS = {
    BASE+0x9474850: copy,
    BASE+0x94748b0: math_call(sin, 1),
    BASE+0x94748da: math_call(cos, 1),
    BASE+0x94748c8: math_call(hypot, 2),
    BASE+0x94748ce: math_call(atan2, 2),
}


def focus_calls():
    def window(cpu):
        cpu.mem_write(cpu.reg_read(RDX), pack("<I", 881))
        cpu.reg_write(RAX, 1)

    names = {
        b"GetForegroundWindow": lambda c: c.reg_write(RAX, 650),
        b"GetCurrentProcessId": lambda c: c.reg_write(RAX, 881),
        b"GetWindowThreadProcessId": window,
        b"GetAsyncKeyState": lambda c: c.reg_write(RAX, 0),
        b"GroundworkHookliftPtoView": lambda c: c.reg_write(RAX, 0),
    }
    callbacks, writes = CALLS.copy(), []
    for dll in image.DIRECTORY_ENTRY_IMPORT:
        for sym in dll.imports:
            if sym.name in names:
                cb = frame + 0x1f00 + 16 * len(writes)
                callbacks[cb] = names[sym.name]
                writes.append((sym.address, pack("<Q", cb)))
    assert len(writes) == len(names)
    return callbacks, writes


def fixture(x=0, z=0, *, height=0, yaw=0, speed=0, trailer_speed=0, owned=0,
            owner=OWNER, mode=0, driver=MAN_ID, trailer=NUMBERED, actor_kind=9,
            raised=0, parked=True, mounted=False):
    values = [
        (stack+8, pack("<Q", returned)), (frame+WORLDFRAME, pack("<Q", world)),
        (frame+0xd20, pack("<Q", world)), (world+0x3168,pack("<Q", 113)),
        (world+0x3178, pack("<Q", OWNER)), (world+0x2e50, pack("<QQ", TRUCK_BASE, OWNER+1)),
        (world+0x29f8, pack("<QQ", DRAG, 1)),
        (ACTOR+8, pack("<QQ", identifier, len(driver))), (identifier, driver),
        (ACTOR+0x616, bytes([actor_kind])), (ACTOR+0x607, bytes([parked])),
        (ACTOR+0x5b4, f32(speed)), (VECTOR, pack("<QQQ", 1, DRAG, 1)),
        (DRAG, pack("<QQ", owned, owner)),
        (DRAG+0x48, pack("<QQ", identifier+0x400, len(trailer))), (identifier+0x400, trailer),
        (DRAG+0x194, f32(trailer_speed)),
        (DRAG+0x1ac, pack("<7f", 0, 0, 0, 1, x, height, PARKED_Z+z)),
        (DRAG+0x1e0,pack("<2f", yaw, raised)),
        (DRAG+0x230,b"\x01"), (DRAG+0x232,bytes([mode])),
    ]
    if mounted:
        tipper = DRAG + 0x238
        name = b"runtime-man-hooklift-tipper-0"
        values += [(world+0x2a00,pack("<Q",2)), (tipper,pack("<QQ",1,OWNER)),
                   (tipper+0x48,pack("<QQ",identifier+0x600,len(name))),
                   (identifier+0x600,name), (tipper+0x232,b"\x02")]
    return values


def retained(**parameters):
    """Run the three ownership checks skipped by the inner seating loop."""
    results = []
    for site in SITES:
        yes = BASE + (site.admit or site.address + len(site.original))
        registers = {RAX:OWNER*0x620, RDX:9, RSI:DRAG, R9:TRUCK_BASE, R12:TRUCK_BASE}
        if site.admit:
            registers = {RAX:9, RDI:TRUCK_BASE, RSI:OWNER+1, R13:DRAG}
        _, stop = run(site.address, [yes, BASE+site.reject], registers, fixture(**parameters))
        results.append(stop == yes)
    return results


def outcome(cpu):
    owned, owner = unpack("<QQ", cpu.mem_read(DRAG, 16))
    return owned, owner, cpu.mem_read(DRAG+0x232,1)[0]


def equipment(*, request=0, ask_owner=OWNER+1, **parameters):
    vals=fixture(**parameters)
    vals += [(STATE+REQUEST_WORLD, pack("<QQB", world, ask_owner, request))]
    callbacks,writes=focus_calls()
    cpu,_=run(TICK_SITE,[BASE+TICK_SITE+7],{RBP:frame},vals+writes,callbacks,limit=35_000)
    primary=cpu.mem_read(STATE+OFFER_PRIMARY,1)[0]
    secondary=cpu.mem_read(STATE+OFFER_STEERING,1)[0]
    # Empty MAN reserves primary for PTO. Check the actual hitch sector too.
    offer = secondary if primary == 5 and secondary in (1, 2) else (0 if primary == 5 else primary)
    if not parameters and not request and "--baseline" not in sys.argv:
        assert (primary, secondary) == (5, 1), (primary, secondary)
    assert cpu.mem_read(STATE+SELECTED_VEC,8) == bytes(8), "candidate leaked out of native scope"
    return offer, outcome(cpu)


def native(*, bound=False, **parameters):
    vals=fixture(**parameters)
    if bound:
        vals += [
            (STATE+OFFER_WORLD, pack("<Q",world)), (STATE+OFFER_VEHICLE, pack("<Q",OWNER+1)),
            (STATE+OFFER_FRAME,pack("<Q",113)),(STATE+OFFER_HITCH_RECORD,pack("<Q",DRAG)),
        ]
        site, stops, rsp = NATIVE_HITCH_ACTION, [BASE+NATIVE_HITCH_ACTION+5], stack
    else:
        vals += [(STATE+SELECTED_VEC,pack("<Q",VECTOR))]
        site, stops, rsp = HITCH_FUNCTION, [returned], stack+8
    cpu,_=run(site,stops,{RSP:rsp,RBP:frame,RCX:VECTOR,RDX:OWNER,R8:TRUCK_BASE,R9:OWNER+1},
              vals,CALLS,limit=15_000)
    if bound:
        assert cpu.mem_read(STATE+SELECTED_VEC,8)==bytes(8)
    return outcome(cpu)


def native_seats(x,z):
    """Drive the unmodified mode-1 solver branch until completion, not the renderer."""
    mode, speed, truck_x, truck_z = 1,0,0,0
    for ticks in range(1, 300):
        vals=fixture(x=x,z=z,owned=1,mode=mode,speed=speed)
        vals.append((ACTOR+0x594,pack("<3f",truck_x,0,truck_z)))
        regs={RBP:frame,RBX:OWNER+1,RSI:DRAG,R12:TRUCK_BASE,R8:1,
              X8:bits(x),X9:bits(PARKED_Z+z),X11:bits(1)}
        cpu,_=run(0x7914d6d,[BASE+0x7914ffe],regs,vals,CALLS,limit=5000)
        truck_x,_,truck_z=unpack("<3f",cpu.mem_read(ACTOR+0x594,12))
        speed=unpack("<f",cpu.mem_read(ACTOR+0x5b4,4))[0]
        owned,owner,mode=outcome(cpu)
        assert (owned, owner)==(1,OWNER)
        if mode==2:
            assert hypot(truck_x-x,truck_z-z)<0.003 and speed==0
            return ticks
    raise AssertionError((x,z,truck_x,truck_z,mode))


if __name__ == "__main__":
    image.parse_data_directories(directories=[1])
    unowned=(0,OWNER,0)
    assert equipment()==(1,unowned)
    assert native()==(1,OWNER,2)
    if "--baseline" in sys.argv[2:]:
        assert equipment(x=0.5)==(0,unowned)     # old Equipment mode-2 gate
        assert native(x=0.5)==(1,OWNER,1)         # native already supports seating
        assert native(x=1.49)==(1,OWNER,1)        # native default is 1.50 m per axis
        print("Baseline: half-metre Equipment rejection despite real native pending hitch")
        raise SystemExit

    for mode in (1,2):
        assert all(retained(owned=1,mode=mode))
        assert not any(retained(owned=0,mode=mode))
        assert not any(retained(owned=1,mode=mode,driver=b"stock-truck"))
        assert not any(retained(owned=1,mode=mode,trailer=b"runtime-man-hooklift-drawbar-bad"))
    for mode in (0,3,4,5):
        assert not any(retained(owned=1,mode=mode))
    assert equipment(mounted=True, z=-.25) == (1,unowned)
    assert equipment(mounted=True, z=-.25, request=1) == (0,(1,OWNER,1))
    assert equipment(mounted=True, owned=1, mode=2) == (2,(1,OWNER,2))
    assert equipment(mounted=True, owned=1, mode=2, request=2) == (0,unowned)

    for dx,dz in ((1,0),(-1,0),(0,.99),(0,-.99),(.99,.99),(-.99,-.99)):
        assert equipment(x=dx,z=dz)==(1,unowned), (dx,dz,equipment(x=dx,z=dz))
        assert equipment(x=dx,z=dz,request=1)==(0,(1,OWNER,1)), (dx,dz)
        assert native(x=dx,z=dz,bound=True)==(1,OWNER,1), (dx,dz)
    for dx,dz in ((1.01,0),(-1.01,0),(0,1.01),(0,-1.01)):
        assert equipment(x=dx,z=dz,request=1)==(0,unowned), (dx,dz)
        assert native(x=dx,z=dz,bound=True)==unowned, (dx,dz)

    assert equipment(x=.5,request=1,trailer=DRAWBAR_ID)==(0,(1,OWNER,1))
    assert equipment(x=.5,trailer=LEGACY_ID)==(0,unowned)
    assert equipment(x=.5,trailer=b"runtime-man-hooklift-drawbar-bad")== (0,unowned)
    assert equipment(x=.5,driver=b"stock-truck")== (0,unowned)
    assert equipment(x=.5,request=1,ask_owner=1)==(1,unowned)
    assert equipment(x=.5,request=1,speed=.10)==(0,unowned)
    assert equipment(x=.5,request=1,raised=.25)==(0,unowned)
    assert equipment(x=.5,request=1,owned=1,owner=1,mode=2)==(0,(1,1,2))
    for k in ({"height":.85},{"yaw":1.7},{"trailer_speed":1.1}):
        assert equipment(x=.5,request=1,**k)==(0,unowned)
        assert native(x=.5,bound=True,**k)==unowned

    # Direct native stock class and non-MAN trailer still use original 1.50 m
    # bypassing only the isolation adapter's custom ID check, not native code.
    assert native(x=1.2,trailer=LEGACY_ID)==(1,OWNER,1)
    assert equipment(request=2,owned=1,mode=1)==(0,unowned)
    assert equipment(request=2,owned=1,mode=2)==(0,unowned)
    print("Emulated Equipment offers with and without a tipper, hitch entry points, ownership gates, "
          "limits and stock fallback passed; native mode-1 solver seated 1 m/diagonal approaches in "
          f"{native_seats(1,0)}/{native_seats(-.99,.99)} fixture steps")
