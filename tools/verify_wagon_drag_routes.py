"""Exercise the generated hitch dispatcher against native-shaped fleet records."""

from pathlib import Path
from struct import pack, pack_into, unpack
import sys

import pefile
from unicorn import Uc, UC_ARCH_X86, UC_MODE_64, UC_HOOK_CODE, UC_HOOK_MEM_UNMAPPED
from unicorn.x86_const import (
    UC_X86_REG_RAX, UC_X86_REG_RBX, UC_X86_REG_RCX, UC_X86_REG_RDI,
    UC_X86_REG_R8, UC_X86_REG_R12, UC_X86_REG_R15, UC_X86_REG_RSP,
)


sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from runtime.man_wagon_drag import MAN_ID, DRAWBAR_ID, PTO_POWERED


def check(image, case, drawbar_id):
    pto, owner, machine_kind, order, selected, released = case
    base = image.OPTIONAL_HEADER.ImageBase
    cpu = Uc(UC_ARCH_X86,UC_MODE_64)
    scratch = 0x2100000000
    cpu.mem_map(scratch,0x10000)
    stack = scratch+0x1000
    fleet = scratch+0x3000
    descriptor = scratch+0x4000
    records = scratch+0x5000
    identities = scratch+0x6000
    owner_text = identities+0x100
    cpu.mem_write(owner_text,owner)
    cpu.mem_write(fleet+8,pack("<QQ",owner_text,len(owner)))
    cpu.mem_write(fleet+0x607,b"\x01")
    cpu.mem_write(fleet+0x616,bytes([machine_kind]))
    cpu.mem_write(descriptor+8,pack("<QQ",records,len(order)))

    for i,kind in enumerate(order):
        key = drawbar_id if kind=="drag" else b"runtime-low-loader-0"
        text = identities+0x200+i*0x80
        cpu.mem_write(text,key)
        record = bytearray(0x238)
        pack_into("<QQ",record,0,1,0)
        pack_into("<QQ",record,0x48,text,len(key))
        record[0x230] = 1 if kind=="drag" else 0
        record[0x232] = 2
        cpu.mem_write(records + i*len(record),bytes(record))

    for reg,value in (
        (UC_X86_REG_RSP,stack),(UC_X86_REG_RBX,fleet),(UC_X86_REG_RCX,descriptor),
        (UC_X86_REG_R8,0),(UC_X86_REG_R12,machine_kind),(UC_X86_REG_R15,0),(UC_X86_REG_RAX,1),
    ):
        cpu.reg_write(reg,value)

    def map_page(uc, access, address, size, value, user):
        page = address & ~0xfff
        if not base <= page < base+image.OPTIONAL_HEADER.SizeOfImage:
            return False
        uc.mem_map(page,4096)
        uc.mem_write(page,image.get_data(page-base,4096).ljust(4096,b"\0"))
        if page <= PTO_POWERED < page+4096:
            uc.mem_write(PTO_POWERED,bytes([pto]))
            if pto:
                # The existing hooklift gate admits a body operation in its
                # grounded mode. In driving mode that gate would reject it.
                uc.mem_write(PTO_POWERED-0x0c,b"\x02")
        return True

    reached = []
    end = 0x14789875E if selected is None else (0x1478988FC if released else 0x147898726)
    def stop(uc, address, size, user):
        if address in (end,0x14789875E):
            reached.append(address)
            uc.emu_stop()

    cpu.hook_add(UC_HOOK_MEM_UNMAPPED,map_page)
    cpu.hook_add(UC_HOOK_CODE,stop)
    cpu.emu_start(0x147897E38,0,count=2048)
    assert reached == [end],case
    if selected is None:
        return
    index = order.index(selected)
    pointer = (cpu.reg_read(UC_X86_REG_R8) if released else
               cpu.reg_read(UC_X86_REG_RDI)+cpu.reg_read(UC_X86_REG_RCX))
    assert pointer == records+index*0x238,case
    for i in range(len(order)):
        tag, = unpack("<Q",cpu.mem_read(records+i*0x238,8))
        assert tag == int(not released or i != index),case


def main():
    image = pefile.PE(sys.argv[1],fast_load=True)
    drawbar_id = sys.argv[2].encode("ascii") if len(sys.argv)>2 else DRAWBAR_ID
    for order in (("body","drag"),("drag","body")):
        check(image,(0,MAN_ID,9,order,"drag",True),drawbar_id)
        check(image,(1,MAN_ID,9,order,"body",False),drawbar_id)
        check(image,(0,b"runtime-spawn-8-k440",9,order,None,False),drawbar_id)
        check(image,(0,b"runtime-spawn-7-semi-day-cab",10,order,order[0],False),drawbar_id)
    print("Native hitch release leaves the MAN body attached in both fleet orders.")
    print("PTO selects the body. Stock K440 eligibility and tractor hitch order are unchanged.")


if __name__=="__main__":
    main()
