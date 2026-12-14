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
TITLE = b"Dunfell W14"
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


def buckets():
    # Exercise the three independent dealer paths, including unrelated offers
    # and a trailer with the same numeric ID. 0x23 means no bucket.
    for category, kind, expected in (
        (0, EX, (2, 1, 0)), (0, EWR, (2, 1, 0)), (0, 1, (6, 5, 4)),
        (0, 13, (25, 30, 18)), (0, 27, (24, 35, 21)),
        (0, 7, (35, 35, 35)), (2, EWR, (35, 35, 35)),
    ):
        cpu, _ = run(0x4C93C07, [BASE + 0x4C93CCA], {RBP: frame, RAX: 0x232323}, [
            (frame + 0x7C0, bytes([category])), (frame + 0x700, pack("<I", kind)),
            (frame + 0x768, pack("<Q", world)),
        ])
        assert cpu.mem_read(frame + 0x70C, 3) == bytes(expected)
        for slot, bucket in enumerate(expected):
            _, stop = run(0x4C8DBF6, [BASE + 0x4C8DDA6, BASE + 0x4C8DEA0],
                          {RBP: frame, R9: category, RCX: identifier},
                          [(frame + 0x7C8, pack("<I", kind)), (identifier, pack("<Q", slot))])
            assert (stop == BASE + 0x4C8DDA6) == (bucket != 35)
            cpu, _ = run(0x4C7DD70, [returned], {RDX: category, R8: kind, RCX: slot})
            assert cpu.reg_read(RAX) & 255 == bucket
            if category == 0 and kind in (EX, EWR):
                cpu, _ = run(0x4C714DB, [BASE + 0x4C7152B],
                             {RCX: world, RAX: order, RBP: frame}, [
                    (world, pack("<Q", fleet)), (fleet + 0x226, bytes([category, kind])),
                    (order + 8, pack("<Q", slot)),
                ])
                assert cpu.mem_read(frame + 0x19D4, 2) == bytes([19, bucket])
                assert cpu.reg_read(RDI) == (9800, 5900, 7300)[slot]
    print("W14 and EX-25 bucket rows, buy/sell selection, order IDs, prices and controls pass")


def tiltrotator():
    from unicorn.x86_const import UC_X86_REG_R13 as R13, UC_X86_REG_R15 as R15

    def amount(cpu, address):
        return unpack("<Q", cpu.mem_read(address, 8))[0]

    for category, kind, price in ((0, EWR, 32000), (0, EX, 32000), (0, 1, 42000),
                                   (0, 7, 0), (0, 13, 0), (2, EWR, 0)):
        cpu, _ = run(0x4C8D96E, [BASE + 0x4C8D98E], {RBP: frame, R9: category, RDI: kind})
        assert cpu.mem_read(frame + 0x778, 1) == bytes([not price])
        row = (identifier + 0x34, bytes([category, kind]))
        for enabled in (0, 1):
            selection = [(world + 0x226, bytes([category, kind])), (world + 0x232, bytes([enabled]))]
            cpu, _ = run(0x4B4C990, [returned], {RCX: world}, selection)
            assert cpu.mem_read(world + 0x232, 1) == bytes([enabled ^ bool(price)])
            cpu, _ = run(0x4C9276B, [BASE + 0x4C92892],
                         {RBP: frame, R9: int(category == 0), RBX: category}, [
                *selection, (frame + 0x788, pack("<Q", world)), (frame + 0x798, pack("<Q", kind)),
                (frame + 0x7C0, pack("<Q", category)),
            ])
            assert cpu.reg_read(R15) == enabled * price
            cpu, _ = run(0x4C781EA, [BASE + 0x4C7831F], {RBP: frame, RAX: kind, RCX: world},
                         [*selection, (frame + 0x1990, bytes([category]))])
            assert amount(cpu, frame + 0x18C8) == enabled * price
            cpu, _ = run(0x4C744F3, [BASE + 0x4C75993], {RBP: frame, RAX: identifier}, [
                *selection, row, (frame + 0x19E0, pack("<Q", order)), (order, pack("<Q", world)),
            ])
            assert amount(cpu, frame + 0x13B0 + 0x20) == enabled * price
            cpu, _ = run(0x4C92D16, [BASE + 0x4C92D3E], {RBP: frame, RCX: enabled},
                         [row, (frame + 0x7A8, pack("<Q", identifier))])
            assert cpu.reg_read(R8) == enabled * price
            if price:
                cpu, _ = run(0x4C95238, [BASE + 0x4C9545B], {RBP: frame},
                             [(frame + 0x700, pack("<I", kind))])
                assert cpu.reg_read(RDX) == price
            cpu, _ = run(0x4C7A76A, [BASE + 0x4C7A7D7],
                         {RCX: category, RDX: kind, R9: world, RAX: identifier, RDI: order}, selection)
            assert cpu.mem_read(order + 0x11C8, 1) == bytes([kind])
            assert cpu.mem_read(order + 0x11CB, 1) == bytes([enabled if price else 0])
            if kind == EWR and not category:
                cpu, _ = run(0x757B8A7, [BASE + 0x757A5F0],
                             {RBP: frame, R13: world, R15: 1, RDI: enabled},
                             [(world + 0x2E50, pack("<QQ", fleet, 1))])
                assert cpu.mem_read(fleet + 0x611, 1) == bytes([enabled])
                assert cpu.mem_read(fleet + 0x60B, 1) == bytes([1 - enabled])
    print("Tiltrotator visibility, toggle, purchase, hire, delivery and stock controls pass")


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
    buckets()
    tiltrotator()
    delivery()
    ownership_and_binding()
    print("Numbered EWR130E identities and EX-25 are counted independently")
