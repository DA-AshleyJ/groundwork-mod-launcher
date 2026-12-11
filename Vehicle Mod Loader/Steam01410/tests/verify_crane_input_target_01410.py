"""Exercise the stock drill target fallback and the crane-only input gate."""

from pathlib import Path
from struct import pack
import sys

from keystone import KS_ARCH_X86, KS_MODE_64, Ks
import pefile
from unicorn import UC_ARCH_X86, UC_MODE_64, Uc
from unicorn.x86_const import UC_X86_REG_RAX, UC_X86_REG_RCX, UC_X86_REG_RDX, UC_X86_REG_RSP

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "runtime"))
from build_playthrough_models import match_numbered
from crane_controls_01410 import DRILL_TARGET, DRILL_TARGET_CALLS, install

BASE = 0x140000000
THUNK = 0xD001000
WORLD = 0x200000
RECORDS = WORLD + 0x4000
IDENTITY = WORLD + 0x6000


def verify(executable):
    steam = pefile.PE(str(executable), fast_load=True)
    assembler = Ks(KS_ARCH_X86, KS_MODE_64)
    edits = {}
    thunks = []

    def assemble(code):
        thunks.append(bytes(assembler.asm(code, BASE + THUNK)[0]))
        return THUNK

    install(BASE, assemble, lambda site, old, new: edits.update({site: (old, new)}),
            lambda op, site, target: op + pack("<i", target - site - 5), match_numbered)
    assert tuple(edits) == tuple(site for site, _ in DRILL_TARGET_CALLS)

    cases = (
        (b"runtime-spawn-14-liebherr-ltm1050", 20, 0, 1, False),
        (b"runtime-spawn-7-liebherr-ltm1050", 20, 0, 1, False),
        (b"dr-64", 20, 0, 1, True),
        (b"runtime-spawn-x-liebherr-ltm1050", 20, 0, 1, True),
        (b"runtime-spawn-14-liebherr-ltm1050-other", 20, 0, 1, True),
        (b"runtime-spawn-14-liebherr-ltm1050", 20, 1, 1, True),
        (b"runtime-spawn-14-liebherr-ltm1050", 19, 0, 1, True),
        (b"runtime-spawn-14-liebherr-ltm1050", 20, 0, 2, True),
    )
    # Verify both native call sites independently. The sentinel callee also
    # checks that stock receives the original world argument in RCX.
    native = BASE + DRILL_TARGET
    sentinel = bytes(assembler.asm("mov eax, 1; mov rdx, rcx; ret", native)[0])
    for site, (original, patched) in edits.items():
        assert steam.get_data(site, len(original)) == original
        for identity, kind, on_foot, selected, stock in cases:
            cpu = Uc(UC_ARCH_X86, UC_MODE_64)
            cpu.mem_map(WORLD, 0x8000)
            for address, code in ((BASE + THUNK, thunks[0]), (BASE + site, patched),
                                  (native, sentinel)):
                cpu.mem_map(address & ~0xFFF, 0x1000)
                cpu.mem_write(address, code)
            cpu.mem_write(WORLD + 0x100C, bytes((on_foot,)))
            cpu.mem_write(WORLD + 0x2E50, pack("<QQ", RECORDS, 2))
            cpu.mem_write(WORLD + 0x3178, pack("<Q", selected))
            record = RECORDS + 0x620
            cpu.mem_write(record + 8, pack("<QQ", IDENTITY, len(identity)))
            cpu.mem_write(record + 0x616, bytes((kind,)))
            cpu.mem_write(IDENTITY, identity)
            cpu.reg_write(UC_X86_REG_RSP, WORLD + 0x7000)
            cpu.reg_write(UC_X86_REG_RCX, WORLD)
            cpu.emu_start(BASE + site, BASE + site + len(patched), count=350)
            assert cpu.reg_read(UC_X86_REG_RAX) == int(stock), (site, identity)
            assert cpu.reg_read(UC_X86_REG_RDX) == (WORLD if stock else 0), (site, identity)
    print("Crane stock drill input gate: 16 native call-site cases passed")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
