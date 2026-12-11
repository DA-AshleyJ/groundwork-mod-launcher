"""Check the three crane mode offers through both native Equipment opening paths."""

from pathlib import Path
from struct import pack, pack_into, unpack_from
import sys

from keystone import KS_ARCH_X86, KS_MODE_64, Ks
import pefile
from unicorn import UC_ARCH_X86, UC_MODE_64, Uc
from unicorn.x86_const import (
    UC_X86_REG_RAX, UC_X86_REG_RBP, UC_X86_REG_RCX, UC_X86_REG_R8, UC_X86_REG_R13, UC_X86_REG_RSP,
)

sys.path.insert(0, str(Path(__file__).parent.parent))
from man_drag_equipment_01410 import (
    BASE, DISMISS_ORIGINAL, DISPATCH_SITE, MENU_POINTER, MENU_PRIMARY, MENU_WHEEL, NATIVE_DISMISS, OFFER_FRAME,
    OFFER_IDENTITY, OFFER_WHEEL, OPEN_SITES, REQUEST_ACTION, REQUEST_WHEEL, STATE_SIZE,
    WHEEL_DISPATCH, install_equipment,
)

THUNKS = BASE + 0xd001000
WORLD = BASE + 0xe000000
OTHER = WORLD + 0x4000
CRANE = WORLD + 0x4200
MENU = WORLD + 0x4400
FRAME = WORLD + 0x5500


def verify(executable):
    steam = pefile.PE(str(executable), fast_load=True)
    assembler = Ks(KS_ARCH_X86, KS_MODE_64)
    addresses, edits = {}, {}

    def machine(source, references, frame, **options):
        address = THUNKS + len(addresses) * 0x1000
        footer = "".join(f"\n{name}: .quad {0x5BFE015890E7AA00 + i}"
                         for i, name in enumerate(references))
        binary = bytearray(assembler.asm(source + footer, address)[0])
        for i, value in enumerate(references.values()):
            marker = binary.index(pack("<Q", 0x5BFE015890E7AA00 + i))
            uses = [offset for offset in range(marker - 6)
                    if binary[offset] in (0x48, 0x4c) and binary[offset + 1] == 0x8d
                    and binary[offset + 2] & 0xc7 == 5
                    and offset + 7 + unpack_from("<i", binary, offset + 3)[0] == marker]
            assert len(uses) == 1
            offset = uses[0]
            pack_into("<i", binary, offset + 3, BASE + value - address - offset - 7)
        addresses[address] = bytes(binary)
        return address - BASE

    def jump(site, signature, target):
        original = bytes.fromhex(signature)
        assert steam.get_data(site, len(original)) == original
        edits[BASE + site] = (b"\xe9" + pack("<i", target - site - 5)).ljust(len(original), b"\x90")

    install_equipment(machine, jump, OTHER - BASE, crane_state=CRANE - BASE)

    def run(site, finish, registers, data, cpu=None):
        if cpu is None:
            cpu = Uc(UC_ARCH_X86, UC_MODE_64)
            cpu.mem_map(WORLD, 0x10000)
            cpu.mem_map(THUNKS, 0x1000 * len(addresses))
            seen = set()
            for address in edits:
                page = address & ~0xfff
                if page not in seen:
                    cpu.mem_map(page, 0x1000)
                    seen.add(page)
            for address, code in (addresses | edits).items():
                cpu.mem_write(address, code)
        for address, value in data:
            cpu.mem_write(address, value)
        for register, value in {UC_X86_REG_RSP: WORLD + 0x9000,
                                UC_X86_REG_RBP: FRAME, **registers}.items():
            cpu.reg_write(register, value)
        cpu.emu_start(BASE + site, BASE + finish, count=500)
        return cpu

    def offer(index, choices):
        data = bytearray(STATE_SIZE)
        pack_into("<QQBB", data, 0, WORLD, index + 1, *choices[:2])
        pack_into("<QQ", data, OFFER_IDENTITY, index + 10, 99)
        data[OFFER_WHEEL] = choices[2]
        return bytes(data)

    for site, original, reg, _ in OPEN_SITES:
        menu_reg = UC_X86_REG_R8 if reg == "r8" else UC_X86_REG_R13
        for selection, selected_state, choices in ((1, CRANE, (16, 18, 19)),
                                                    (0, OTHER, (5, 2, 0))):
            data = [(FRAME + 0x2b30, pack("<Q", WORLD)), (WORLD + 0x2e58, pack("<Q", 2)),
                    (WORLD + 0x3178, pack("<Q", selection)), (MENU + 0x14, b"\x01"),
                    (OTHER, offer(0, (5, 2, 0))), (CRANE, offer(1, (16, 18, 19)))]
            for slot, action in enumerate(choices):
                if not action:
                    continue
                cpu = run(site, site + len(bytes.fromhex(original)),
                          {UC_X86_REG_RCX: WORLD + 0x5800, menu_reg: MENU}, data)
                assert bytes(cpu.mem_read(selected_state + MENU_PRIMARY, 2)) == bytes(choices[:2])
                assert bytes(cpu.mem_read(selected_state + MENU_WHEEL, 1)) == bytes((choices[2],))
                assert bytes(cpu.mem_read(selected_state + MENU_POINTER, 8)) == pack("<Q", MENU)
                activated = b"\x01\x01\x01\0" if slot == 0 else b"\x01\0\x01\x01"
                target = WHEEL_DISPATCH if slot == 2 else DISPATCH_SITE
                request = REQUEST_WHEEL if slot == 2 else REQUEST_ACTION
                run(target, NATIVE_DISMISS, {UC_X86_REG_RCX: MENU}, [(MENU + 0x16, activated)], cpu)
                assert bytes(cpu.mem_read(selected_state + request, 1)) == bytes((action,))
                other_state = OTHER if selected_state == CRANE else CRANE
                assert not any(cpu.mem_read(other_state + request, 1))
    for target in (MENU, MENU + 0x100):
        cpu = run(NATIVE_DISMISS, NATIVE_DISMISS + len(bytes.fromhex(DISMISS_ORIGINAL)),
                  {UC_X86_REG_RCX: target},
                  [(CRANE + MENU_POINTER, pack("<Q", MENU)), (target + 0x1c, b"\1")])
        assert cpu.mem_read(target + 0x1c, 1) == b"\0"
        assert cpu.mem_read(CRANE + MENU_POINTER, 8) == pack("<Q", 0 if target == MENU else MENU)
    print("Crane Equipment: all three mode sectors and the stock fallback passed both opening paths")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
