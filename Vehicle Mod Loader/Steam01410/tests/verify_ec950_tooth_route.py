"""Run the Steam 0.1.4.10 bucket generator entry and return in isolation."""
from pathlib import Path
import json
from struct import pack, unpack
import sys
from zipfile import ZipFile

import capstone
import pefile
import unicorn as uc
from unicorn import x86_const as x


def run(exe, archive, slug=b"volvo-ec950el"):
    with ZipFile(archive) as z:
        rig = json.loads(z.read("excavator.rig.json"))
    p = rig["pivots"]
    expected = pack("<12d", *rig["bucket_linkage"]["teeth_contact"], *p["tool"], *p["stick"], *p["boom"])
    pe = pefile.PE(str(exe), fast_load=True)
    entry, leave = 0x784E5CC, 0x784F193
    asm = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    asm.detail = True
    blocks = {}
    for site in (entry, leave):
        assert pe.get_data(site, 1) == b"\xe9"
        target = site + 5 + unpack("<i", pe.get_data(site + 1, 4))[0]
        blocks[target] = pe.get_data(target, 4096)
    proc = next(i for i in asm.disasm(blocks[target], target)
                if i.mnemonic == "lea" and i.op_str.startswith("rax, [rip"))
    slot = proc.address + proc.size + proc.operands[1].mem.disp
    machine, result, stack, name, fn = 0x10000, 0x20000, 0x30008, 0x40000, 0x50000
    calls = []
    native_body = 0x784D450
    transform = pack("<7f", .01, .02, .03, .9993, 18., 1.25, -2.)

    def body(cpu, address, size, _):
        assert cpu.reg_read(x.UC_X86_REG_RSP) % 16 == 8
        assert cpu.reg_read(x.UC_X86_REG_RDX) == machine
        cpu.mem_write(cpu.reg_read(x.UC_X86_REG_RCX), transform)
        cpu.reg_write(x.UC_X86_REG_R8, 0)
        cpu.reg_write(x.UC_X86_REG_RAX, 0)

    def enter(cpu, address, size, _):
        assert cpu.reg_read(x.UC_X86_REG_RSP) % 16 == 8
        assert cpu.reg_read(x.UC_X86_REG_RCX) == result
        assert cpu.reg_read(x.UC_X86_REG_R8) == machine
        assert cpu.mem_read(cpu.reg_read(x.UC_X86_REG_RDX), len(expected)) == expected
        assert cpu.mem_read(cpu.reg_read(x.UC_X86_REG_R9), len(transform)) == transform
        calls.append(address)
        cpu.reg_write(x.UC_X86_REG_RAX, 1)

    start, stop = 0x784E570, 0x784F1DF
    blocks[native_body] = b"\xc3"
    blocks[start] = pe.get_data(start, stop-start)
    for kind, name_bytes, pointer, want in (
        (25, b"runtime-spawn-8-"+slug, fn, 1),
        (25, b"runtime-spawn-18-"+slug, fn, 1),
        (25, b"runtime-spawn-8-volvo-ec530el", fn, 0),
        (25, b"runtime-spawn-x-"+slug, fn, 0),
        (25, b"runtime-spawn-8-"+slug, 0, 0),
        (24, b"runtime-spawn-8-"+slug, fn, 0),
    ):
        calls.clear()
        u = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_64)
        pages = {slot & ~4095}
        for addr, data in blocks.items():
            pages.update(range(addr & ~4095, addr+len(data), 4096))
        for page in pages:
            u.mem_map(page, 4096)
        for addr, data in blocks.items():
            u.mem_write(addr, data)
        u.mem_map(machine, 0x50000)
        u.mem_write(slot, pack("<Q", pointer))
        u.mem_write(machine+0x616, bytes([kind]))
        u.mem_write(machine+0x60a, b"\x01")
        u.mem_write(name, name_bytes)
        u.mem_write(machine+8, pack("<QQ", name, len(name_bytes)))
        u.mem_write(fn, b"\xc3")
        u.hook_add(uc.UC_HOOK_CODE, body, begin=native_body, end=native_body)
        u.hook_add(uc.UC_HOOK_CODE, enter, begin=fn, end=fn)
        u.reg_write(x.UC_X86_REG_RSP, stack)
        u.reg_write(x.UC_X86_REG_RCX, result)
        u.reg_write(x.UC_X86_REG_RDX, machine)
        u.reg_write(x.UC_X86_REG_RSI, 72)
        u.reg_write(x.UC_X86_REG_XMM6, 123456)
        u.emu_start(start, entry+10, count=200)
        assert u.reg_read(x.UC_X86_REG_RIP) == entry+10
        assert u.reg_read(x.UC_X86_REG_RSI) == result
        assert u.mem_read(stack+0x10, 8) == pack("<Q", machine)
        assert not (u.reg_read(x.UC_X86_REG_EFLAGS) & 64)
        u.reg_write(x.UC_X86_REG_RDX, 1)
        u.reg_write(x.UC_X86_REG_XMM6, 0)
        u.emu_start(leave, stop, count=1000)
        assert len(calls) == want
        assert u.reg_read(x.UC_X86_REG_RIP) == stop
        assert u.reg_read(x.UC_X86_REG_RSP) == stack
        assert u.reg_read(x.UC_X86_REG_RAX) == result
        assert u.reg_read(x.UC_X86_REG_RSI) == 72
        assert u.reg_read(x.UC_X86_REG_XMM6) == 123456
    print(slug.decode(), "native geometry verified, 2 selected and 4 fallback cases.")


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]))
