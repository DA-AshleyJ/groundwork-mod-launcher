"""Run with scania-xt-6x4.gwsvehicle and optionally the prepared fleet EXE.

Trace the cab sightline and all lamp origins against the supplied G500 mesh.
The optional runtime check executes the actual texture and lamp selectors.
"""
from pathlib import Path
from struct import pack, unpack
import sys

from unicorn import Uc, UC_ARCH_X86, UC_MODE_64
from unicorn.x86_const import UC_X86_REG_RBP, UC_X86_REG_RDX, UC_X86_REG_RSI

STEAM = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(STEAM), str(STEAM.parent), str(STEAM.parents[1])]
from runtime.man_light_routing import LAMP_RECORD
from scania_cab_binding_01410 import EYE, read_cab_rig
from scania_lights_01410 import fixture_records
from scania_speed_display import TAG as SPEED, set_live_speed
from vehicle_package import read_package
from volvo_dash_01410 import DASH_OFFSET, SCANIA_OFFSET, PREPARE, PREPARE_SITES
from volvo_dash_draw import BYTE_COUNT, DASH_TAG, HEIGHT, TAG, WIDTH, probe_stub
from volvo_light_meshes import glb_parts, _rows, _XYZ, _INDEX


def subtract(a, b):
    return tuple(x-y for x, y in zip(a, b))


def cross(a, b):
    x, y, z = a
    i, j, k = b
    return y*k-z*j, z*i-x*k, x*j-y*i


def dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def hit(origin, direction, triangles):
    for a, b, c in triangles:
        edge, other = subtract(b, a), subtract(c, a)
        p = cross(direction, other)
        det = dot(edge, p)
        if abs(det) < 1e-10:
            continue
        start = subtract(origin, a)
        u = dot(start, p)/det
        if not 0 <= u <= 1:
            continue
        q = cross(start, edge)
        v = dot(direction, q)/det
        if 0 <= v <= 1-u and 0 < dot(other, q)/det < 1:
            return True
    return False


def check_mesh(package):
    rig = read_cab_rig(package.rig)
    assert rig.eye == EYE
    from scania_model_fit import fit_model
    model = set_live_speed(fit_model(package.model), True)
    assert SPEED in model
    doc, raw = glb_parts(model)

    def surfaces(node, material=None):
        target, = (n for n in doc["nodes"] if n["name"] == "Semi_Day_Cab_"+node)
        for primitive in doc["meshes"][target["mesh"]]["primitives"]:
            if material and doc["materials"][primitive["material"]]["name"] != material:
                continue
            coords = _rows(doc, raw, primitive["attributes"]["POSITION"], _XYZ)
            index = primitive["indices"]
            indices = _rows(doc, raw, index, _INDEX[doc["accessors"][index]["componentType"]])
            for i in range(0, len(indices), 3):
                yield tuple(coords[j] for j, in indices[i:i+3])

    wheel = tuple(surfaces("Steering_Wheel"))
    lcd = tuple(surfaces("Interior", "Scania backlit road speed"))
    assert wheel and lcd
    for x in (.606, .63, .652):
        for y in (2.32, 2.335, 2.35):
            direction = subtract((x, y, 2.79), EYE)
            assert hit(EYE, direction, lcd), "Target does not hit the instrument LCD"
            assert not hit(EYE, direction, wheel), "Wheel rim covers the speed readout"
    assert hit(EYE, (0, 0, 1.5), surfaces("Glass"))
    lamps = list(LAMP_RECORD.iter_unpack(fixture_records()))
    assert [lamp[0] for lamp in lamps] == list(range(1, 9))
    for left, right in ((1, 7), (2, 6), (3, 4), (5, 8)):
        a, b = lamps[left-1], lamps[right-1]
        assert a[1] == -b[1] and a[2:] == b[2:]
    guards = tuple(surfaces("Chassis", "XT powder-coated steel"))
    for side in (-1, 1):
        assert hit((side*.935, .980, 3.53), (0, 0, -.065), guards)
    for lamp in lamps:
        origin = lamp[1:4]
        if lamp[0] in (5, 8):
            assert hit(origin, (0, .060, 0), surfaces("Body", "Amber moulded optic"))
            assert hit(origin, (0, -.140, 0), surfaces("Body", "Plain silver metallic cab"))
        elif lamp[0] in (3, 4):
            assert hit(origin, (0, 0, .010), surfaces("Chassis", "Red tail lamp optics"))
        else:
            assert not hit(origin, (0, 0, .100), guards)
            assert hit(origin, (0, 0, -.010), surfaces("Chassis", "Clear headlamp polycarbonate"))
    print("PASS Scania wheel clearance, speed LCD, windscreen and eight lamp positions")


