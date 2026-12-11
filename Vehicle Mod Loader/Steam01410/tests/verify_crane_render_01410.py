"""Verify the checked render hooks with saved native frame layouts."""

from pathlib import Path
from struct import pack, unpack
import sys

from keystone import Ks, KS_ARCH_X86, KS_MODE_64
import pefile
from unicorn import Uc, UC_ARCH_X86, UC_HOOK_CODE, UC_MODE_64
from unicorn.x86_const import UC_X86_REG_RAX, UC_X86_REG_RBP, UC_X86_REG_RBX
from unicorn.x86_const import UC_X86_REG_RCX, UC_X86_REG_RDI, UC_X86_REG_RDX
from unicorn.x86_const import UC_X86_REG_R8, UC_X86_REG_R9, UC_X86_REG_R12
from unicorn.x86_const import UC_X86_REG_R13, UC_X86_REG_RSP

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from crane_panel_runtime_01410 import BIND_VISUALS_EXPORT, RENDER_VISUALS_EXPORT
from crane_render_runtime_01410 import BASE, BIND_SITE, FRAME_SITE, RENDER_SITE, STOCK_CARRIER_POSE, install_render
from crane_rig_01410 import MARKER


THUNKS = BASE + 0xC820000
DATA = BASE + 0xC830000
CACHE_BIND, CACHE_RENDER, IMPORT_LOAD, IMPORT_LOOKUP = (DATA + 8 * i for i in range(4))
LOAD, LOOKUP, BIND, RENDER = (DATA + 0x800 + 16 * i for i in range(4))
FRAME, STACK, TREE, LEAF, KEY, MACHINE = (0x250000 + 0x1000 * i for i in range(6))
ECS, SIM, QUERY = (0x258000 + 0x1000 * i for i in range(3))


