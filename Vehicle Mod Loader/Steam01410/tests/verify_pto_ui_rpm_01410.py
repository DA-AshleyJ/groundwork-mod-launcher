"""Native UI-blocking and active-machine RPM fixture."""
from struct import pack

from unicorn.x86_const import (
    UC_X86_REG_R12 as R12, UC_X86_REG_RSI as RSI,
    UC_X86_REG_XMM0 as XMM0, UC_X86_REG_XMM3 as XMM3,
    UC_X86_REG_XMM8 as XMM8, UC_X86_REG_XMM15 as XMM15,
)

from pto_equipment_runtime_01410 import JOURNAL_ORIGINAL, JOURNAL_SITE, RPM_DRIVER, RPM_SITES, UI_GATE
from verify_dealer_01410 import BASE, RAX, RBP, RCX, RDX, fleet, frame, identifier, image, run

parts={s.Name.rstrip(b"\0"):s for s in image.sections}
phase=BASE+parts[b".ptodata"].VirtualAddress
state=BASE+parts[b".gdstate"].VirtualAddress+0x20
engine=phase+0x180
view=phase+0x3e0

for site,signature,blocked,_ in UI_GATE:
    cpu,_=run(site,[BASE+site+len(bytes.fromhex(signature))],{RSI:fleet,RBP:frame,R12:0x7766},[
        (fleet+0x10,pack("<Q",identifier)),(fleet+0x1c,pack("<I",33)),
        (view+16,bytes((1-blocked,1))),
    ])
    assert cpu.mem_read(view+16,2)==bytes((blocked,1))
    if blocked:
        assert cpu.reg_read(RAX)==33 and cpu.reg_read(RCX)==identifier
    else:
        assert cpu.mem_read(frame+0x28e8,8)==pack("<Q",0x7766)

for journal in (0,1):
    cpu,_=run(JOURNAL_SITE,[BASE+JOURNAL_SITE+len(bytes.fromhex(JOURNAL_ORIGINAL))],
              {RBP:frame,R12:0x7766,RDX:journal},[(view+16,bytes((1,1-journal)))])
    assert cpu.mem_read(view+16,2)==bytes((1,journal))
    assert cpu.mem_read(frame+0x220,8)==pack("<Q",0x7766)
    assert cpu.reg_read(RDX)==journal

intreg={"rcx":RCX,"rdx":RDX,"rsi":RSI,"r12":R12}
floatreg={"xmm0":XMM0,"xmm3":XMM3,"xmm8":XMM8,"xmm15":XMM15}
for site,signature,driver,float_name,_,telemetry in RPM_SITES:
    for same,parked,speed,floor,expected in (
        (True,True,0,1200,1200),(True,False,0,1200,700),
        (True,True,.2,1200,700),(True,True,-.2,1200,700),
        (True,True,0,2000,700),(True,True,0,0,700),
        (False,True,0,1200,700),
    ):
        cpu,_=run(site,[BASE+site+len(bytes.fromhex(signature))],
                  {intreg[driver]:fleet,RAX:fleet+0x3b0,RBP:frame},[
            (state+RPM_DRIVER,pack("<Q",fleet if same else fleet+0x620)),
            (fleet+0x607,bytes((parked,))),(fleet+0x5b4,pack("<f",speed)),
            (fleet+0x3b0,pack("<f",700)),(engine,pack("<f",floor)),
        ])
        assert cpu.reg_read(floatreg[float_name])&0xffffffff==int.from_bytes(pack("<f",expected),"little")
        assert cpu.mem_read(engine+telemetry,4)==pack("<f",expected if same else 0)
        assert cpu.reg_read(RAX)==fleet+0x3b0
print("Native journal/UI branches and all four active-driver RPM outputs pass")
