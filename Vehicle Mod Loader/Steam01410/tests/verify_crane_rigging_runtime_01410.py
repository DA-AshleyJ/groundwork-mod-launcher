"""Run the native Liebherr lifting wrappers with checked Steam bytes."""

from pathlib import Path
from struct import pack, pack_into, unpack, unpack_from
import sys

from keystone import KS_ARCH_X86, KS_MODE_64, Ks
import pefile
from unicorn import UC_ARCH_X86, UC_MODE_64, Uc, x86_const

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT.parents[1] / "runtime")]
from crane_rigging_runtime_01410 import (
    BASE, DEPLOY_CALL, DEPLOY_SITE, LINE_SITES, NO_NATIVE_PRESSES, PRESS_SITES,
    SELECTOR_HOOK_LOAD, SELECTOR_HOOK_SITE,
    SOLVER_TIP_CALL, SOLVER_TIP_SITE, STOCK_CARRIER_POSE, STOCK_DEPLOY_LINE, STOCK_LIFT_TIP,
    STOCK_ROPE_LIMIT, install_hook_selector, install_lift_deploy, install_lift_press,
    install_owned_line, install_solver_tip,
)
from steam_01410_layout import verify_stock

THUNKS = BASE + 0xD001000
DATA = BASE + 0xE000000
WORLD = DATA + 0x1000
STATE = WORLD + 0x1208
FLEET = DATA + 0x5000
RECORD = FLEET + 0x620
NATIVE_RECORD = DATA + 0x7000
POINT = DATA + 0x8000
STACK = DATA + 0xC000
TIP_CACHE, SPAN_CACHE, SOLVER_CACHE, HOOK_CACHE, OWNED_CACHE, SLING_CACHE = (
    DATA + offset for offset in (0xD000, 0xD008, 0xD010, 0xD018, 0xD020, 0xD028)
)
TIP_STUB, SPAN_STUB, SOLVER_STUB, HOOK_STUB, OWNED_STUB, SLING_STUB = (
    DATA + offset for offset in (0xD100, 0xD200, 0xD300, 0xD400, 0xD500, 0xD600)
)
TIP_LOG, SPAN_LOG, NATIVE_LOG = (DATA + offset for offset in (0xE000, 0xE080, 0xE100))
CRANE_POINT = (19.5, -3.25, 7.5)
STOCK_POINT = (-1.0, 2.5, 3.0)
CRANE_SPAN = 6.25


def reg(name):
    return getattr(x86_const, f"UC_X86_REG_{name.upper()}")


def bits(value):
    return unpack("<I", pack("<f", value))[0]


