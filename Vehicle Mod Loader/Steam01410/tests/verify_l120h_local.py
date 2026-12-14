"""Exercise native WL-19 fallback and exact L120H readiness in a prepared fleet.

Usage: verify_l120h_local.py FLEET_EXE L120H_PACKAGE
"""
from pathlib import Path
from struct import pack, unpack
import sys

from unicorn.x86_const import UC_X86_REG_R13 as R13, UC_X86_REG_R15 as R15, UC_X86_REG_XMM3 as XMM3
from verify_dealer_01410 import (BASE, RAX, RBP, RCX, R14, frame, identifier,
                                fleet, world, order, image, run)
from verify_l120h_audio_01410 import PRELOAD_LOOKUP, key_result
from l120h_audio_01410 import for_model, loader_recordings
from volvo_audio_cues_01410 import SITE, RESUME, GAIN_SITE, GAIN_RESUME
from vehicle_package import read_package


def ready_pointer(site):
    # The truck and both loader checks reference the same shared callback slot via
    # lea r11,[rip+disp32] / mov rax,[r11] in the generated guard.
    addr=site+5+unpack("<i",image.get_data(site+1,4))[0]
    code=image.get_data(addr,4096)  # The third mixer guard extends past 2 KiB.
    slots=[]
    for i in range(len(code)-10):
        if code[i:i+3]==b"\x4c\x8d\x1d" and code[i+7:i+10]==b"\x49\x8b\x03":
            slots.append(BASE+addr+i+7+unpack("<i",code[i+3:i+7])[0])
    count = 3 if (Path(sys.argv[1]).parent / "q52.pcm").exists() else 2
    assert len(slots)>count and len(set(slots[:count]))==1 and slots[count]+8==slots[0], slots
    return slots[0]


def verify(kind, suffix, stream):
    callback=identifier+0x100
    ready=ready_pointer(GAIN_SITE)
    assert ready_pointer(SITE)==ready
    valid = b"runtime-spawn-74-" + suffix
    other = b"dunfell-q52" if kind == 15 else b"volvo-l120h"
    for name in (valid, b"runtime-spawn-74-wl-19", b"runtime-spawn-q-" + suffix,
                 valid + b"-extra", b"runtime-spawn-74-" + other):
        for live in (0,1,2,3):
            selected=name==valid and live==stream
            calls={callback:lambda cpu:cpu.reg_write(RAX,live)}
            state=[(ready,pack("<Q",callback)),(frame+0x8d0,bytes([kind])),
                   (frame+0x7a0,pack("<Q",order)),(frame+0x8e0,pack("<Q",fleet)),
                   (frame+0x5f8,pack("<Q",world)),(world+0x2e50,pack("<QQ",fleet,1)),
                   (fleet+8,pack("<QQ",identifier,len(name))),(fleet+0x616,bytes([kind])),
                   (identifier,name)]
            for cue in (7,5,2,3,4):
                regs={RBP:frame,R15:0,XMM3:0x3f800000}
                cpu,_=run(GAIN_SITE,[BASE+GAIN_RESUME],regs,
                          state+[(order,pack("<fBBxx",.7,kind,cue))],calls)
                assert (cpu.reg_read(XMM3)==0)==(selected and cue!=4), (name,live,cue)
            for active in (0,1):
                regs={RBP:frame,R13:0,R14:kind,RCX:4,RAX:order}
                cpu,_=run(SITE,[BASE+RESUME],regs,
                          state+[(world+0x3178,pack("<Q",active))],calls)
                assert cpu.reg_read(RAX)==order
                assert cpu.reg_read(RCX)==order+(0 if selected and not active else 4)


if __name__=="__main__":
    package=read_package(Path(sys.argv[2]))
    loader=loader_recordings(package)
    assert loader and loader==(Path(sys.argv[1]).parent/"l120h.pcm").read_bytes()
    for cue,(_,stock,_) in for_model(package).items():
        assert key_result(PRELOAD_LOOKUP,15,cue)==stock
    verify(15, b"volvo-l120h", 2)
    if (Path(sys.argv[1]).parent / "q52.pcm").exists():
        verify(29, b"dunfell-q52", 3)
        print("PASS Q52 cab and exterior routing, wrong seat and unavailable mixer fallback.")
    print("PASS L120H four recording streams, WL-19 bank, active/world routing, output loss and fallback.")
