"""Check per-instance cabin placements and tail calls into the stock lookup."""
from pathlib import Path
from struct import pack
import sys
from types import SimpleNamespace

from keystone import Ks, KS_ARCH_X86, KS_MODE_64
import pefile
from unicorn import Uc, UcError, UC_ARCH_X86, UC_MODE_64, UC_HOOK_CODE
from unicorn.x86_const import (UC_X86_REG_R8, UC_X86_REG_R9, UC_X86_REG_R13, UC_X86_REG_RAX,
                               UC_X86_REG_RBP, UC_X86_REG_RCX, UC_X86_REG_RDX,
                               UC_X86_REG_RIP, UC_X86_REG_RSI, UC_X86_REG_RSP)
from build_playthrough_models import literal, match_numbered
from crane_rig_01410 import DRIVER_EYE
from scania_cab_binding_01410 import (CAMERA, CRANE_CAMERA_MODE_SITES, CRANE_CAMERA_MODE_WRITE_SITES,
                                    WORKER, EYE, SEAT_TRIM, EX76_CAMERA_PIVOT_Y, install)

BASE = 0x140000000
chunks = {}
sites = {}


def thunk(source, hook_inside=None):
    address = BASE + 0xd001000 + len(chunks) * 4096
    chunks[address] = bytes(Ks(KS_ARCH_X86, KS_MODE_64).asm(source, address)[0])
    return address - BASE


def run(site, original, patched, kind, identity, point):
    cpu = Uc(UC_ARCH_X86, UC_MODE_64)
    cpu.mem_map(0x210000, 0x20000)
    for address, data in chunks.items():
        cpu.mem_map(address, 4096)
        cpu.mem_write(address, data)
    address = BASE + site
    cpu.mem_map(address & ~4095, 4096)
    cpu.mem_write(address, patched)
    native = BASE + (CAMERA if site == 0x4484659 else WORKER)
    cpu.mem_map(native & ~4095, 4096)
    cpu.mem_write(native, b"\xc3")
    output, world, fleet = 0x216000, 0x220000, 0x225000
    record, sp = fleet + 0x620, 0x21d000
    embedded_pointer = len(original) > 5
    bp = output - 0x250 if embedded_pointer else 0x218000
    for location, value in ((sp+0x88,record),(bp+0xba0,world),(bp+0x710,1),
                            (world+0x3178,1),(world+0x2e58,2),(world+0x2e50,fleet),
                            (record+8,0x228000),(record+16,len(identity))):
        cpu.mem_write(location, pack("<Q", value))
    cpu.mem_write(0x228000, identity)
    cpu.mem_write(record+0x616, bytes([kind]))
    for reg,value in ((UC_X86_REG_RSP,sp),(UC_X86_REG_RBP,bp),(UC_X86_REG_RSI,world),
                      (UC_X86_REG_RDX,kind),(UC_X86_REG_RCX,0x620 if embedded_pointer else output),
                      (UC_X86_REG_RAX,fleet)):
        cpu.reg_write(reg,value)
    calls = []
    def observe(context, pc, size, _):
        if pc == native:
            calls.append((context.reg_read(UC_X86_REG_RCX), context.reg_read(UC_X86_REG_RDX)))
    cpu.hook_add(UC_HOOK_CODE, observe)
    cpu.emu_start(address, address + len(original), count=300)
    assert cpu.reg_read(UC_X86_REG_RIP) == address + len(original), (hex(site), kind, identity, point)
    assert cpu.reg_read(UC_X86_REG_RSP) == sp
    camera = native == BASE + CAMERA
    result_size = 16 if camera else 12
    expected = (pack("<I3f", 1, *point) if camera else pack("<3f", *point)) if point else bytes(result_size)
    assert bytes(cpu.mem_read(output, result_size)) == expected, (hex(site), kind, identity, point)
    assert calls == ([] if point else [(output, kind)])


