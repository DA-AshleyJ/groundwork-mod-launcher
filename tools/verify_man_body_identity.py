"""Exercise every installed MAN body predicate against legacy and typed IDs."""

from argparse import ArgumentParser
from pathlib import Path
from struct import unpack
import sys

import pefile
from unicorn import Uc, UC_ARCH_X86, UC_MODE_64
from unicorn import x86_const

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from runtime.man_body_identity import BODY_ID_PREFIX, BODY_SUFFIXES, identify_body, seed_body_predicates


def verify(seed, candidate, bulk_tippers=False):
    source, runtime = [pefile.PE(str(path), fast_load=True) for path in (seed, candidate)]
    base = runtime.OPTIONAL_HEADER.ImageBase
    assert base == source.OPTIONAL_HEADER.ImageBase
    identity_address = 0x200000
    stack_pointer = 0x300800
    register_names = ("RAX", "RCX", "RDX", "RBX", "RBP", "RSP", "RSI", "RDI",
                      *(f"R{index}" for index in range(8, 16)))
    registers = [getattr(x86_const, "UC_X86_REG_" + name) for name in register_names]
    pointer_values = dict.fromkeys(registers, 0x105500AA)
    pointer_values[x86_const.UC_X86_REG_RSP] = stack_pointer
    cases = [*(BODY_ID_PREFIX + bytes((suffix,)) for suffixes in BODY_SUFFIXES for suffix in suffixes),
             BODY_ID_PREFIX + b"2", BODY_ID_PREFIX + b"/", BODY_ID_PREFIX + b"[",
             BODY_ID_PREFIX + b"{", BODY_ID_PREFIX[:-1] + b"_a"]

    for site, original, register, body_type in seed_body_predicates(source):
        patched = runtime.get_data(site - base, len(original))
        if body_type == 0 and not bulk_tippers:
            assert patched == original, f"Singleton tipper check changed at {site:#x}"
            continue
        assert patched[0] == 0xE9, f"Missing body predicate at {site:#x}"
        stub = site + 5 + unpack("<i", patched[1:5])[0]
        resume = site + len(original)
        cpu = Uc(UC_ARCH_X86, UC_MODE_64)
        pages = {site & -4096, (site + len(original)) & -4096, stub & -4096, (stub + 100) & -4096}
        for page in pages:
            cpu.mem_map(page, 4096)
            cpu.mem_write(page, runtime.get_data(page - base, 4096))
        cpu.mem_map(identity_address, 4096)
        cpu.mem_map(stack_pointer & -4096, 4096)
        body_register = getattr(x86_const, "UC_X86_REG_" + register.upper())
        expected_regs = pointer_values | {body_register: identity_address}
        for identity in cases:
            cpu.mem_write(identity_address, identity)
            for reg, value in expected_regs.items():
                cpu.reg_write(reg, value)
            cpu.emu_start(site, resume, count=30)
            assert cpu.reg_read(x86_const.UC_X86_REG_RIP) == resume, f"Bad continuation at {site:#x}"
            assert all(cpu.reg_read(reg) == value for reg, value in expected_regs.items()), f"Register clobber at {site:#x}"
            matched = bool(cpu.reg_read(x86_const.UC_X86_REG_EFLAGS) & 0x40)
            assert matched == (identify_body(identity) == body_type), (hex(site), identity, body_type)
    if bulk_tippers:
        print("MAN body predicates retain both legacy IDs and recognise both typed instance ranges")
    else:
        print("MAN predicates support multiple flatbeds and preserve singleton bulk-tipper behaviour")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("seed", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--bulk-tippers", action="store_true")
    verify(**vars(parser.parse_args()))
