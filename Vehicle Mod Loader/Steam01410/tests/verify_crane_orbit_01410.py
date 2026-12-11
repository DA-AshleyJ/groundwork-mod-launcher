"""Verify the crane's analogue-only orbit override at the five native lookups."""

from pathlib import Path
from struct import pack, unpack_from
import sys

from keystone import KS_ARCH_X86, KS_MODE_64, Ks
import pefile
from unicorn import UC_ARCH_X86, UC_MODE_64, Uc
from unicorn.x86_const import (
    UC_X86_REG_RAX as RAX, UC_X86_REG_RBP as RBP, UC_X86_REG_RCX as RCX,
    UC_X86_REG_RDI as RDI, UC_X86_REG_RDX as RDX, UC_X86_REG_RFLAGS as FLAGS,
    UC_X86_REG_RIP as RIP, UC_X86_REG_RSP as RSP, UC_X86_REG_XMM0 as XMM0,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from crane_orbit_runtime_01410 import BASE, ORBIT_ORIGINAL, ORBIT_SITES, install

THUNKS = BASE + 0xD001000
DATA = BASE + 0xE001000
CACHE, STUB, PACKET, WORLD, STACK = (DATA + offset for offset in (0x100, 0x200, 0x400, 0x2000, 0x4000))
ROOT = WORLD + 0x400


def verify(executable):
    stock = pefile.PE(str(executable), fast_load=True)
    assembler = Ks(KS_ARCH_X86, KS_MODE_64)
    thunks, edits = {}, {}

    def assemble(code, address):
        return bytes(assembler.asm(code, address)[0])

    def machine(source, references, site, **options):
        address = THUNKS + len(thunks) * 0x1000
        binary = assemble(source + "\ncrane_orbit: .quad 0", address)
        position = binary.index(bytes.fromhex("488d05"))
        ip = address + position + 7
        assert ip + unpack_from("<i", binary, position + 3)[0] == address + len(binary) - 8
        binary = binary[:position+3] + pack("<i", BASE + references["crane_orbit"] - ip) + binary[position+7:]
        thunks[address] = binary
        return address - BASE

    def jump(site, signature, target):
        original = bytes.fromhex(signature)
        assert stock.get_data(site, len(original)) == original
        edits[BASE + site] = (b"\xe9" + pack("<i", target - site - 5)).ljust(len(original), b"\x90")

    assert stock.get_data(0x4480073, 5) == bytes.fromhex("4c89442450")  # save world argument R8
    assert stock.get_data(0x4481B84, 5) == bytes.fromhex("488b6c2450")  # restore world into RBP
    install(machine, jump, cache_orbit=CACHE-BASE)

    for site, held in ORBIT_SITES:
        original = site + len(bytes.fromhex(ORBIT_ORIGINAL))
        tests = stock.get_data(original, 9)
        assert tests[:3] == bytes.fromhex("4885c0")
        branch = tests[3:]
        if branch[0] == 0x74:
            stock_search = original + 5
            relative = int.from_bytes(branch[1:2], "little", signed=True)
        else:
            assert branch[:2] == b"\x0f\x84"
            stock_search = original + 9
            relative = unpack_from("<i", branch, 2)[0]
        assert stock_search + relative == held
        assert stock.get_data(held, 7) == bytes.fromhex("488b8780100000")

        for suppress in (None, 0, 1):
            cpu = Uc(UC_ARCH_X86, UC_MODE_64)
            cpu.mem_map(DATA, 0x6000)
            for address, code in thunks.items():
                cpu.mem_map(address, 0x1000)
                cpu.mem_write(address, code)
            for page in {site & ~0xfff, held & ~0xfff}:
                cpu.mem_map(BASE + page, 0x1000)
                cpu.mem_write(BASE + page, stock.get_data(page, 0x1000))
            cpu.mem_write(BASE + site, edits[BASE + site])
            cpu.mem_write(PACKET + 0x10c8, pack("<Q", ROOT))
            if suppress is not None:
                cpu.mem_write(CACHE, pack("<Q", STUB))
                cpu.mem_write(STUB, assemble(f"""
                    mov [rcx],rcx
                    xor ecx,ecx
                    xor edx,edx
                    pxor xmm0,xmm0
                    mov eax,{suppress}
                    ret
                """, STUB))
            for reg, value in ((RDI, PACKET), (RBP, WORLD), (RSP, STACK), (RCX, 71),
                               (RDX, 53), (XMM0, 0xAB623F05)):
                cpu.reg_write(reg, value)
            destination = BASE + (held if suppress else stock_search)
            cpu.emu_start(BASE + site, destination, count=180)
            assert cpu.reg_read(RIP) == destination
            assert cpu.reg_read(RAX) == (0 if suppress else ROOT)
            assert bool(cpu.reg_read(FLAGS) & 0x40) == bool(suppress)
            assert cpu.reg_read(RSP) == STACK and cpu.reg_read(RBP) == WORLD
            assert cpu.reg_read(RCX) == 71 and cpu.reg_read(RDX) == 53
            assert cpu.reg_read(XMM0) == 0xAB623F05
            assert cpu.mem_read(WORLD, 8) == pack("<Q", 0 if suppress is None else WORLD)
    print("Five native lookups preserve stock and held fallback across 15 orbit cases.")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
