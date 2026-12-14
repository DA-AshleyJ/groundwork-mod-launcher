"""Check models, cab positions and lights against multiple coexisting EX-76 records."""
from pathlib import Path
from struct import pack, unpack
import sys

from build_playthrough_models import MODEL_RESOLVER, MACHINE_COUNT, MACHINE_POINTER, STRIDE
from man_lights_01410 import FIXTURE_NATIVE
from scania_cab_binding_01410 import EX76_CAMERA_PIVOT_Y, CAMERA
from vehicle_package import read_package
from excavator_rig import read_rig
from unicorn.x86_const import UC_X86_REG_RSI as RSI
from verify_dealer_01410 import (BASE, RCX, RDX, R8, RBP, RAX, stack,
                                 frame, identifier, world, fleet, returned, run, image)


def mixed_routing(packages):
    models = (
        ("volvo-ec530el", b"models/v0530.glb", 0xfd),
        ("fellward-f46x", b"models/fw46x.glb", 0xf6),
        ("volvo-ec950el", b"models/v0950.glb", 0xfc),
        ("fellward-f30x", b"models/fw30x.glb", 0xf7),
        ("stock", None, 25),
    )
    writes = [(world+MACHINE_POINTER, pack("<Q",fleet)), (world+MACHINE_COUNT, pack("<Q",len(models)))]
    for idx, (key, _, _) in enumerate(models):
        spawn = f"runtime-spawn-{104+idx}-{key}".encode()
        ptr = identifier+128*idx
        entry = fleet+STRIDE*idx
        writes.extend(((ptr,spawn), (entry+8,pack("<QQ",ptr,len(spawn))), (entry+0x616,b"\x19")))
    for idx, (key, model, light) in enumerate(models):
        entry = fleet+STRIDE*idx
        cpu, stop = run(MODEL_RESOLVER, [returned,BASE+MODEL_RESOLVER+8],
                        {RCX:frame,RDX:world,R8:idx},writes)
        if model:
            assert stop == returned
            ptr,size = unpack("<QQ",cpu.mem_read(frame,16))
            assert image.get_data(ptr-BASE,size) == model,key
        else:
            assert stop == BASE+MODEL_RESOLVER+8
        cpu,_ = run(0x476E6D9, [BASE+FIXTURE_NATIVE],{RBP:frame,RSI:idx,R8:25},
                    writes+[(frame+0x730,pack("<Q",world))])
        assert cpu.reg_read(R8) == light,key
        if key != "volvo-ec530el":
            cpu,stop = run(0x4484659,[BASE+0x448465e, BASE+CAMERA],{RDX:25,RCX:frame},
                           writes+[(stack+0x88,pack("<Q",entry))])
            if model:
                vehicle = read_package(packages/(key+".gwsvehicle"))
                x,y,z = read_rig(vehicle.rig,key)["cameras"]["cabin"]
                assert stop == BASE+0x448465e and cpu.reg_read(RAX)==frame
                assert cpu.mem_read(frame,16) == pack("<I3f",1,x,y-EX76_CAMERA_PIVOT_Y,z),key
            else:
                assert stop == BASE+CAMERA
        print("PASS",key,model,hex(light))


if __name__ == "__main__":
    mixed_routing(Path(sys.argv[2]))
