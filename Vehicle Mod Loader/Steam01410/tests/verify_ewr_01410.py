"""Exercise the separate EWR dealer vehicle and stock EX-25, with or without the crane and Volvo hooks.

Usage: verify_ewr_01410.py FLEET_EXE EWR_GWSVEHICLE
"""
from pathlib import Path
from struct import pack, unpack
import sys

from unicorn.x86_const import UC_X86_REG_R13 as R13, UC_X86_REG_RSI as RSI, UC_X86_REG_R15 as R15
from build_playthrough_models import EWR_MODEL, EWR_CARD, STOCK_CARD, MODEL_RESOLVER
from ewr_wheels import MARKER, validate, fixture_records
from man_lights_01410 import CURRENT, CACHE, FIXTURE_NATIVE, SELECTOR, SELECTOR_RETURN
from scania_cab_binding_01410 import CAMERA
from verify_dealer_01410 import (BASE, RAX, RBP, RBX, RCX, RDX, RDI, R8, R9, R12, RSP,
                                stack, identifier, frame, world, order, fleet, returned, run, image)
from verify_l120h_audio_01410 import index_key, decode_clip, INDEX_SITES
from vehicle_package import read_package


EWR = b"runtime-spawn-27-volvo-ewr130e"
NATIVE = (b"ex-25", b"runtime-spawn-27-ex-25", b"runtime-spawn-x-volvo-ewr130e", EWR+b"-suffix")


def identity(name, kind=0):
    return [(world + 0x2E50, pack("<QQ", fleet, 1)), (fleet + 8, pack("<QQ", identifier, len(name))),
            (identifier, name), (fleet+0x616, bytes((kind,)))]


def verify_model():
    for name in NATIVE:
        run(MODEL_RESOLVER, [BASE+MODEL_RESOLVER+8],
            {RDX: world, RCX: order, R8: 0}, identity(name))
    for name in (EWR, b"runtime-spawn-0-volvo-ewr130e"):
        state = [(world + 0x2E50, pack("<QQ", fleet, 1)),
                 (fleet + 8, pack("<QQ", identifier, len(name))), (identifier, name)]
        cpu, _ = run(MODEL_RESOLVER, [returned], {RDX: world, RCX: order, R8: 0}, state)
        path, size, scale = unpack("<QQf", cpu.mem_read(order, 20))
        assert image.get_data(path - BASE, size) == EWR_MODEL and scale == 1.0
    for site in INDEX_SITES:
        assert index_key(site, EWR_MODEL) == b"models/ex-25.glb"
        assert index_key(site, EWR_CARD) == STOCK_CARD


def verify_placement():
    for name in (*NATIVE, EWR):
        state = identity(name)
        target = returned if name == EWR else BASE+CAMERA
        cpu, _ = run(0x4484659, [target, BASE+0x448465E], {RCX: order, RDX: 0},
                     state+[(stack+0x88, pack("<Q", fleet))])
        if name == EWR:
            assert cpu.mem_read(order, 16) == pack("<I3f", 1, .733, 1.491, .139)
        cpu, _ = run(CURRENT[0][0], [BASE+FIXTURE_NATIVE], {RBP: frame, RSI: 0, R8: 0},
                     state+[(frame+0x730, pack("<Q", world))])
        assert cpu.reg_read(R8) == (0xF9 if name == EWR else 0)
        cpu, _ = run(0x3F4B338, [BASE+0x3F4B33F], {RBP: frame, R13: fleet}, state)
        expect = pack("<3f", -.725, 2.707, -.854) if name == EWR else bytes(12)
        assert cpu.mem_read(frame+0x3B0, 12) == expect
    for model in (EWR_MODEL, b"models/ex-25.glb"):
        cpu, _ = run(CACHE, [BASE+FIXTURE_NATIVE], {RBP:frame, R15:len(model), R8:0},
                     [(frame+0x7F0, pack("<Q", identifier)), (identifier, model)])
        assert cpu.reg_read(R8) == (0xF9 if model == EWR_MODEL else 0)
    cpu, _ = run(SELECTOR, [BASE+SELECTOR_RETURN], {R8:0xF9})
    lamps = fixture_records()
    assert cpu.reg_read(RDX) == 8
    assert image.get_data(cpu.reg_read(RAX)-BASE, len(lamps)) == lamps


