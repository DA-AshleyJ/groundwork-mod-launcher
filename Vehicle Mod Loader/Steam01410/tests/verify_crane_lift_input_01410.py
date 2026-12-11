"""Replay the two stock keyboard binding collectors with the Liebherr gate."""

from pathlib import Path
from struct import pack, pack_into, unpack_from
import sys

from keystone import KS_ARCH_X86, KS_MODE_64, Ks
import pefile
from unicorn import UC_ARCH_X86, UC_HOOK_CODE, UC_MODE_64, Uc, x86_const

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT.parents[1] / "runtime")]
from crane_lift_input_01410 import BASE, CRANE_KIND, KEYBOARD_PATHS, install_lift_input
from steam_01410_layout import verify_stock

THUNKS = BASE + 0xD001000
WORLD = BASE + 0xE000000
FLEET = WORLD + 0x4000
FRAME = WORLD + 0x6000
NAME = WORLD + 0xA000
STACK = WORLD + 0xD000
CACHE = WORLD + 0xE000
CRANE = b"runtime-spawn-14-liebherr-ltm1050"


def register(name):
    return getattr(x86_const, f"UC_X86_REG_{name.upper()}")


def verify(executable):
    verify_stock(executable)
    assembler = Ks(KS_ARCH_X86, KS_MODE_64)
    stock = pefile.PE(str(executable), fast_load=True)
    thunks, edits = {}, {}

    def machine(source, references, site, *, extra_stack):
        assert extra_stack == (8, 40)
        assert references == {"lift_solver": CACHE - BASE}
        address = THUNKS + len(thunks) * 0x1000
        binary = bytearray(assembler.asm(source + "\nlift_solver: .quad 0", address)[0])
        literal = len(binary) - 8
        offset = binary.index(bytes.fromhex("4c8d1d"))
        assert offset + 7 + unpack_from("<i", binary, offset + 3)[0] == literal, hex(site)
        pack_into("<i", binary, offset + 3, CACHE - address - offset - 7)
        thunks[address] = bytes(binary)
        return address - BASE

    def jump(site, signature, target):
        original = bytes.fromhex(signature)
        assert stock.get_data(site, len(original)) == original, hex(site)
        edits[site] = (b"\xe9" + pack("<i", target - site - 5)).ljust(len(original), b"\x90")

    install_lift_input(machine, jump, cache_solver=None)
    assert not thunks and not edits
    install_lift_input(machine, jump, cache_solver=CACHE - BASE)

    # These are the two native calls' real destinations. Stub only their map
    # insertion work so the fixture observes the actual bindings passed in.
    collectors = (
        (0x493BE80, 0x49100D9, "488b9dd82e0000"),
        (0x493C080, 0x492581D, "4c8ba5302b0000"),
    )
    for path, collector in zip(KEYBOARD_PATHS, collectors, strict=True):
        mask_site, reel_site, skip, world_slot, kind_register, kind_slot, binding = path
        destination, source, signature = collector
        assert stock.get_data(source, 7) == bytes.fromhex(signature)
        mask_width = 5
        branch_reader = stock.get_data(mask_site + mask_width, 10)
        branch = 4 if kind_register == "r13d" else 3
        assert branch_reader[branch:branch + 2] == b"\x0f\x83"
        branch_end = mask_site + mask_width + branch + 6
        assert branch_end + unpack_from("<i", branch_reader, branch + 2)[0] == skip

        def replay(native_kind=CRANE_KIND, identity=CRANE, *, record_kind=None, loaded=True,
                   world=True, fleet=True, on_foot=False, index=1, patched=True):
            cpu = Uc(UC_ARCH_X86, UC_MODE_64)
            cpu.mem_map(WORLD, 0x10000)
            cpu.mem_map(THUNKS, len(thunks) * 0x1000)
            for address, data in thunks.items():
                cpu.mem_write(address, data)
            for page in {rva & ~0xFFF for rva in (mask_site, reel_site, destination, skip)}:
                cpu.mem_map(BASE + page, 0x1000)
                cpu.mem_write(BASE + page, stock.get_data(page, 0x1000))
            if patched:
                for site in (mask_site, reel_site):
                    cpu.mem_write(BASE + site, edits[site])
            cpu.mem_write(BASE + destination, b"\xc3")
            cpu.mem_write(FRAME + world_slot, pack("<Q", WORLD if world else 0))
            cpu.mem_write(FRAME + kind_slot, bytes([native_kind]))
            cpu.mem_write(WORLD + 0x100C, bytes([on_foot]))
            cpu.mem_write(WORLD + 0x3178, pack("<Q", index))
            cpu.mem_write(WORLD + 0x2E50, pack("<QQ", FLEET if fleet else 0, 2))
            cpu.mem_write(CACHE, pack("<Q", THUNKS if loaded else 0))
            row = FLEET + 0x620
            actual_kind = native_kind if record_kind is None else record_kind
            cpu.mem_write(row + 0x616, bytes([actual_kind]))
            cpu.mem_write(row + 8, pack("<QQ", NAME, len(identity)))
            cpu.mem_write(NAME, identity)
            traced = []

            def on_code(emulator, address, _size, _data):
                if address == BASE + destination:
                    pointer = emulator.reg_read(register("rdx"))
                    key = unpack_from("<I", emulator.mem_read(pointer, 4))[0]
                    action = emulator.reg_read(register("r8")) & 0xFF
                    assert action == emulator.mem_read(pointer + 12, 1)[0]
                    traced.append((key, action))
                elif address in (BASE + skip, BASE + reel_site + 10):
                    emulator.emu_stop()

            cpu.hook_add(UC_HOOK_CODE, on_code)
            values = dict(rbp=FRAME, rsp=STACK, rax=17, rbx=19, rcx=23, rdx=29, r8=31, r9=37,
                          r10=41, r11=43, r13=47, eflags=0x246)
            values["rcx" if kind_register == "ecx" else "r13"] = native_kind
            for name, value in values.items():
                cpu.reg_write(register(name), value)
            cpu.emu_start(BASE + mask_site, 0, count=400)
            assert cpu.reg_read(register("rsp")) == STACK
            final = cpu.reg_read(register("rip"))
            regs = tuple(cpu.reg_read(register(name)) for name in values if name != "eflags")
            pending_key = unpack_from("<I", cpu.mem_read(FRAME + binding, 4))[0]
            return traced, final, regs, pending_key

        bound, end, _, key = replay()
        assert bound == [(0x4C, 0x2D), (0x1A, 0x2E)]
        assert end == BASE + skip and key == 0x1A
        for kwargs in (
            {"identity": b"runtime-spawn-14-dr64"}, {"identity": b"runtime-spawn-x4-liebherr-ltm1050"},
            {"identity": b"runtime-spawn-14-liebherr-ltm1050-more"}, {"record_kind": 0},
            {"loaded": False}, {"world": False}, {"on_foot": True}, {"fleet": False}, {"index": 2},
            {"native_kind": 0}, {"native_kind": 0, "record_kind": CRANE_KIND},
        ):
            expected = replay(**kwargs, patched=False)
            assert replay(**kwargs) == expected, (hex(mask_site), kwargs)
        print(f"Verified native Home/G bindings and eleven stock fallbacks at {mask_site:#x}")

    stock.close()


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