def verify(executable):
    verify_stock(executable)
    stock = pefile.PE(str(executable), fast_load=True)
    assembler = Ks(KS_ARCH_X86, KS_MODE_64)
    thunks, edits = {}, {}

    def assemble(source, address):
        return bytes(assembler.asm(source, address)[0])

    def machine(source, refs, site, *, extra_stack):
        address = THUNKS + len(thunks) * 0x1000
        literal = 0xCBDF21653A008C11
        footer = "\n".join(f"{label}: .quad {literal + i}" for i, label in enumerate(refs))
        binary = bytearray(assemble(source + "\n" + footer, address))
        for i, (label, target) in enumerate(refs.items()):
            marker = binary.index(pack("<Q", literal + i))
            # Match the production dealer's exact RIP-relative LEA contract.
            uses = [pos for pos in range(marker - 6)
                    if binary[pos:pos+2] in (b"\x48\x8d", b"\x4c\x8d")
                    and binary[pos + 2] & 0xc7 == 5
                    and pos + 7 + unpack_from("<i", binary, pos + 3)[0] == marker]
            assert len(uses) == 1, (hex(site), label, uses)
            offset = uses[0]
            pack_into("<i", binary, offset + 3, BASE + target - address - offset - 7)
        thunks[address] = bytes(binary)
        return address - BASE

    def jump(site, signature, target):
        original = bytes.fromhex(signature)
        assert stock.get_data(site, len(original)) == original, hex(site)
        edits[BASE + site] = (b"\xe9" + pack("<i", target - site - 5)).ljust(len(original), b"\x90")

    def run(site, signature, registers, data, *, destination=None):
        cpu = Uc(UC_ARCH_X86, UC_MODE_64)
        cpu.mem_map(DATA, 0x10000)
        end = BASE + (destination if destination is not None else site + len(bytes.fromhex(signature)))
        code = thunks | edits | dict(data)
        pages = {(address & ~0xfff) for address in [*code, end] if not DATA <= address < DATA + 0x10000}
        for page in pages:
            cpu.mem_map(page, 0x1000)
        for address, value in code.items():
            cpu.mem_write(address, value)
        all_registers = {"rsp": STACK, "r8": 0x488, "r9": 0x499, "r10": 0x4aa, "r11": 0x4bb,
                         "xmm2": 0x5c22, "eflags": 0x246} | registers
        for name, value in all_registers.items():
            cpu.reg_write(reg(name), value)
        cpu.emu_start(BASE + site, end, count=350)
        assert cpu.reg_read(reg("rip")) == end
        assert cpu.reg_read(reg("rsp")) == STACK
        for name in ("r8", "r9", "r10", "xmm2"):
            assert cpu.reg_read(reg(name)) == all_registers[name], name
        return cpu

    def probe_args(address, log, operation):
        return (address, assemble(f"""
            movabs r11, {log:#x}
            mov [r11],rcx
            mov [r11+8],rdx
            mov [r11+16],r8
            mov [r11+24],r9
            mov [r11+32],rsp
            {operation}
            ret
        """, address))

    def anchor_stub(address, accepted):
        stores = "\n".join(f"mov dword ptr [r8+{i * 4}],{value}"
                           for i, value in enumerate((1, *map(bits, CRANE_POINT))))
        return probe_args(address, TIP_LOG, f"{stores if accepted else ''}\nmov eax,{int(accepted)}")

    def saved_call(cpu, log):
        args = unpack("<5Q", cpu.mem_read(log, 40))
        if args[4] != 0:
            assert args[4] % 16 == 8, (hex(log), hex(args[4]))
        return args[:4]

    def pointer(slot, address=0):
        return slot, pack("<Q", address)

    world = [(WORLD + 0x2e50, pack("<QQ", FLEET, 2)), pointer(WORLD + 0x3178, 1)]
    assert stock.get_data(STOCK_CARRIER_POSE, 10) == bytes.fromhex("5657534881ecc0000000")

    install_lift_deploy(machine, jump, cache_tip=TIP_CACHE - BASE, cache_length=SPAN_CACHE - BASE)
    deploy_stock = probe_args(BASE + STOCK_DEPLOY_LINE, NATIVE_LOG, """
        mov rax,[rdx]
        mov [r11+40],rax
        mov eax,[rdx+8]
        mov [r11+48],eax
        mov eax,[rcx+0x1fc]
        mov [r11+52],eax
    """)
    for ready, accepted, length_ready, span, index, up in (
        (True, True, True, CRANE_SPAN, 1, True), (False, True, True, CRANE_SPAN, 1, False),
        (True, False, True, CRANE_SPAN, 1, False), (True, True, False, CRANE_SPAN, 1, False),
        (True, True, True, -1.0, 1, False), (True, True, True, 0.0, 1, False),
        (True, True, True, CRANE_SPAN, 2, False),
    ):
        length = probe_args(SPAN_STUB, SPAN_LOG, f"mov eax,{bits(span)}\nmovd xmm0,eax")
        cpu = run(DEPLOY_SITE, DEPLOY_CALL, {"rcx": STATE, "rdx": POINT, "r13": WORLD, "rdi": index}, [
            *world, (STATE + 0x1fc, pack("<f", 2.0)), (POINT, pack("<3f", *STOCK_POINT)),
            pointer(TIP_CACHE, TIP_STUB if ready else 0), pointer(SPAN_CACHE, SPAN_STUB if length_ready else 0),
            anchor_stub(TIP_STUB, accepted), length, deploy_stock,
        ])
        if ready and index == 1:
            received = saved_call(cpu, TIP_LOG)
            assert received[:2] == (WORLD, RECORD) and received[3] == BASE + STOCK_CARRIER_POSE
        if ready and accepted and length_ready and index == 1:
            assert saved_call(cpu, SPAN_LOG)[:2] == (WORLD, RECORD)
        native = saved_call(cpu, NATIVE_LOG)
        assert native[0] == STATE
        assert native[1] == (saved_call(cpu, TIP_LOG)[2] + 4 if up else POINT)
        assert unpack("<4f", cpu.mem_read(NATIVE_LOG + 40, 16)) == (
            (*CRANE_POINT, CRANE_SPAN) if up else (*STOCK_POINT, 2.0)
        )

    install_solver_tip(machine, jump, cache_tip=SOLVER_CACHE - BASE)
    solve_stock = probe_args(BASE + STOCK_LIFT_TIP, NATIVE_LOG, "mov dword ptr [rcx],0x71\nmov rax,rcx")
    for ready, accepted in ((True, True), (True, False), (False, False)):
        cpu = run(SOLVER_TIP_SITE, SOLVER_TIP_CALL,
                  {"rcx": POINT, "rdx": NATIVE_RECORD, "rsi": WORLD, "r15": RECORD}, [
            pointer(SOLVER_CACHE, SOLVER_STUB if ready else 0), anchor_stub(SOLVER_STUB, accepted), solve_stock,
        ])
        assert cpu.reg_read(reg("rax")) == POINT
        if ready:
            assert saved_call(cpu, TIP_LOG) == (WORLD, RECORD, POINT, BASE + STOCK_CARRIER_POSE)
        if accepted:
            assert cpu.mem_read(POINT, 16) == pack("<I3f", 1, *CRANE_POINT)
            assert saved_call(cpu, NATIVE_LOG) == (0, 0, 0, 0)
        else:
            assert saved_call(cpu, NATIVE_LOG)[:2] == (POINT, NATIVE_RECORD)
            assert cpu.mem_read(POINT, 4) == pack("<I", 0x71)

    install_hook_selector(machine, jump, cache_hook=HOOK_CACHE - BASE)
    for ready, accepted, on_foot, deployed, index, fleet in (
        (True, True, 0, 1, 1, FLEET), (True, False, 0, 1, 1, FLEET),
        (False, True, 0, 1, 1, FLEET), (True, True, 1, 1, 1, FLEET),
        (True, True, 0, 0, 1, FLEET), (True, True, 0, 1, 2, FLEET),
        (True, True, 0, 1, 1, 0),
    ):
        called = ready and on_foot == 0 and deployed == 1 and index == 1 and fleet != 0
        cpu = run(SELECTOR_HOOK_SITE, SELECTOR_HOOK_LOAD, {"rdx": WORLD, "rax": 37}, [
            (WORLD + 0x2e50, pack("<QQ", fleet, 2)), pointer(WORLD + 0x3178, index),
            (WORLD + 0x100c, bytes((on_foot,))), (WORLD + 0x1464, bytes((deployed,))),
            (WORLD + 0x1304, pack("<3f", *STOCK_POINT)),
            pointer(HOOK_CACHE, HOOK_STUB if ready else 0), anchor_stub(HOOK_STUB, accepted),
        ])
        observed = saved_call(cpu, TIP_LOG)
        if called:
            assert observed[:2] == (WORLD, RECORD) and observed[3] == BASE + STOCK_CARRIER_POSE
        else:
            assert observed == (0, 0, 0, 0)
        xyz = CRANE_POINT if called and accepted else STOCK_POINT
        assert cpu.reg_read(reg("xmm9")) == int.from_bytes(pack("<2f", *xyz[:2]), "little")
        assert cpu.reg_read(reg("xmm10")) == bits(xyz[2])
        assert cpu.reg_read(reg("rax")) == 37 and cpu.reg_read(reg("rdx")) == WORLD
        assert cpu.reg_read(reg("eflags")) == 0x246

    print("Verified seven native deploy, three solver-tip and seven hook-selector cases.", flush=True)
    install_owned_line(machine, jump, cache_length=OWNED_CACHE - BASE,
                       cache_sling=SLING_CACHE - BASE)
    limit_bytes = stock.get_data(STOCK_ROPE_LIMIT, 4)
    limit = unpack("<f", limit_bytes)[0]
    for site, signature, state_register, result, _, crane_write, kind in LINE_SITES:
        offset = 0x238 if kind == "sling" else 0x1fc
        cache, stub_address = (SLING_CACHE, SLING_STUB) if kind == "sling" else (OWNED_CACHE, OWNED_STUB)
        original = limit + 3
        for span in (CRANE_SPAN, 0.0, -1.0, float("nan"), None):
            accepted = span is not None and span > 0
            stub = probe_args(stub_address, SPAN_LOG, f"mov eax,{bits(span or 0)}\nmovd xmm0,eax")
            cpu = run(site, signature, {state_register: STATE, result: bits(original), "rax": 53}, [
                (STATE + 0x1fc, pack("<f", 2.0)), (STATE + 0x238, pack("<f", 2.0)),
                (BASE + STOCK_ROPE_LIMIT, limit_bytes),
                pointer(cache, 0 if span is None else stub_address), stub,
            ])
            stock_result = original if crane_write else limit
            expected = span if accepted else stock_result
            assert cpu.reg_read(reg(result)) & 0xffffffff == bits(expected)
            (written,) = unpack("<f", cpu.mem_read(STATE + offset, 4))
            assert written == (expected if crane_write else 2.0)
            assert saved_call(cpu, SPAN_LOG)[0] == (0 if span is None else STATE)
            assert cpu.reg_read(reg("rax")) == 53 and cpu.reg_read(reg("eflags")) == 0x246

    install_lift_press(machine, jump, cache_pressed=TIP_CACHE - BASE)
    native_hook = PRESS_SITES[1][4]
    for site, original, action, _, accepted in PRESS_SITES:
        results = (None, 0, 1, 2) if action == 0x2d else (None, 0, 1)
        for result in results:
            for root in (0, NATIVE_RECORD):
                if result == 2:
                    destination = native_hook
                elif result == 1:
                    destination = accepted
                else:
                    destination = site + len(bytes.fromhex(original)) if root else NO_NATIVE_PRESSES
                callback = probe_args(TIP_STUB, TIP_LOG, f"mov eax,{result or 0}")
                cpu = run(site, original, {"rax": root, "rcx": 77, "rdx": 88,
                                            "r13": WORLD, "rbp": DATA + 0x9000}, [
                    pointer(DATA + 0x9000 + 0x3290, WORLD),
                    pointer(TIP_CACHE, TIP_STUB if result is not None else 0), callback,
                ], destination=destination)
                assert saved_call(cpu, TIP_LOG)[:2] == ((WORLD, action) if result is not None else (0, 0))
                assert cpu.reg_read(reg("rax")) == root
                assert cpu.reg_read(reg("rcx")) == 77 and cpu.reg_read(reg("rdx")) == 88
                if result:
                    assert cpu.reg_read(reg("eflags")) == 0x246

    stock.close()
    print("Verified 25 native line overrides and 14 single-press dispatch and fallback cases.")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
