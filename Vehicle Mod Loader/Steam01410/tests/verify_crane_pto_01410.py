"""Exercise the crane's native controller handoff and shared PTO RPM reads."""

from pathlib import Path
from struct import pack, pack_into, unpack_from
import sys

from keystone import KS_ARCH_X86, KS_MODE_64, Ks
import pefile
from unicorn import UC_ARCH_X86, UC_MODE_64, Uc
from unicorn.x86_const import (
    UC_X86_REG_RAX as RAX, UC_X86_REG_RBP as RBP, UC_X86_REG_RCX as RCX,
    UC_X86_REG_RDX as RDX, UC_X86_REG_RSI as RSI, UC_X86_REG_RSP as RSP,
    UC_X86_REG_R12 as R12, UC_X86_REG_R13 as R13, UC_X86_REG_XMM0 as XMM0,
    UC_X86_REG_XMM3 as XMM3, UC_X86_REG_XMM8 as XMM8, UC_X86_REG_XMM15 as XMM15,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from crane_input_runtime_01410 import DRIVE_BYTES, DRIVE_SITE, PARK_BYTES, PARK_SITE, install
from pto_equipment_runtime_01410 import BASE, CRANE_RPM_FLOOR, RPM_DRIVER, RPM_SITES, install_pto_rpm

THUNKS = BASE + 0xD001000
DATA = BASE + 0xE001000
CRANE = DATA + 0x100
ORDINARY = DATA + 0x300
PHASE = DATA + 0x500
ROUTE_SLOT = DATA + 0x900
ROUTE_STUB = DATA + 0xA00
FRAME = DATA + 0x1200
WORLD = DATA + 0x9500
RECORD = DATA + 0xA000
PACKET = DATA + 0xB000


def verify(executable):
    stock = pefile.PE(str(executable), fast_load=True)
    assembler = Ks(KS_ARCH_X86, KS_MODE_64)
    thunks, edits = {}, {}

    def assemble(source, address):
        return bytes(assembler.asm(source, address)[0])

    def machine(source, references, frame, **options):
        address = THUNKS + len(thunks) * 0x1000
        footer = "".join(f"\n{name}: .quad {0x5BFE015890E7AA00 + i}"
                         for i, name in enumerate(references))
        binary = bytearray(assemble(source + footer, address))
        for i, value in enumerate(references.values()):
            marker = binary.index(pack("<Q", 0x5BFE015890E7AA00 + i))
            use, = [offset for offset in range(marker - 6)
                    if binary[offset] in (0x48, 0x4c) and binary[offset + 1] == 0x8d
                    and binary[offset + 2] & 0xc7 == 5
                    and offset + 7 + unpack_from("<i", binary, offset + 3)[0] == marker]
            pack_into("<i", binary, use + 3, BASE + value - address - use - 7)
        thunks[address] = bytes(binary)
        return address - BASE

    def jump(site, signature, target):
        original = bytes.fromhex(signature)
        assert stock.get_data(site, len(original)) == original
        edits[BASE + site] = (b"\xe9" + pack("<i", target - site - 5)).ljust(len(original), b"\x90")

    def run(site, end, registers, data):
        cpu = Uc(UC_ARCH_X86, UC_MODE_64)
        cpu.mem_map(DATA, 0x10000)
        pages = {(BASE + end) & ~0xfff, *((address & ~0xfff) for address in thunks | edits)}
        for page in pages:
            cpu.mem_map(page, 0x1000)
        for address, value in [*(thunks | edits).items(), *data]:
            cpu.mem_write(address, value)
        for register, value in {RSP: DATA + 0xf000, RBP: FRAME, **registers}.items():
            cpu.reg_write(register, value)
        cpu.emu_start(BASE + site, BASE + end, count=350)
        return cpu

    # The native `(kind - 9)` jump table selects the actual DR64 carrier
    # entry, not the kind-9 solver used for the MAN.
    kind_switch = 0x746933c + unpack_from("<i", stock.get_data(0x7469338, 4))[0]
    assert kind_switch + unpack_from("<i", stock.get_data(kind_switch + (20 - 9) * 4, 4))[0] == 0x7469d12
    install(machine, jump, ROUTE_SLOT - BASE, equipment_state=CRANE - BASE)
    axis_values = pack("<6f", 1, .5, .25, -.5, .3, -.75)
    for divert in (0, 1):
        stub = assemble(f"""
            mov [r9+0x40], rcx
            mov [r9+0x48], rdx
            mov [r9+0x50], r8
            mov [r9+0x58], r9
            mov eax, {divert}
            ret
        """, ROUTE_STUB)
        cpu = run(DRIVE_SITE, DRIVE_SITE + len(bytes.fromhex(DRIVE_BYTES)), {R13: RECORD}, [
            (FRAME + 0x7d88, pack("<Q", WORLD)), (FRAME + 0x7d78, pack("<Q", PACKET)),
            (FRAME + 0x4210, axis_values), (RECORD + 0x59c, pack("<I", 23)),
            (ROUTE_SLOT, pack("<Q", ROUTE_STUB)), (ROUTE_STUB, stub),
        ])
        assert cpu.mem_read(FRAME + 0x4250, 32) == pack("<4Q", WORLD, RECORD, PACKET, FRAME + 0x4210)
        expected = pack("<6f", 0, 0, 0, 0, .3, 0) if divert else axis_values
        assert cpu.mem_read(FRAME + 0x4210, 24) == expected
        assert cpu.reg_read(RAX) == 23

    for same in (False, True):
        end = 0x745D8CE if same else PARK_SITE + len(bytes.fromhex(PARK_BYTES))
        cpu = run(PARK_SITE, end, {RAX: RECORD}, [
            (CRANE + RPM_DRIVER, pack("<Q", RECORD if same else RECORD + 0x620)),
            (RECORD + 0x607, b"\1"),
        ])
        assert cpu.mem_read(RECORD + 0x607, 1) == b"\1"

    integer_regs = {"rcx": RCX, "rdx": RDX, "r12": R12, "rsi": RSI}
    float_regs = {"xmm0": XMM0, "xmm3": XMM3, "xmm8": XMM8, "xmm15": XMM15}
    for ordinary in (False, True):
        install_pto_rpm(machine, jump, state=ORDINARY - BASE if ordinary else None,
                        phase_data=PHASE - BASE if ordinary else None, crane_state=CRANE - BASE)
        for site, signature, driver, xmm, _, output in RPM_SITES:
            for owner, parked, speed, expected in (
                ("crane", 1, 0, 1300), ("crane", 0, 0, 700),
                ("crane", 1, .2, 700), ("other", 1, 0, 700),
                ("man", 1, 0, 1200 if ordinary else 700),
            ):
                cpu = run(site, site + len(bytes.fromhex(signature)),
                          {integer_regs[driver]: RECORD, RAX: RECORD + 0x3b0}, [
                    (CRANE + RPM_DRIVER, pack("<Q", RECORD if owner == "crane" else 0)),
                    (ORDINARY + RPM_DRIVER, pack("<Q", RECORD if owner == "man" else 0)),
                    (CRANE + CRANE_RPM_FLOOR, pack("<f", 1300)),
                    (PHASE + 0x180, pack("<f", 1200)),
                    (RECORD + 0x607, bytes((parked,))),
                    (RECORD + 0x5b4, pack("<f", speed)), (RECORD + 0x3b0, pack("<f", 700)),
                ])
                assert cpu.reg_read(float_regs[xmm]) & 0xffffffff == unpack_from("<I", pack("<f", expected))[0]
                if owner == "crane":
                    assert cpu.mem_read(CRANE + CRANE_RPM_FLOOR + output, 4) == pack("<f", expected)
    print("DR64 controller handoff, brake hold and 40 shared PTO RPM cases passed.")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