def run_camera_mode_route(site, patched, record_expr, exits, kind, identity, expected,
                          *, remember_mode=None):
    cpu = Uc(UC_ARCH_X86, UC_MODE_64)
    base = 0x210000
    cpu.mem_map(base, 0x10000)
    for address, data in chunks.items():
        cpu.mem_map(address, 4096)
        cpu.mem_write(address, data)
    address = BASE + site
    cpu.mem_map(address & ~4095, 4096)
    cpu.mem_write(address, patched)
    record = base + 0x1000
    name = base + 0x2000
    cpu.mem_write(record + 8, pack("<QQ", name, len(identity)))
    cpu.mem_write(record + 0x616, bytes([kind]))
    cpu.mem_write(name, identity)
    registers = {"rax": UC_X86_REG_RAX, "rcx": UC_X86_REG_RCX, "rdx": UC_X86_REG_RDX,
                 "r8": UC_X86_REG_R8, "r9": UC_X86_REG_R9}
    values = {reg: 0x333 + i for i, reg in enumerate(registers)}
    if remember_mode is not None:
        values.update(rcx=0, rdx=2)
    parts = record_expr.split("+")
    if len(parts) == 1:
        values[parts[0]] = record
    else:
        values[parts[0]] = record - values[parts[1]]
    for reg, value in values.items():
        cpu.reg_write(registers[reg], value)
    cpu.reg_write(UC_X86_REG_RSP, base + 0x3000)
    destinations = {BASE + target for target in exits}
    mapped_pages = {address & ~4095}
    for target in destinations:
        page = target & ~4095
        if page not in mapped_pages:
            cpu.mem_map(page, 4096)
            mapped_pages.add(page)
        cpu.mem_write(target, b"\xcc")
    called = []

    def stop_at_route(context, pc, size, _):
        if pc in destinations:
            called.append(pc)
            context.emu_stop()

    cpu.hook_add(UC_HOOK_CODE, stop_at_route)
    try:
        cpu.emu_start(address, 0, count=200)
    except UcError as error:
        raise AssertionError(f"Camera mode hook {site:#x} reached "
                             f"{cpu.reg_read(UC_X86_REG_RIP):#x} for {identity!r}") from error
    assert called == [BASE + expected]
    if remember_mode:
        values["rcx"] = values["rdx"]
    assert all(cpu.reg_read(registers[reg]) == value for reg, value in values.items())
    assert cpu.reg_read(UC_X86_REG_RSP) == base + 0x3000


def run_cycle_camera(steam, identity, mode, expected):
    cycle, store, end = 0x758012B, 0x75801FA, 0x7580211
    cpu = Uc(UC_ARCH_X86, UC_MODE_64)
    cpu.mem_map((BASE + cycle) & ~4095, 4096)
    cpu.mem_write(BASE + cycle, steam.get_data(cycle, end - cycle))
    for site in (cycle, store):
        cpu.mem_write(BASE + site, sites[site][1])
    for address, data in chunks.items():
        cpu.mem_map(address, 4096)
        cpu.mem_write(address, data)
    record, name, world = 0x210000, 0x211000, 0x212000
    cpu.mem_map(record, 0x10000)
    cpu.mem_write(record + 8, pack("<QQ", name, len(identity)))
    cpu.mem_write(record + 0x616, b"\x14")
    cpu.mem_write(name, identity)
    cpu.mem_write(world + 0x31B3, bytes([mode]))
    for register, value in ((UC_X86_REG_RAX, record), (UC_X86_REG_RCX, mode),
                            (UC_X86_REG_RDX, record - 0x620), (UC_X86_REG_R8, 0x620),
                            (UC_X86_REG_R13, world), (UC_X86_REG_RSP, 0x218000)):
        cpu.reg_write(register, value)

    cpu.emu_start(BASE + cycle, BASE + end, count=256)
    assert cpu.reg_read(UC_X86_REG_RIP) == BASE + end
    for location in (record + 0x615, world + 0x31B3, world + 0x6944):
        assert bytes(cpu.mem_read(location, 1)) == bytes([expected])