def execute(steam, *, custom=True, kind=20, cached=False):
    cpu = Uc(UC_ARCH_X86, UC_MODE_64)
    for page in {BASE + (site & ~4095) for site in (BIND_SITE, FRAME_SITE, RENDER_SITE)}:
        cpu.mem_map(page, 0x1000)
    cpu.mem_map(THUNKS, 0x1000)
    cpu.mem_map(DATA, 0x1000)
    cpu.mem_map(FRAME, 0x15000)
    for pc in (LOAD, LOOKUP, BIND, RENDER):
        cpu.mem_write(pc, b"\xc3")

    continuations = {}
    next_datum = DATA + 0x100

    def append(data, alignment):
        nonlocal next_datum
        address = (next_datum + alignment - 1) & -alignment
        cpu.mem_write(address, data)
        next_datum = address + len(data)
        return address - BASE

    def machine(source, refs, site, **_):
        offset = (BIND_SITE, FRAME_SITE, RENDER_SITE).index(site) * 0x400
        destination = THUNKS + offset
        for name, target in refs.items():
            source = source.replace(f"[rip+{name}]", f"[{BASE + target:#x}]")
        code, _ = Ks(KS_ARCH_X86, KS_MODE_64).asm(source, destination)
        cpu.mem_write(destination, bytes(code))
        return destination - BASE

    def jump(site, expected, thunk):
        stock = bytes.fromhex(expected)
        assert steam.get_data(site, len(stock)) == stock
        cpu.mem_write(BASE + site, b"\xe9" + pack("<i", thunk - site - 5))
        continuations[site] = BASE + site + len(stock)

    def write_qword(addr, value):
        cpu.mem_write(addr, pack("<Q", value))

    write_qword(CACHE_BIND, BIND if cached else 0)
    write_qword(CACHE_RENDER, RENDER if cached else 0)
    write_qword(IMPORT_LOAD, LOAD)
    write_qword(IMPORT_LOOKUP, LOOKUP)
    cpu.mem_write(KEY, MARKER.encode("ascii") if custom else b"ordinary-part-00")
    write_qword(TREE + 0x170, LEAF)
    cpu.mem_write(LEAF + 0x16a, b"\x01\x00")
    cpu.mem_write(LEAF + 0x10, pack("<QQ", KEY, 16))
    write_qword(MACHINE, 6)
    write_qword(FRAME + 0x3e0, TREE)
    write_qword(FRAME + 0x3e8, 1)
    write_qword(FRAME + 0x3f8, MACHINE)
    write_qword(FRAME + 0x420, ECS)
    write_qword(FRAME + 0x43c, kind)
    write_qword(FRAME + 0x18c, 278)
    write_qword(QUERY + 0x1f8, 92)
    for register, address in ((UC_X86_REG_RBP, FRAME), (UC_X86_REG_RSP, STACK),
                              (UC_X86_REG_RDI, ECS), (UC_X86_REG_RBX, SIM),
                              (UC_X86_REG_R12, QUERY)):
        cpu.reg_write(register, address)

    events = []

    def observe(ctx, pc, size, data):
        if pc == LOAD:
            events.append("load")
            ctx.reg_write(UC_X86_REG_RAX, 1)
        if pc == LOOKUP:
            address = ctx.reg_read(UC_X86_REG_RDX)
            symbol = bytes(ctx.mem_read(address, 32)).split(b"\0", 1)[0]
            assert symbol in (BIND_VISUALS_EXPORT, RENDER_VISUALS_EXPORT)
            events.append("resolve")
            ctx.reg_write(UC_X86_REG_RAX, BIND if symbol == BIND_VISUALS_EXPORT else RENDER)
        if pc in (BIND, RENDER):
            args = tuple(ctx.reg_read(reg) for reg in (UC_X86_REG_RCX, UC_X86_REG_RDX,
                                                       UC_X86_REG_R8, UC_X86_REG_R9))
            assert args == ((ECS, 6, TREE, 1) if pc == BIND else (ECS, SIM, 92, 278)), args
            callee_stack = ctx.reg_read(UC_X86_REG_RSP)
            assert callee_stack % 16 == 8
            if pc == RENDER:
                assert unpack("<Q", ctx.mem_read(callee_stack + 0x28, 8)) == (BASE + STOCK_CARRIER_POSE,)
            events.append("bind" if pc == BIND else "render")
        if pc in continuations.values():
            ctx.emu_stop()

    cpu.hook_add(UC_HOOK_CODE, observe)
    install_render(machine, jump, append, {b"LoadLibraryExW": IMPORT_LOAD - BASE,
                 b"GetProcAddress": IMPORT_LOOKUP - BASE}, cache_bind=CACHE_BIND - BASE,
                 cache_render=CACHE_RENDER - BASE)
    for site in (BIND_SITE, FRAME_SITE, RENDER_SITE):
        cpu.emu_start(BASE + site, 0, count=200)
        assert cpu.reg_read(UC_X86_REG_RSP) == STACK
        if site == BIND_SITE:
            assert cpu.reg_read(UC_X86_REG_RCX) == kind
        if site == FRAME_SITE:
            assert cpu.reg_read(UC_X86_REG_R13) == 0
            assert unpack("<Q", cpu.mem_read(FRAME + 0x168, 8)) == (ECS,)
            assert unpack("<Q", cpu.mem_read(FRAME + 8, 8)) == (SIM,)
        if site == RENDER_SITE:
            assert cpu.reg_read(UC_X86_REG_RAX) == 278

    registered = custom and kind == 20
    expected = []
    if registered:
        expected = ["bind"] if cached else ["load", "resolve", "resolve", "bind"]
    if registered or cached:
        expected.append("render")
    assert events == expected, events


if __name__ == "__main__":
    steam = pefile.PE(sys.argv[1], fast_load=True)
    execute(steam, cached=True)
    execute(steam)
    execute(steam, custom=False)
    execute(steam, kind=18)
    print("Four native render hook and stock fallback checks passed.")
