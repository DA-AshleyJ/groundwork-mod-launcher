"""Exercise both instance-scoped wheelbase loads against the installed Steam bytes."""
from struct import pack
import sys
import pefile
from keystone import Ks, KS_ARCH_X86, KS_MODE_64
from unicorn import Uc, UC_ARCH_X86, UC_MODE_64
from unicorn.x86_const import *
from build_playthrough_models import literal, match_numbered
from scania_wheelbase_01410 import install, WHEELBASE

base = 0x140000000
code = {}
sites = {}
pe = pefile.PE(sys.argv[1], fast_load=True)
def thunk(source, **options):
    address = base + 0xd001000 + len(code)*4096
    code[address] = bytes(Ks(KS_ARCH_X86,KS_MODE_64).asm(source,address)[0])
    return address-base

def patch(site, expected, replacement):
    assert pe.get_data(site,len(expected)) == expected
    sites[site] = (len(expected),replacement)

install(base,thunk,patch,lambda op,a,b:op+pack("<i",b-a-5),literal,match_numbered)
for site,(size,instructions) in sites.items():
    rigid = site == 0x784D7FC
    for ident,kind,alternate,original in (
        (b"runtime-spawn-7-scania-xt-6x4",18,False,6.88),
        (b"runtime-spawn-0-scania-xt-6x4",18,True,5.25),
        (b"tt-64",18,False,6.88),
        (b"runtime-spawn-x-scania-xt-6x4",18,False,6.88),
        (b"runtime-spawn-7-scania-xt-6x4",9,False,4.53),
    ):
        cpu = Uc(UC_ARCH_X86,UC_MODE_64)
        cpu.mem_map(0x200000,0x10000)
        address = base+site
        cpu.mem_map(address & ~4095,4096)
        cpu.mem_write(address,instructions)
        for a,data in code.items():
            cpu.mem_map(a,4096)
            cpu.mem_write(a,data)
        machine, table = 0x208000, 0x203000
        cpu.mem_write(machine+8,pack("<QQ",0x201000,len(ident)))
        cpu.mem_write(0x201000,ident)
        cpu.mem_write(machine+0x616,bytes([kind]))
        cpu.mem_write(machine+0x606,bytes([alternate]))
        cpu.mem_write(table,pack("<f",original))
        inputs = {UC_X86_REG_RDI:machine,UC_X86_REG_R8:machine,UC_X86_REG_RAX:table if rigid else 12,
                  UC_X86_REG_RCX:table-12,UC_X86_REG_R9:18,UC_X86_REG_R10:33,UC_X86_REG_R11:65,
                  UC_X86_REG_RSP:0x20f000,UC_X86_REG_EFLAGS:0x246}
        for reg,val in inputs.items():
            cpu.reg_write(reg,val)
        cpu.emu_start(address,address+size,count=160)
        assert all(cpu.reg_read(reg)==val for reg,val in inputs.items())
        new = ident in (b"runtime-spawn-7-scania-xt-6x4",b"runtime-spawn-0-scania-xt-6x4") and kind==18
        expected = WHEELBASE if new and not (rigid and alternate) else original
        actual = cpu.reg_read(UC_X86_REG_XMM11 if rigid else UC_X86_REG_XMM6).to_bytes(16,"little")
        assert actual == pack("<4f",expected,0,0,0)
print("Ten steering and trailer wheelbase cases passed with flags, stack and working registers preserved.")
