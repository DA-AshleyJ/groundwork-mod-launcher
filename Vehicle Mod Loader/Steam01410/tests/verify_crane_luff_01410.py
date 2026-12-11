"""Exercise the manual luff bridge with the expected Steam bytes and native records."""
from pathlib import Path
from struct import pack, unpack_from
import sys

from keystone import Ks, KS_ARCH_X86, KS_MODE_64
import pefile
from unicorn import Uc, UC_ARCH_X86, UC_HOOK_CODE, UC_MODE_64
from unicorn.x86_const import UC_X86_REG_R14, UC_X86_REG_R15, UC_X86_REG_RBP, UC_X86_REG_RBX
from unicorn.x86_const import UC_X86_REG_RCX, UC_X86_REG_RDI, UC_X86_REG_RDX, UC_X86_REG_RIP
from unicorn.x86_const import UC_X86_REG_RSP, UC_X86_REG_XMM0, UC_X86_REG_XMM1, UC_X86_REG_XMM6

source = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(source), str(source.parents[1] / "runtime")]
from crane_luff_runtime_01410 import BASE, LUFF_SITE, NATIVE_DRILL_STEP, NATIVE_RESUME, POSE_RESUME
from crane_luff_runtime_01410 import STOCK_CALL, install_luff

THUNK = BASE + 0xC820000
CACHE = BASE + 0xC830000
CALLBACK = CACHE + 0x100
WORLD, RECORD, RIG, FRAME, STACK = 0x250000, 0x255000, 0x256000, 0x260000, 0x269000


def assemble(source, refs, frame, *, extra_stack):
    assert frame == LUFF_SITE and extra_stack == (4, 64)
    assert refs == {"luff_proc": CACHE - BASE}
    source += "\nluff_proc: .quad 0x820154ab53c9e8d1"
    compiled = bytearray(Ks(KS_ARCH_X86, KS_MODE_64).asm(source, THUNK)[0])
    marker = compiled.index(pack("<Q", 0x820154ab53c9e8d1))
    offsets = [i for i in range(marker - 6)
               if compiled[i:i + 3] == b"\x4c\x8d\x15"
               and i + 7 + unpack_from("<i", compiled, i + 3)[0] == marker]
    assert len(offsets) == 1
    i, = offsets
    compiled[i + 3:i + 7] = pack("<i", CACHE - THUNK - i - 7)
    return bytes(compiled)


def run(steam, identity, kind, in_range, angle, expected):
    def jump(site, stock, code):
        assert site == LUFF_SITE and stock == STOCK_CALL
        assert steam.get_data(site, 5) == bytes.fromhex(stock)
        cpu.mem_write(THUNK, code)
        cpu.mem_write(BASE + site, b"\xe9" + pack("<i", THUNK - BASE - site - 5))

    cpu = Uc(UC_ARCH_X86, UC_MODE_64)
    for page in {BASE + (LUFF_SITE & ~4095), BASE + (NATIVE_DRILL_STEP & ~4095), THUNK, CACHE}:
        cpu.mem_map(page, 4096)
    cpu.mem_map(WORLD, 0x20000)
    cpu.mem_write(BASE + NATIVE_DRILL_STEP, b"\xc3")
    cpu.mem_write(CALLBACK, b"\xc3")
    if angle is not None:
        cpu.mem_write(CACHE, pack("<Q", CALLBACK))
    cpu.mem_write(RECORD + 8, pack("<QQ", RECORD + 0x700, len(identity)))
    cpu.mem_write(RECORD + 0x700, identity)
    cpu.mem_write(RECORD + 0x616, bytes([kind]))
    cpu.mem_write(WORLD + 0x2e50, pack("<QQ", RECORD, int(in_range)))
    cpu.mem_write(FRAME + 0x6cc8, pack("<Q", WORLD))
    cpu.mem_write(FRAME + 0x6cb0, pack("<Q", 0x12ACD))
    cpu.mem_write(RIG + 0xbe, b"\x02")
    cpu.mem_write(RIG + 0x78, pack("<2f", 1, 3))
    dt = unpack_from("<I", pack("<f", .016))
    for register, value in ((UC_X86_REG_RBP, FRAME), (UC_X86_REG_RSP, STACK),
                            (UC_X86_REG_R14, kind), (UC_X86_REG_RBX, 0),
                            (UC_X86_REG_RDI, RIG), (UC_X86_REG_RCX, RIG),
                            (UC_X86_REG_XMM1, dt[0]), (UC_X86_REG_XMM6, 0xABCDE)):
        cpu.reg_write(register, value)
    calls = []

    def observe(context, pc, size, data):
        if pc == CALLBACK:
            assert context.reg_read(UC_X86_REG_RCX) == WORLD
            assert context.reg_read(UC_X86_REG_RDX) == RECORD
            context.reg_write(UC_X86_REG_XMM0, unpack_from("<I", pack("<f", angle))[0])
            calls.append("crane")
        if pc == BASE + NATIVE_DRILL_STEP:
            assert context.reg_read(UC_X86_REG_RCX) == RIG
            assert context.reg_read(UC_X86_REG_XMM1) == dt[0]
            calls.append("stock")
        if pc in (BASE + NATIVE_RESUME, BASE + POSE_RESUME):
            context.emu_stop()

    cpu.hook_add(UC_HOOK_CODE, observe)
    install_luff(assemble, jump, cache_luff=CACHE - BASE)
    cpu.emu_start(BASE + LUFF_SITE, 0, count=500)
    assert cpu.reg_read(UC_X86_REG_RSP) == STACK
    assert cpu.reg_read(UC_X86_REG_XMM6) == 0xABCDE
    if expected is None:
        assert calls == ["stock"]
        assert cpu.reg_read(UC_X86_REG_RIP) == BASE + NATIVE_RESUME
        assert cpu.mem_read(RIG + 0xbe, 1) == b"\x02"
    else:
        assert calls == ([] if angle is None else ["crane"])
        assert cpu.reg_read(UC_X86_REG_RIP) == BASE + POSE_RESUME
        assert cpu.reg_read(UC_X86_REG_R15) == 0x12ACD
        assert cpu.mem_read(RIG + 0xbe, 1) == b"\x00"
        rig_fraction, feed = unpack_from("<2f", cpu.mem_read(RIG + 0x78, 8))
        assert feed == 0
        actual, = unpack_from("<f", cpu.mem_read(RECORD + 0x5c8, 4))
        assert abs(actual - expected / 1.5009832382202148) < .00001
        if expected:
            t = (rig_fraction - .35) / .65
            assert abs(t * t * (3 - 2 * t) - actual) < .001
        else:
            assert rig_fraction == 0


if __name__ == "__main__":
    steam = pefile.PE(sys.argv[1], fast_load=True)
    crane = b"runtime-spawn-14-liebherr-ltm1050"
    for inputs in ((crane, 20, True, .5, .5), (crane, 20, True, 3, 1.2217304764),
                   (crane, 20, True, -1, 0), (crane, 20, True, None, 0),
                   (crane, 20, False, 1, None), (b"dr-64", 20, True, 1, None),
                   (crane, 18, True, 1, None), (b"runtime-spawn-x-liebherr-ltm1050", 20, True, 1, None)):
        run(steam, *inputs)
    print("Eight manual luff, stock fallback and range checks passed.")
