"""Check Scania stack placement against the loaded TT-64 profile and both particle paths.

Usage: verify_scania_exhaust_01410.py PREPARED_EXE SCANIA_PACKAGE
"""
import json
from math import dist, isclose
from pathlib import Path
import re
from struct import pack, unpack_from
import sys

from unicorn.x86_const import (
    UC_X86_REG_R12 as R12, UC_X86_REG_R13 as R13, UC_X86_REG_R15 as R15,
    UC_X86_REG_XMM6 as XMM6, UC_X86_REG_XMM8 as XMM8, UC_X86_REG_XMM14 as XMM14,
)

here = Path(__file__).resolve().parent
sys.path[:0] = [str(here), str(here.parent), str(here.parents[1]), str(here.parents[2])]
from scania_exhaust_01410 import OUTLET
from vehicle_package import read_package
from verify_dealer_01410 import BASE, RBP, RDI, frame, identifier, order, run, stack


def stack_centre(model):
    size, = unpack_from("<I", model, 12)
    doc = json.loads(model[20:20+size])
    chassis = next(n for n in doc["nodes"] if n.get("name") == "Semi_Day_Cab_Chassis")
    assert not any(k in chassis for k in ("matrix", "translation", "scale", "rotation"))
    mesh = doc["meshes"][chassis["mesh"]]
    soot = next(p for p in mesh["primitives"]
                if doc["materials"][p["material"]]["name"] == "Exhaust interior soot")
    pos = doc["accessors"][soot["attributes"]["POSITION"]]
    view = doc["bufferViews"][pos["bufferView"]]
    offset = 28 + size + view.get("byteOffset", 0) + pos.get("byteOffset", 0)
    assert pos["componentType"] == 5126 and pos["type"] == "VEC3"
    lip = [unpack_from("<3f", model, offset + i * view.get("byteStride", 12)) for i in range(32)]
    assert .099 < max(v[0] for v in lip) - min(v[0] for v in lip) < .101
    assert abs(max(v[1] for v in lip) - 3.55847) < .0001
    return tuple(sum(axis)/len(lip) for axis in zip(*lip))


def stock_profile(path):
    # The executable's built-in fallback has one pipe. Steam's actual RON has two.
    text = path.read_text(encoding="utf-8-sig").split('"tt-64":', 1)[1].split('),\n    "', 1)[0]
    assert re.search(r"smoke_level:\s*5,", text)
    coords = re.findall(r'outlet_m:\s*(?:Some\()?\(([^)]+)\)', text)
    assert len(coords) == 2
    return [tuple(map(float, xyz.split(","))) for xyz in coords]


def replay(primary, secondary):
    spawn = b"runtime-spawn-137-scania-xt-6x4"
    for start, stop, reg, src, other, dst in (
        (0x3F4B32A, 0x3F4B459, R13, 0x3B0, 0x418, 0x490),
        (0x3F4CA37, 0x3F4CA70, R15, 0x1C0, 0x2F0, 0x2D0),
    ):
        for kind, name, enabled in (
            (18, spawn, True), (18, b"tt-64", False), (18, b"runtime-spawn-2-tt-64", False),
            (18, spawn+b"x", False), (18, b"runtime-spawn-x-scania-xt-6x4", False),
            (13, spawn, False), (18, b"", False),
        ):
            writes = [
                (order+8, pack("<QQ", identifier, len(name))),
                (order+0x616, bytes([kind])), (identifier, name or b"\0"),
                (frame+src, primary), (frame+other, secondary),
            ]
            cpu, _ = run(start, [BASE+stop], {RBP: frame, reg: order}, writes)
            expected = pack("<3f", *OUTLET) + primary[12:] if enabled else primary
            expected_other = secondary[:28]+b"\x02"+secondary[29:] if enabled else secondary
            assert cpu.mem_read(frame+src, 32) == expected
            assert cpu.mem_read(frame+other, 32) == expected_other
            assert cpu.mem_read(stack+0x20, 8) == pack("<Q", frame+dst)
            pair = bytes(cpu.mem_read(frame+dst, 64))
            assert pair[:29] == expected[:29]
            assert pair[32:61] == expected_other[:29]
            # Replay the real secondary particle branch on this pair. A 2 at
            # descriptor + 0x3c must skip the secondary transform altogether.
            draw, skip = BASE + 0x477D37F, BASE + 0x477D652
            _, where = run(0x477D36D, [draw, skip], {RDI: frame}, [(frame, pair)])
            assert where == (skip if enabled else draw)


def replay_smoke():
    spawn = b"runtime-spawn-137-scania-xt-6x4"
    curves = [(3, 14, .32), (12, 55, .58), (30, 150, .86), (44, 210, .94), (60, 280, 1)]
    for kind, name, scania in (
        (18, spawn, True), (18, b"tt-64", False), (18, b"runtime-spawn-2-tt-64", False),
        (18, spawn+b"x", False), (18, b"runtime-spawn-x-scania-xt-6x4", False),
        (13, spawn, False), (18, b"", False),
    ):
        for level in range(6):
            writes = [
                (order+8, pack("<QQ", identifier, len(name))),
                (order+0x616, bytes([kind])), (identifier, name or b"\0"),
                (frame+0x3EE, bytes([level])),
            ]
            cpu, _ = run(0x3F4CDB7, [BASE+0x3F4CE29], {RBP: frame, R15: order}, writes)
            expected = min(level, 1) if scania else level
            assert cpu.reg_read(R12) == expected
            assert cpu.mem_read(frame+0x3EE, 1) == bytes([level])
            for reg, value in zip((XMM6, XMM8, XMM14), curves[max(0, expected-1)]):
                scalar, = unpack_from("<f", cpu.reg_read(reg).to_bytes(16, "little"))
                assert isclose(scalar, value, abs_tol=1e-6), (name, level, scalar, value)


if __name__ == "__main__":
    truck = read_package(Path(sys.argv[2]))
    assert truck.mod_id == "scania-xt-6x4"
    assert dist(stack_centre(truck.model), OUTLET) < .00001
    pipes = stock_profile(Path(sys.argv[1]).parent / "assets" / "vehicle-exhaust.ron")
    assert dist(pipes[0], OUTLET) > .6 and dist(pipes[1], OUTLET) > 2
    replay(*(pack("<7fB3x", *xyz, 0, 1, 0, 1.02, 0) for xyz in pipes))
    replay_smoke()
    print("Scania native smoke level 1 and all six stock settings passed")
    print("Scania single outlet", OUTLET, "verified against both native paths and stock twin outlets", pipes)
