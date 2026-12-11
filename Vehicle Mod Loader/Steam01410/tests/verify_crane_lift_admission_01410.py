"""Verify the exact Liebherr lifting admission against the stock motion gates."""

from pathlib import Path
from struct import pack, pack_into, unpack_from
import sys

from capstone import CS_ARCH_X86, CS_MODE_64, Cs
from keystone import KS_ARCH_X86, KS_MODE_64, Ks
import pefile
from unicorn import UC_ARCH_X86, UC_MODE_64, Uc, x86_const

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT.parents[1] / "runtime")]
from crane_lift_admission_01410 import BASE, CRANE_KIND, LIFT_GATES, install_lift_admission
from steam_01410_layout import verify_stock

THUNKS = BASE + 0xD001000
WORLD = BASE + 0xE000000
FLEET = WORLD + 0x4000
FRAME = WORLD + 0x6000
NAME = WORLD + 0xA000
STACK = WORLD + 0xD000
SOLVER_POINTER = WORLD + 0xE000
IDENTITY = b"runtime-spawn-17-liebherr-ltm1050"
FLAGS = 0x246


def register(name):
    return getattr(x86_const, f"UC_X86_REG_{name.upper()}")


def full_register(name):
    if name.startswith("e"):
        return "r" + name[1:]
    return name.removesuffix("d")


def verify(executable, cache_solver=None):
    verify_stock(executable)
    stock = pefile.PE(str(executable), fast_load=True)
    assembler = Ks(KS_ARCH_X86, KS_MODE_64)
    decoder = Cs(CS_ARCH_X86, CS_MODE_64)
    thunks, edits = {}, {}

    def machine(source, refs, site, *, extra_stack):
        assert extra_stack == (8, 40)
        address = THUNKS + len(thunks) * 0x1000
        placeholder = pack("<Q", 0x59317F8944EE35A0)
        footer = "\nlift_solver: .quad 0x59317F8944EE35A0" if refs else ""
        instructions = bytearray(assembler.asm(source + footer, address)[0])
        if refs:
            literal = instructions.index(placeholder)
            (reference,) = (
                offset for offset in range(literal - 6)
                if instructions[offset:offset + 3] == b"\x4c\x8d\x1d"
                and offset + 7 + unpack_from("<i", instructions, offset + 3)[0] == literal
            )
            pack_into("<i", instructions, reference + 3, BASE + refs["lift_solver"] - address - reference - 7)
        thunks[address] = bytes(instructions)
        return address - BASE

    def jump(site, signature, target):
        original = bytes.fromhex(signature)
        assert stock.get_data(site, len(original)) == original
        edits[site] = (b"\xe9" + pack("<i", target - site - 5)).ljust(len(original), b"\x90")

    install_lift_admission(machine, jump, cache_solver=cache_solver)
    cases = (
        (CRANE_KIND, IDENTITY, 1, True, True),
        (CRANE_KIND, b"runtime-spawn-17-dr64", 1, True, False),
        (CRANE_KIND, b"runtime-spawn-x7-liebherr-ltm1050", 1, True, False),
        (CRANE_KIND, IDENTITY, 2, True, False),
        (CRANE_KIND, IDENTITY, 1, False, False),
        (0, IDENTITY, 1, True, False),
    )

    for site, original, output, mask, native_kind, world, selection in LIFT_GATES:
        continuation = BASE + site + len(bytes.fromhex(original))
        probe = stock.get_data(continuation - BASE, 12)
        (test_instruction,) = decoder.disasm(probe, continuation, count=1)
        assert test_instruction.mnemonic == "bt"
        situations = [(kind, identifier, index, present, allowed, True)
                      for kind, identifier, index, present, allowed in cases]
        if cache_solver is not None:
            situations.append((CRANE_KIND, IDENTITY, 1, True, False, False))
        for kind, identifier, index, present, allowed, solver_available in situations:
            cpu = Uc(UC_ARCH_X86, UC_MODE_64)
            cpu.mem_map(WORLD, 0x10000)
            cpu.mem_map(THUNKS, len(thunks) * 0x1000)
            cpu.mem_map((BASE + site) & ~0xfff, 0x1000)
            for address, instructions in thunks.items():
                cpu.mem_write(address, instructions)
            cpu.mem_write(BASE + site, edits[site] + probe)
            cpu.mem_write(WORLD + 0x3178, pack("<Q", index))
            cpu.mem_write(WORLD + 0x2e50, pack("<QQ", FLEET if present else 0, 2))
            cpu.mem_write(FRAME + 0x3290, pack("<Q", WORLD))
            if cache_solver is not None:
                cpu.mem_write(SOLVER_POINTER, pack("<Q", THUNKS if solver_available else 0))
            record = FLEET + 0x620
            cpu.mem_write(record + 8, pack("<QQ", NAME, len(identifier)))
            cpu.mem_write(record + 0x616, bytes([kind]))
            cpu.mem_write(NAME, identifier)

            registers = {
                name: 0xDEAD_0012_1000_0000 + offset
                for offset, name in enumerate(
                    ("rax", "rbx", "rcx", "rdx", "rsi", "rdi", "r8", "r9", "r10", "r11", "r12", "r13")
                )
            }
            registers.update(rbp=FRAME, rsp=STACK, eflags=FLAGS)
            registers[full_register(native_kind)] = kind
            if world and not world.startswith("["):
                registers[world] = WORLD
            if not selection.startswith("["):
                registers[selection] = index if world else record if present and index == 1 else 0
            for name, value in registers.items():
                cpu.reg_write(register(name), value)
            cpu.emu_start(BASE + site, continuation, count=1024)
            expected_mask = mask | ((1 << CRANE_KIND) if allowed else 0)
            for name, value in registers.items():
                expected = expected_mask if name == full_register(output) else value
                assert cpu.reg_read(register(name)) == expected, (hex(site), name, identifier)
            cpu.emu_start(continuation, continuation + test_instruction.size, count=1)
            assert cpu.reg_read(register("eflags")) & 1 == ((expected_mask >> kind) & 1)
        print(f"Verified lifting admission at {site:#x}, solver gate {cache_solver is not None}")
    stock.close()


if __name__ == "__main__":
    executable = Path(sys.argv[1])
    verify(executable)
    verify(executable, cache_solver=SOLVER_POINTER - BASE)
