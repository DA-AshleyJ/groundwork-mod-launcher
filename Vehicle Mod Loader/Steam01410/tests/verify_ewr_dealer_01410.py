"""Verify dealer, delivery and ownership of the EWR130E alongside the unchanged EX-25."""
from pathlib import Path
from struct import pack, unpack
import sys


here = Path(__file__).resolve().parent
if here.name == "tests":
    sys.path[:0] = [str(here), str(here.parent), str(here.parents[1]), str(here.parents[2])]

from verify_dealer_01410 import (
    BASE, RAX, RBP, RBX, RCX, RDI, RDX, R8, R9, R14,
    ROW_COUNT, ROW_SIZE, delivery_flag, fleet, frame, identifier, image, leaf_cstring,
    order, returned, run, stack, world,
)


EWR, EX = 8, 0
TITLE = b"Volvo EWR130E"
STOCK_TITLE = b"EX-25"
SLUG = b"volvo-ewr130e"


def relative_target(site, size):
    return site + size + unpack("<i", image.get_data(site + size - 4, 4))[0]


def catalogue():
    display = relative_target(0x4C57880, 7)
    count = unpack("<i", image.get_data(0x4C579C4, 4))[0] // ROW_SIZE
    rows = [image.get_data(display + i * ROW_SIZE + 52, 2) for i in range(count)]
    assert rows[2] == bytes((0, EX)) and rows.count(bytes((0, EX))) == 1
    assert rows.count(bytes((0, EWR))) == 1
    row = rows.index(bytes((0, EWR)))
    assert row >= ROW_COUNT
    name, size = unpack("<QQ", image.get_data(display + row * ROW_SIZE, 16))
    assert image.get_data(name - BASE, size) == b"Wheeled Excavator"
    cpu, _ = run(0x4C80DF8, [returned], {RDX: EWR})
    assert image.get_data(cpu.reg_read(RAX) - BASE + 52, 2) == bytes((0, EWR))
    run(0x4C80DF8, [BASE + 0x4C80DFD], {RDX: EX})
    for site in (0x4C80890, 0x4C809E0, 0x4C80B40):
        cpu, _ = run(site, [returned], {RCX: 0, RDX: EWR})
        assert leaf_cstring(cpu, RAX, RDX) == (b"gwm17" if site == 0x4C80B40 else TITLE)
        run(site, [BASE + site + 7], {RCX: 0, RDX: EX})
    cpu, _ = run(0x4C57A38, [BASE + 0x4C57B1C], {RDI: 0, RBX: EWR})
    assert cpu.reg_read(RAX) == row
    run(0x4C57A38, [BASE + 0x4C57A42], {RDI: 0, RBX: EX})
    for kind, title in ((EWR, TITLE), (EX, STOCK_TITLE)):
        cpu, _ = run(0x78EE9A0, [returned], {RCX: kind})
        assert leaf_cstring(cpu, RAX, RDX) == title
        for site, end in ((0x4C8FE00, 0x4C90080), (0x4C90CDE, 0x4C90F20)):
            cpu, _ = run(site, [BASE + end], {RAX: kind, RBP: frame})
            assert leaf_cstring(cpu, R8, R9) == title, (hex(site), kind)
    print("EWR130E dealer row, preview, both Owned Fleet labels and stock EX-25 pass")


def delivery():
    for kind, tag in ((EWR, EWR), (EX, 0)):
        cpu, _ = run(0x757A4F8, [BASE + 0x757A4FE], {RAX: order, RBP: frame}, [
            (order + 0x11C8, bytes((kind,))), (delivery_flag, b"\xff"),
        ])
        assert cpu.reg_read(RBX) & 255 == EX
        assert cpu.mem_read(delivery_flag, 1) == bytes((tag,))
        cpu, _ = run(0x739DAF0, [BASE + 0x739DAFE], {RBP: frame, RCX: identifier, RAX: 6},
                     [(delivery_flag, bytes((tag,)))])
        assert cpu.mem_read(delivery_flag, 1) == b"\0"
        ctor = unpack("<QQ", cpu.mem_read(frame + 0x808, 16))
        cpu, _ = run(0x4BC4C4B, [BASE + 0x4BC4C55], {R9: kind, RAX: identifier, RDX: 6})
        pending = unpack("<QQ", cpu.mem_read(stack + 0x28, 16))
        for ptr, size in (ctor, pending):
            if kind == EWR:
                assert image.get_data(ptr - BASE, size) == SLUG
            else:
                assert (ptr, size) == (identifier, 6)
    print("EWR130E purchase dispatch to kind 0, pending and delivered slugs, stock dispatch pass")


def ownership_and_binding():
    for kind, slug, expected in (
        (EX, b"runtime-spawn-7-" + SLUG, EWR),
        (EX, b"runtime-spawn-12345-" + SLUG, EWR),
        (EX, b"runtime-spawn-NaN-" + SLUG, EX),
        (EX, b"runtime-spawn-7-ex-25", EX),
        (EX, b"spawn-36dbfe86-ce03-4958-b055-f89edfd090a9", EX),
        (25, b"runtime-spawn-7-" + SLUG, 25),
    ):
        machine = [(fleet + 0x616, bytes((kind,))), (fleet + 8, pack("<QQ", identifier, len(slug))),
                   (identifier, slug)]
        for view in (EWR, EX):
            end = 0x4C8EF7A if expected == view else 0x4C8EF50
            cpu, _ = run(0x4C8EF63, [BASE + end], {R14: fleet, RBP: frame},
                         [*machine, (frame + 0x798, bytes((view,)))])
            assert cpu.reg_read(R14) == fleet + 0x620

if __name__ == "__main__":
    catalogue()
    delivery()
    ownership_and_binding()
    print("Numbered EWR130E identities and EX-25 are counted independently")
