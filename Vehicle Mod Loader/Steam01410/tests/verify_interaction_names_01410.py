"""Check both rental and purchase UI routes against a full Steam 0.1.4.10 build.

Pass a full fleet runtime, optionally followed by a separate rail runtime.
"""
from struct import pack, unpack
import sys

import pefile
from unicorn.x86_const import (
    UC_X86_REG_RAX as AX, UC_X86_REG_RBX as BX, UC_X86_REG_RCX as CX,
    UC_X86_REG_RDX as DX, UC_X86_REG_RSI as SI, UC_X86_REG_RDI as DI,
    UC_X86_REG_RBP as BP, UC_X86_REG_R8 as R8, UC_X86_REG_R9 as R9,
    UC_X86_REG_R12 as R12, UC_X86_REG_R13 as R13, UC_X86_REG_R14 as R14,
    UC_X86_REG_R15 as R15,
)
import verify_dealer_01410 as v
from dealer_catalogue_01410 import BASE, OFFERS, MAN_ID
from uk_tipper_dealer_01410 import UK, DADA, MAN_TIPPER, MAN_FLATBED, MAN_DRAWBAR, CARGO_BODIES


def read_slice(cpu, output):
    ptr, size = unpack("<QQ", cpu.mem_read(output, 16))
    assert 0 < size < 128
    return v.image.get_data(ptr - BASE, size)


def prompts(kind, key, expected):
    record = v.fleet
    writes = [(record+8, pack("<QQ", v.identifier, len(key))),
              (record+0x616, bytes([kind])), (v.identifier, key)]
    out = v.frame + 0x200
    for site, end, registers in (
        (0x4B83E38, 0x4B83E47, {DI: record, SI: out}),
        (0x4BB90C4, 0x4BB90D4, {AX: record-0x620, CX: 0x620, BX: out}),
        (0x4BB5B97, 0x4BB5BAD, {AX: record, BP: out-0xfe0}),
        (0x4B84927, 0x4B84936, {DI: record, SI: out}),
        (0x4BB7074, 0x4BB7080, {CX: kind, SI: record, DI: out}),
    ):
        cpu, _ = v.run(site, [BASE+end], registers, writes)
        title = read_slice(cpu, out)
        assert title == expected, (hex(site), key, title, expected)
        for offset, table in ((16, 0xA238C40), (24, 0xA238D38)):
            assert cpu.mem_read(out+offset, 8) == v.image.get_data(table+kind*8, 8)
    for site in (0x4B7E607, 0x4BB15D7, 0x4BB3EA5):
        cpu, _ = v.run(site, [BASE+site+32], {AX: record}, writes)
        assert v.leaf_cstring(cpu, CX, DX) == expected, (hex(site), key)
        assert cpu.reg_read(AX) == kind*8
    for site, reg in ((0x4BB36D0, SI), (0x4BB47CA, DX)):
        cpu, _ = v.run(site, [BASE+site+5], {reg: record, CX: kind}, writes)
        assert v.leaf_cstring(cpu, AX, DX) == expected, (hex(site), key)


def stock(kind):
    ptr, = unpack("<Q", v.image.get_data(0xA238B48+kind*8, 8))
    size, = unpack("<Q", v.image.get_data(0xA23CF80+kind*8, 8))
    return v.image.get_data(ptr-BASE, size)


def check_register(offer, trailer):
    kind = offer.kind
    for start, end, reg in ((0x312776E, 0x31278FF, R15), (0x3127B64, 0x3127CFC, R14)):
        cpu, _ = v.run(start, [BASE+end], {reg: v.order+0x60, BP: v.frame},
                       [(v.order+0x5c, bytes([2 if trailer else 0, kind]))])
        assert v.leaf_cstring(cpu, AX, DX) == offer.title, (hex(start), kind)
    if trailer:
        for site, end in ((0x4C8FF00, 0x4C90080), (0x4C90D96, 0x4C90F20)):
            cpu, _ = v.run(site, [BASE+end], {AX: kind, BP: v.frame})
            assert v.leaf_cstring(cpu, R8, R9) == offer.title
        for site, end, reg in ((0x4B50044, 0x4B50159, R14), (0x4B55590, 0x4B5569F, BX),
                               (0x4C805D3, 0x4C806D1, R13), (0x4C95696, 0x4C957A1, BP)):
            cpu, _ = v.run(site, [BASE+end], {reg: v.frame if reg == BP else kind},
                           [(v.frame+0x798, bytes([kind]))])
            assert v.leaf_cstring(cpu, R15 if reg == BP else AX,
                                 R12 if reg == BP else DX) == offer.title
        return
    cpu, _ = v.run(0x31274EE, [BASE+0x312753E], {BP: v.frame, R15: v.order+0x60},
                   [(v.order+0x5d, bytes([kind]))])
    assert read_slice(cpu, v.frame+0xb8) == offer.title
    for site, end in ((0x4C8FE00, 0x4C90080), (0x4C90CDE, 0x4C90F20)):
        cpu, _ = v.run(site, [BASE+end], {AX: kind, BP: v.frame})
        assert v.leaf_cstring(cpu, R8, R9) == offer.title


