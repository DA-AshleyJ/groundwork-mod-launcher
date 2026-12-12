"""Exercise the EC950EL display bridge alone and alongside the EC530EL.

Usage: verify_ec950_display_routes.py VOLVO_EC950EL.gwsvehicle [FLEET_EXE]
"""
from io import BytesIO
import json
from pathlib import Path
from struct import pack, unpack
import sys
from zipfile import ZipFile

from PIL import Image
from unicorn import Uc, UC_ARCH_X86, UC_MODE_64
from unicorn.x86_const import (
    UC_X86_REG_RBP, UC_X86_REG_RCX, UC_X86_REG_RDX, UC_X86_REG_R8, UC_X86_REG_R9, UC_X86_REG_RSP,
)

steam = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(steam/"EC530EL"), str(steam), str(steam.parent), str(steam.parents[1])]
import mirror_bridge as bridge
from volvo_dash_01410 import PREPARE, PREPARE_SITES, SCHEDULER_SITE
from volvo_dash_draw import BYTE_COUNT, WIDTH, HEIGHT, RESOURCE_READ


def tags(display):
    return ((bytes.fromhex(display["instrument_tag"]), bridge.EC950_INSTRUMENT_RECORD),
            (bytes.fromhex(display["rear_tag"]), bridge.EC950_REAR_RECORD),
            (bridge.EC950_LEFT_TAG, bridge.EC950_LEFT_RECORD),
            (bridge.EC950_RIGHT_TAG, bridge.EC950_RIGHT_RECORD))


def check_model(package):
    with ZipFile(package) as z:
        display = json.loads(z.read("excavator.rig.json"))["cabin_display"]
        model = z.read("model.glb")
    size, = unpack("<I", model[12:16])
    gltf = json.loads(model[20:20+size])
    binary = memoryview(model)[28+size:]
    found = []
    for image in gltf["images"]:
        view = gltf["bufferViews"][image["bufferView"]]
        start = view.get("byteOffset", 0)
        with Image.open(BytesIO(binary[start:start+view["byteLength"]])) as im:
            if im.size == (WIDTH, HEIGHT):
                found.append(im.convert("RGBA").tobytes()[:16])
    for tag, _ in tags(display):
        assert found.count(tag) == 1, tag.hex()
    print("PASS EC950EL four distinct instrument, rear and mirror textures")
    return display


def check_bridge(display, shared):
    state, code = 0x200000, 0x100000
    stack, panel, output = 0x400000, 0x410000, 0x411000
    cpu = Uc(UC_ARCH_X86, UC_MODE_64)
    cpu.mem_map(code, 0x2000)
    cpu.mem_map(state, (bridge.EC950_SIZE+0xfff) & ~0xfff)
    cpu.mem_map(stack-0x1000, 0x20000)
    cpu.reg_write(UC_X86_REG_RDX, output)
    cpu.reg_write(UC_X86_REG_RBP, stack)
    cpu.mem_write(output+8, pack("<QQ", panel, BYTE_COUNT))
    cpu.mem_write(output+0xa0, pack("<III", WIDTH, HEIGHT, 1))
    cpu.mem_write(code, bridge.prepare(code, state, code+0x1000, 0, 1, ec530=shared, ec950=display))
    surfaces = list(tags(display))
    if shared:
        surfaces.extend(zip(bridge.TAGS+(bridge.REAR_TAG,),
                            (0, bridge.LEFT_RECORD, bridge.RIGHT_RECORD, bridge.REAR_RECORD), strict=True))
    for i, (tag, _) in enumerate(surfaces, 1):
        cpu.mem_write(panel, tag)
        cpu.mem_write(stack+4, pack("<Q", i))
        cpu.emu_start(code, code+0x1000, count=250)
    for i, (_, offset) in enumerate(surfaces, 1):
        assert cpu.mem_read(state+offset+40, 8) == pack("<Q", i)
    # RESOURCE_READ is an ordinary native call. Return immediately and
    # inspect the four Win64 registers on entry to ec950_all_displays.
    callback = code+0x1100
    scheduler = code+0x1300
    assert bridge.EC950_LEFT_IMAGE + BYTE_COUNT == bridge.EC950_RIGHT_IMAGE
    assert bridge.EC950_RIGHT_IMAGE + BYTE_COUNT == bridge.EC950_SIZE
    cpu.mem_write(state+bridge.EC950_PROC, pack("<Q", callback))
    cpu.mem_write(scheduler, bytes(bridge.schedule_mirrors(scheduler, 0, state, (), ec530=shared, ec950=True)))
    cpu.mem_map(RESOURCE_READ & ~0xfff, 0x1000)
    cpu.mem_write(RESOURCE_READ, b"\xc3")
    cpu.reg_write(UC_X86_REG_RSP, stack)
    cpu.emu_start(scheduler, callback, count=100)
    verify_callback(cpu, state)
    print("PASS display scheduler and registration", "mixed" if shared else "EC950EL only")


def verify_callback(cpu, state):
    regs = UC_X86_REG_RCX, UC_X86_REG_RDX, UC_X86_REG_R8, UC_X86_REG_R9
    offsets = (bridge.EC950_INSTRUMENT_IMAGE, bridge.EC950_REAR_IMAGE, bridge.EC950_FRAME,
               bridge.EC950_LEFT_IMAGE)
    assert tuple(cpu.reg_read(reg)-state for reg in regs) == offsets


def check_fleet(exe, display):
    sys.argv[1] = str(exe)
    import verify_dealer_01410 as em
    for site, slot in PREPARE_SITES:
        ins = em.image.get_data(site, 5)
        assert ins[0] == 0xe8
        hook = site+5+unpack("<i", ins[1:])[0]
        lea = em.image.get_data(hook, 7)
        assert lea[:3] == bytes.fromhex("488d05")
        state = em.BASE+hook+7+unpack("<i", lea[3:])[0]
        for tag, offset in tags(display):
            inputs = [(em.order+8, pack("<QQ", em.identifier, BYTE_COUNT)),
                      (em.order+0xa0, pack("<III", WIDTH, HEIGHT, 1)),
                      (em.identifier, tag), (em.frame+slot+4, pack("<Q", 777))]
            cpu, _ = em.run(site, [em.BASE+PREPARE], {em.RBP: em.frame, em.RDX: em.order}, inputs)
            assert cpu.mem_read(state+offset+40, 8) == pack("<Q", 777)
    cpu, _ = em.run(SCHEDULER_SITE, [em.identifier], {em.RCX: em.order},
                    [(state+bridge.EC950_PROC, pack("<Q", em.identifier))],
                    {em.BASE+RESOURCE_READ: lambda cpu: None})
    verify_callback(cpu, state)
    print("PASS fleet executable EC950EL texture registration and callback ABI")


if __name__ == "__main__":
    display = check_model(Path(sys.argv[1]))
    for shared in (False, True):
        check_bridge(display, shared)
    if len(sys.argv)>2:
        check_fleet(Path(sys.argv[2]), display)
