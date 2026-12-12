"""Run with PREPARED_EXE and the L120H package. No saves or game launch."""
from pathlib import Path
from struct import pack
import sys

from unicorn.x86_const import (
    UC_X86_REG_R10 as R10, UC_X86_REG_R11 as R11, UC_X86_REG_R15 as R15,
    UC_X86_REG_RSI as RSI,
)
from verify_dealer_01410 import BASE, RAX, RBP, RCX, RDX, R9, frame, identifier, image, order, run
from l120h_audio_01410 import LOCAL_END, LOCAL_POSITION, LOCAL_DISPATCH, for_model
from vehicle_package import read_package


def preload(clips):
    # Continue from the end of the normal WL-19 pass. The next cue must be the
    # first private one, not another stock row or the following machine kind.
    cpu, _ = run(LOCAL_END, [BASE+0x3C0DA90], {RBP:frame, R15:1, RSI:1},
                 [(frame+0x797, b"\x0f")])
    start = cpu.reg_read(R15)
    end = cpu.reg_read(RSI)
    assert end-start == len(clips)
    assert cpu.mem_read(frame+0x797, 1) == b"\x1c"
    for i in range(end-start):
        cue = image.get_data(start+i-BASE,1)[0]
        expected, stock, _ = clips[cue]
        for bank, key in ((28,expected),(15,stock)):
            cpu,_ = run(0x3C0DA90,[BASE+0x3C0DAA6],{RBP:frame, R15:start+i},
                        [(frame+0x797,bytes([bank]))])
            assert cpu.mem_read(frame+0x787,1) == bytes([cue])
            assert image.get_data(cpu.reg_read(RAX)-BASE,cpu.reg_read(RDX)) == key
    for kind in (13,18,25,28,30):
        run(LOCAL_END,[BASE+0x3C0D980],{RBP:frame,R15:end,RSI:end},
            [(frame+0x797,bytes([kind]))])
    run(LOCAL_END,[BASE+0x3C0DA90],{RBP:frame,R15:start,RSI:end},
        [(frame+0x797,b"\x0f")])


def dispatch(clips):
    # Both banks must be spatialised against the same real kind-15 loader.
    # Pass through the native cue switch and check its original compare input.
    spawn = b"runtime-spawn-14-volvo-l120h"
    entries = {2:0x487B9EC,3:0x487BA75,5:0x487BB22,7:0x487BC4F}
    table=order+0x800
    jump_table=BASE+0x487B851+0x59DB993
    for name, private in ((spawn,True),(b"runtime-spawn-900-volvo-l120h",True),
                          (b"wl-19",False),(spawn+b"x",False),(b"",False),
                          (b"runtime-spawn-x-volvo-l120h",False)):
        for bank in (15,28):
            for cue in entries:
                row = pack("<fBBxx",.9,bank,cue)
                state = [(frame+0x7a0,pack("<Q",table)),(frame+0x8d0,b"\x0f"),
                         (frame+0x8e0,pack("<Q",order)),
                         (order+8,pack("<QQ",identifier,len(name))),(order+0x616,b"\x0f"),
                         (identifier,name or b"\0"),(table,row)]
                cpu,_ = run(LOCAL_POSITION,[BASE+0x487B78E],{RBP:frame,R9:table,R15:0},state)
                assert cpu.reg_read(RAX)==15
                registers={RBP:frame,R15:0,RDX:order,R9:jump_table,R10:91,R11:99}
                cpu,_ = run(LOCAL_DISPATCH,[BASE+entries[cue]],registers,state)
                select_private = private and cue in clips
                expected = 15 if (bank==28)==select_private else 28
                assert cpu.reg_read(RAX)==expected
                assert cpu.reg_read(R10)==91 and cpu.reg_read(R11)==99
                assert cpu.reg_read(RDX)==order and cpu.mem_read(table,8)==row


if __name__=="__main__":
    clips=for_model(read_package(Path(sys.argv[2])))
    assert clips
    preload(clips)
    dispatch(clips)
    print("L120H private and native WL-19 preload passes, spatialisation and gain selection passed.")