if __name__ == "__main__":
    steam = pefile.PE(str(Path(sys.argv[1])), fast_load=True)
    ec950_eye = (1.45346, 3.6982, 1.30602)
    ec950_trim = (0.13846, 0.9982, 0.44802)
    ec950_camera = (ec950_eye[0], ec950_eye[1] - EX76_CAMERA_PIVOT_Y, ec950_eye[2])
    ec530_eye = (1.116, 2.88875, 0.557)
    ec530_camera = (ec530_eye[0], ec530_eye[1] - EX76_CAMERA_PIVOT_Y, ec530_eye[2])
    ec950_rig = {"cameras": {"cabin": ec950_eye}, "driver_seat_trim": ec950_trim}
    install(BASE, thunk, lambda s,o,p: sites.update({s:(o,p)}),
            lambda op,a,b: op+pack("<i",b-a-5), literal, match_numbered,
            ec530_rig=SimpleNamespace(cabin_camera_m=ec530_eye),
            ec950_rig=ec950_rig, crane_eye=DRIVER_EYE)
    camera_tests = 0
    mode_tests = 0
    mode_sites = {site: (record, full_modes)
                  for site, _, record, full_modes in CRANE_CAMERA_MODE_SITES}
    for site,(old,new) in sites.items():
        assert steam.get_data(site,len(old)) == old
        if site in CRANE_CAMERA_MODE_WRITE_SITES:
            resume = site + len(old)
            for kind, identity, remember in (
                (20, b"runtime-spawn-146-liebherr-ltm1050", True),
                (20, b"dr-64", False),
                (20, b"runtime-spawn-x-liebherr-ltm1050", False),
                (18, b"tt-64", True),
            ):
                run_camera_mode_route(site, new, "rax", (resume,), kind, identity, resume,
                                      remember_mode=remember)
                mode_tests += 1
            continue
        if site in mode_sites:
            record, full_modes = mode_sites[site]
            drill_modes = site + len(old)
            for kind, identity, expected in (
                (20, b"runtime-spawn-146-liebherr-ltm1050", full_modes),
                (20, b"dr-64", drill_modes),
                (20, b"runtime-spawn-x-liebherr-ltm1050", drill_modes),
                (20, b"runtime-spawn-146-liebherr-ltm1050-extra", drill_modes),
                (18, b"runtime-spawn-42-scania-xt-6x4", full_modes),
            ):
                run_camera_mode_route(site, new, record, (drill_modes, full_modes),
                                      kind, identity, expected)
                mode_tests += 1
            continue
        scania_point = EYE if site == 0x4484659 else SEAT_TRIM
        ec950_point = ec950_camera if site == 0x4484659 else ec950_trim
        for kind, identity, point in (
            (18, b"runtime-spawn-42-scania-xt-6x4", scania_point),
            (25, b"runtime-spawn-17-volvo-ec950el", ec950_point),
            (20, b"runtime-spawn-146-liebherr-ltm1050", DRIVER_EYE if site == 0x4484659 else None),
            (20, b"dr-64", None),
            (25, b"runtime-spawn-2-volvo-ec530el", ec530_camera if site == 0x4484659 else None),
            (25, b"runtime-spawn-x-volvo-ec530el", None),
            (18, b"tt-64", None),
            (18, b"runtime-spawn-x-scania-xt-6x4", None),
            (9, b"runtime-spawn-42-scania-xt-6x4", None),
            (25, b"ex-76", None),
            (25, b"runtime-spawn-x-volvo-ec950el", None),
            (18, b"runtime-spawn-17-volvo-ec950el", None),
        ):
            run(site, old, new, kind, identity, point)
            camera_tests += 1
    for identity, modes in ((b"runtime-spawn-146-liebherr-ltm1050", (1, 2, 0)),
                            (b"dr-64", (1, 0, 0))):
        for mode, expected in enumerate(modes):
            run_cycle_camera(steam, identity, mode, expected)
    print(f"Passed {camera_tests} cab placement, {mode_tests} camera mode route, and 6 cycle-state checks.")