def pending(offer, site, number):
    cpu, _ = v.run(site, [BASE+0x4BC4C8D], {BP: v.frame, DX: v.world, BX: offer.kind,
                                             SI: 0, R12: 0, DI: v.world},
                   [(v.world+0x2e58, pack("<Q", number))])
    template = cpu.reg_read(DX)-BASE
    if offer.numbered_slug is None:
        assert v.image.get_data(template+1, len(MAN_ID)) == MAN_ID
        return MAN_ID
    assert v.image.get_data(template, 19) == b"\x0eruntime-spawn-\xc0\x01-\xc0"
    args = cpu.reg_read(R8)
    n, = unpack("<Q", cpu.mem_read(args, 8))
    slug, = unpack("<Q", cpu.mem_read(args+16, 8))
    assert unpack("<Q", cpu.mem_read(n, 8))[0] == number
    assert read_slice(cpu, slug) == offer.numbered_slug
    return b"runtime-spawn-%d-" % number + offer.numbered_slug


def transport(kind, key, expected, *, trailer=False, index=1, count=2):
    # Slot zero is deliberately unrelated. The active subject and pending
    # order may differ, so give each route a different selection.
    tag = 3 if trailer else 2
    stride, kind_offset, text, array = ((0x238, 0x230, 0x48, 0x29f8) if trailer
                                         else (0x620, 0x616, 8, 0x2e50))
    record = v.fleet + stride
    packed = bytes((tag, kind, 0x89))
    subject = pack("<QQ", tag-2, index)
    world = v.world
    writes = [(world+array, pack("<QQ", v.fleet, count)),
              (record+text, pack("<QQ", v.identifier, len(key))),
              (record+kind_offset, bytes([kind])), (v.identifier, key),
              (world+0x10b7, packed)]
    for start, end, regs, extra in (
        (0x4B7B2D5, 0x4B7B2EF, {R13: world}, [(world+0x1078, subject)]),
        (0x756E5D6, 0x756E5EA, {DI: world, BP: v.frame},
         [(world+0x1078, subject), (v.frame-0x1c, packed)]),
        (0x756E906, 0x756E932, {CX: world}, [(world+0x1088, subject)]),
        (0x4C8A05E, 0x4C8A06F, {BP: v.frame},
         [(v.frame+0x18, pack("<QQ", index, world)), (v.frame+0x47, packed[:1]),
          (v.frame+0x2c, packed[1:]+bytes(2))]),
        (0x743B7AA, 0x743B7EA, {DX: world, R8: tag-2, R9: index}, []),
    ):
        if start == 0x743B7AA and index >= count:
            # A missing order row must retain the native equipment fallback.
            end = 0x743B7C7
            wanted = b"EQUIPMENT"
        else:
            wanted = expected
        cpu, _ = v.run(start, [BASE+end], regs, writes+extra)
        title = v.leaf_cstring(cpu, AX, DX)
        assert title == wanted, (hex(start), key, title, wanted)
        assert cpu.reg_read(v.RSP) == v.stack
        assert cpu.mem_read(world+0x10b7, 3) == packed
        assert cpu.mem_read(record+kind_offset, 1) == bytes([kind])
        assert cpu.mem_read(v.identifier, len(key)) == key
        if start == 0x756E5D6:
            assert cpu.reg_read(DI) == int.from_bytes(packed, "little")


def transport_fleet(trailers):
    for item in OFFERS:
        key = b"runtime-spawn-42-"+item.numbered_slug if item.numbered_slug else MAN_ID
        transport(item.stock_kind, key, item.title)
        transport(item.stock_kind, b"runtime-spawn-42-stock", stock(item.stock_kind))
    for item in trailers:
        transport(item.stock_kind, item.prefix+b"17", item.title, trailer=True)
        for alias in item.legacy:
            transport(item.stock_kind, alias, item.title, trailer=True)
        transport(item.stock_kind, item.prefix+b"x",
                  (b"LOW LOADER", b"PLATFORM TRAILER")[item.stock_kind], trailer=True)
    transport(25, b"runtime-spawn-NaN-volvo-ec530el", b"EX-76")
    transport(25, b"runtime-spawn-7-volvo-ec950el", b"EX-76", count=1)
    transport(0, b"runtime-spawn-66-class66", b"EX-25")
    print("Machine Transport HUD, cycle, confirmation, cost and row names pass")


def check_fleet():
    for offer in OFFERS:
        check_register(offer, False)
        for site, number in ((0x4C7901E, 7), (0x4BC1BD8, 42)):
            key = pending(offer, site, number)
            prompts(offer.stock_kind, key, offer.title)
        prompts(offer.stock_kind, b"runtime-spawn-7-stock", stock(offer.stock_kind))
        if offer.numbered_slug:
            prompts(offer.stock_kind, b"runtime-spawn-NaN-"+offer.numbered_slug, stock(offer.stock_kind))
            prompts(9, key, stock(9))
    trailers = (UK, DADA, MAN_TIPPER, MAN_FLATBED, MAN_DRAWBAR, *CARGO_BODIES)
    transport_fleet(trailers)
    for offer in trailers:
        check_register(offer, True)
    print(f"Rental and owned names for {len(OFFERS)} machines, {len(trailers)} trailer titles, "
          "ten interaction paths, stock and invalid ID fallbacks pass")


if __name__ == "__main__":
    check_fleet()
    if len(sys.argv) == 3:
        v.image.close()
        v.image = pefile.PE(sys.argv[2], fast_load=True)
        v.image_end = BASE + v.image.OPTIONAL_HEADER.SizeOfImage
        prompts(0, b"runtime-spawn-66-class66", b"Beckdale Rail BDR 64018")
        prompts(0, b"runtime-spawn-66-volvo-ewr130e", b"EX-25")
        transport(0, b"runtime-spawn-66-class66", b"Beckdale Rail BDR 64018")
        transport(0, b"runtime-spawn-66-volvo-ewr130e", b"EX-25")
        print("Beckdale rail interaction and stock fallback pass")