def check_dashboard():
    # Simulate concurrent preparation of Scania and Volvo texture handles.
    cpu = Uc(UC_ARCH_X86, UC_MODE_64)
    cpu.mem_map(0x100000, 0x10000)
    state, output, panel, slot = 0x102000, 0x103000, 0x104000, 0x105000
    cpu.mem_write(0x100000, probe_stub(0x100000, state+SCANIA_OFFSET, 0x100400, 0, 1, primary_tag=SPEED))
    cpu.mem_write(0x100400, probe_stub(0x100400, state, 0x100800, 0, 1,
                                     secondary_tag=DASH_TAG, secondary_offset=DASH_OFFSET))
    cpu.reg_write(UC_X86_REG_RDX, output)
    cpu.reg_write(UC_X86_REG_RBP, slot)
    cpu.mem_write(output+8, pack("<QQ", panel, BYTE_COUNT))
    cpu.mem_write(output+0xa0, pack("<III", WIDTH, HEIGHT, 1))
    textures = ((SPEED, SCANIA_OFFSET, 12), (DASH_TAG, DASH_OFFSET, 34), (TAG, 0, 56))
    for tag, _, handle in textures:
        cpu.mem_write(panel, tag)
        cpu.mem_write(slot+4, pack("<Q", handle))
        cpu.emu_start(0x100000, 0x100800, count=150)
    for _, offset, handle in textures:
        assert bytes(cpu.mem_read(state+offset+40, 8)) == pack("<Q", handle)
    print("PASS simultaneous Scania speed, Volvo dash and tablet registrations")


def check_runtime(exe):
    sys.argv[1] = str(exe)
    import verify_dealer_01410 as em
    from man_lights_01410 import CURRENT, FIXTURE_NATIVE, SELECTOR, SELECTOR_RETURN
    state = em.BASE+next(s.VirtualAddress for s in em.image.sections if s.Name.rstrip(b"\0")==b".voldash")
    for site, slot in PREPARE_SITES:
        inputs = [(em.order+8, pack("<QQ", em.identifier, BYTE_COUNT)),
                  (em.order+0xa0, pack("<III", WIDTH, HEIGHT, 1)),
                  (em.identifier, SPEED), (em.frame+slot+4, pack("<Q", 777))]
        cpu, _ = em.run(site, [em.BASE+PREPARE], {em.RBP: em.frame, em.RDX: em.order}, inputs)
        assert cpu.mem_read(state+SCANIA_OFFSET+40, 8) == pack("<Q", 777)
    for site, _, index in CURRENT:
        for identity, tag in ((b"runtime-spawn-2-scania-xt-6x4", 0xfa), (b"tt-64", 18),
                              (b"runtime-spawn-x-scania-xt-6x4", 18)):
            regs = {em.R8: 18, em.R14: em.world, em.RBP: em.frame, (UC_X86_REG_RSI if index == "rsi" else em.R12): 0}
            inputs = [(em.frame+0x730, pack("<Q", em.world)), (em.world+0x2e50, pack("<QQ", em.order, 1)),
                      (em.order+8, pack("<QQ", em.identifier, len(identity))), (em.identifier, identity)]
            cpu, _ = em.run(site, [em.BASE+FIXTURE_NATIVE], regs, inputs)
            assert cpu.reg_read(em.R8) == tag
    cpu, _ = em.run(SELECTOR, [em.BASE+SELECTOR_RETURN], {em.R8: 0xfa})
    records = em.image.get_data(cpu.reg_read(em.RAX)-em.BASE, cpu.reg_read(em.RDX)*LAMP_RECORD.size)
    assert records == fixture_records()
    print("PASS packaged display registration and per-instance light selection")


if __name__ == "__main__":
    check_mesh(read_package(Path(sys.argv[1])))
    check_dashboard()
    if len(sys.argv) > 2:
        check_runtime(Path(sys.argv[2]))
