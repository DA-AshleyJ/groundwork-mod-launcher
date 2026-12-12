"""Exercise the EX-25 and EWR130E audio routes on a prepared fleet.

Usage: verify_ewr_audio_01410.py FLEET_EXE EWR_GWSVEHICLE
"""
from pathlib import Path
from struct import pack
import sys

from unicorn.x86_const import (
    UC_X86_REG_R10 as R10, UC_X86_REG_R11 as R11, UC_X86_REG_R13 as R13,
    UC_X86_REG_R15 as R15, UC_X86_REG_RSI as RSI, UC_X86_REG_XMM3 as XMM3,
)
from ewr_audio_01410 import TRAVEL, TYRES, SOURCES, SITE, RESUME, GAIN_SITE, GAIN_RESUME
from l120h_audio_01410 import EWR_BANK, LOCAL_END, LOCAL_POSITION, LOCAL_DISPATCH, SLOTS
from verify_dealer_01410 import (BASE, RAX, RBP, RCX, RDX, R9, R14,
                                identifier, frame, world, order, fleet, run, image)
from verify_l120h_audio_01410 import (key_result, index_key, decode_clip, INDEX_SITES,
                                     PRELOAD_LOOKUP, WORLD_LOOKUP)
from vehicle_package import read_package


EWR = b"runtime-spawn-27-volvo-ewr130e"
NATIVE = (b"ex-25", b"runtime-spawn-27-ex-25", b"runtime-spawn-x-volvo-ewr130e", EWR+b"-suffix")
CUES = {0:SLOTS[7][1], 1:SLOTS[5][1], 4:TYRES}


def preload():
    # Each EWR voice follows the EX-25 row. Stock keys must remain in place.
    cpu,_ = run(LOCAL_END, [BASE+0x3C0DA90], {RBP:frame, R15:1, RSI:1},
                [(frame+0x797,b"\0")])
    first, last = cpu.reg_read(R15), cpu.reg_read(RSI)
    assert image.get_data(first-BASE,last-first) == bytes(CUES)
    assert cpu.mem_read(frame+0x797,1) == bytes([EWR_BANK])
    for i,cue in enumerate(CUES):
        for bank,expected in ((EWR_BANK,CUES[cue]),(0,SOURCES[cue])):
            cpu,_ = run(0x3C0DA90,[BASE+0x3C0DAA6],{RBP:frame, R15:first+i},
                        [(frame+0x797,bytes([bank]))])
            assert image.get_data(cpu.reg_read(RAX)-BASE,cpu.reg_read(RDX)) == expected
            assert cpu.mem_read(frame+0x787,1) == bytes([cue])
    run(LOCAL_END,[BASE+0x3C0D980],{RBP:frame,R15:last,RSI:last},
        [(frame+0x797,bytes([EWR_BANK]))])


def local(cache):
    # Drive each row through native dispatch up to its gain comparison.
    entries = {0:0x487B8B1, 1:0x487B9AD, 4:0x487BAE5}
    table = order+0x800
    for name in (EWR,*NATIVE):
        for bank in (0,EWR_BANK):
            for cue,entry in entries.items():
                row = pack("<fBBxx",.9,bank,cue)
                state = [(frame+0x7a0,pack("<Q",table)),(frame+0x8d0,b"\0"),
                         (frame+0x8e0,pack("<Q",order)),(table,row),
                         (order+8,pack("<QQ",identifier,len(name))),(order+0x616,b"\0"),
                         (identifier,name)]
                cpu,_ = run(LOCAL_POSITION,[BASE+0x487B78E],{RBP:frame,R9:table,R15:0},state)
                assert cpu.reg_read(RAX)==0
                regs = {RBP:frame,R15:0,RDX:order,R9:BASE+0x487B851+0x59DB993,R10:91,R11:99}
                cpu,_ = run(LOCAL_DISPATCH,[BASE+entry],regs,state)
                expected = 0 if (bank==EWR_BANK)==(name==EWR) else EWR_BANK
                assert cpu.reg_read(RAX)==expected
                assert cpu.reg_read(R10)==91 and cpu.reg_read(R11)==99 and cpu.reg_read(RDX)==order
                assert cpu.mem_read(table,8)==row
                for ready in (0,1):
                    cpu,_ = run(GAIN_SITE,[BASE+GAIN_RESUME],{**regs,XMM3:0x3f800000},
                                state+[(cache+24,pack("<I",ready))])
                    assert (cpu.reg_read(XMM3)==0)==bool(bank==EWR_BANK and cue<2 and ready)


def verify_sound(cache):
    for site in INDEX_SITES:
        assert index_key(site,TYRES)==TRAVEL
    for cue,key in CUES.items():
        assert key_result(PRELOAD_LOOKUP,0,cue,name=EWR)==SOURCES[cue]
        assert key_result(WORLD_LOOKUP,0,cue,name=EWR)==key
        for name in NATIVE:
            assert key_result(WORLD_LOOKUP,0,cue,name=name)==SOURCES[cue]
        for failure in ({"world_ptr":0},{"array_ptr":0},{"count":0},{"record_kind":15}):
            assert key_result(WORLD_LOOKUP,0,cue,name=EWR,**failure)==SOURCES[cue]
    for cue in (2,3,6):
        assert key_result(WORLD_LOOKUP,0,cue,name=EWR)==key_result(PRELOAD_LOOKUP,0,cue)
    for name in (EWR,*NATIVE):
        for ready,selected in ((0,0),(1,1),(1,0)):
            state = [(cache+24,pack("<I",ready)),(frame+0x5f8,pack("<Q",world)),
                     (world+0x3178,pack("<Q",selected)),(world+0x2E50,pack("<QQ",fleet,1)),
                     (fleet+8,pack("<QQ",identifier,len(name))),(identifier,name),
                     (order,b"\0\1\2\3\4\6")]
            cpu,_ = run(SITE,[BASE+RESUME],{RCX:order+6,RAX:order,R13:0,R14:0,RBP:frame},state)
            skip = 2 if ready and selected==0 and name==EWR else 0
            assert cpu.reg_read(RAX)==order+skip
            assert cpu.mem_read(frame+0x650,8)==pack("<Q",order+6)
    preload()
    local(cache)


if __name__=="__main__":
    from verify_ewr_01410 import wheel_slots
    verify_sound(wheel_slots())
    decode_clip(TYRES,read_package(Path(sys.argv[2])).audio["Bucket_empty_travel.wav"])
    print("EWR and EX-25 world, local, fallback, tyre sample and engine suppression passed.")