def wheel_slots():
    # Resolve the cache from the actual installed drive hook, independent
    # of whether another controller shares its writable section.
    site = 0x74685B6
    start = site + 5 + unpack("<i", image.get_data(site + 1, 4))[0]
    code = image.get_data(start, 512)
    i = code.index(bytes.fromhex("4c8d15"))
    return BASE + start + i + 7 + unpack("<i", code[i+3:i+7])[0] - 16


def verify_wheels(cache):
    bind, render, drive = identifier + 0x80, identifier + 0x81, identifier + 0x82
    events = []

    def on_bind(cpu):
        assert [cpu.reg_read(reg) for reg in (RCX, RDX, R8, R9)] == [world, 6, order, 0]
        cpu.reg_write(RAX, drive)
        events.append("bind")

    def on_render(cpu):
        assert [cpu.reg_read(reg) for reg in (RCX, RDX, R8, R9)] == [world, fleet, 43, 70]
        assert cpu.mem_read(cpu.reg_read(RSP)+0x28, 8) == pack("<Q", cache+24)
        events.append("render")

    def on_drive(cpu):
        assert cpu.reg_read(RCX) == fleet
        events.append("drive")

    state = [(cache, pack("<QQ", bind, render)), (frame+0x420, pack("<Q", world)),
             (frame+0x3E0, pack("<QQ", order, 0)), (frame+0x3F8, pack("<Q", fleet)),
             (order+0x16A, pack("<H", 1)), (order+0x10, pack("<QQ", identifier, 16)),
             (identifier, MARKER.encode("ascii")), (fleet, pack("<Q", 6))]
    for kind, stop in ((20, 0x3C07DAB), (15, 0x3C07D93), (0, 0x3C099C4)):
        cpu, _ = run(0x3C07D88, [BASE+stop], {RBP: frame},
                     state+[(frame+0x43C, pack("<I", kind))], {bind: on_bind})
    assert events == ["bind"] and cpu.mem_read(cache+16, 8) == pack("<Q", drive)
    run(0x3C07D88, [BASE+0x3C099C4], {RBP: frame},
        state+[(identifier, bytes(16))], {bind: on_bind})
    for count, stop in ((0, 0x3F74A60), (1, 0x3F7179C)):
        cpu, _ = run(0x3F7178C, [BASE+stop], {RBP: frame, RDI: world, RBX: fleet},
                     [(fleet+0x2290, pack("<Q", count))])
        assert cpu.mem_read(frame+0x168, 8) == pack("<Q", world)
        assert cpu.mem_read(frame+8, 8) == pack("<Q", fleet)
    cpu, _ = run(0x3F749E0, [BASE+0x3F749EE], {RBP: frame, R12: order}, [
        (cache+8, pack("<Q", render)), (frame+0x168, pack("<Q", world)),
        (frame+8, pack("<Q", fleet)), (order+0x1F8, pack("<Q", 43)),
        (frame+0x18C, pack("<I", 70))], {render: on_render})
    assert cpu.mem_read(order+0x6C0, 4) == pack("<I", 70)
    for kind, name, stop in ((5, EWR, 0x74685BE), (15, EWR, 0x746D1FF),
                             *((0, name, 0x746D1FF) for name in NATIVE), (0, EWR, 0x746D908)):
        run(0x74685B6, [BASE+stop], {RAX: kind, RBP: frame, R13: fleet},
            identity(name, kind)+[(cache+16, pack("<Q", drive))], {drive: on_drive})
    assert events == ["bind", "render", "drive"]


if __name__ == "__main__":
    package = read_package(Path(sys.argv[2]))
    validate(package)
    verify_model()
    cache = wheel_slots()
    verify_wheels(cache)
    verify_placement()
    decode_clip(EWR_CARD, package.thumbnail)
    print("EWR130E dealer model, card, steering, cab, lights and exhaust isolated from stock EX-25.")
