"""Exercise the Steam 0.1.4.10 dealer routes in Unicorn without opening a save."""
from struct import pack, unpack
import sys

import pefile
from unicorn import Uc, UC_ARCH_X86, UC_MODE_64, UC_HOOK_CODE, UC_HOOK_MEM_UNMAPPED
from unicorn.x86_const import (
    UC_X86_REG_RAX as RAX, UC_X86_REG_RBP as RBP, UC_X86_REG_RBX as RBX,
    UC_X86_REG_RCX as RCX, UC_X86_REG_RDI as RDI, UC_X86_REG_RDX as RDX,
    UC_X86_REG_R8 as R8, UC_X86_REG_R9 as R9, UC_X86_REG_R14 as R14,
    UC_X86_REG_RSP as RSP,
)
from dealer_catalogue_01410 import BASE, MAN_ID, OFFERS, ROW_COUNT, ROW_SIZE

image = pefile.PE(sys.argv[1], fast_load=True)
image_end = BASE + image.OPTIONAL_HEADER.SizeOfImage
scratch = 0x2000000000
returned = scratch + 0x1f000
stack = scratch + 0x800
frame = scratch + 0x1000
order = scratch + 0x6000
world = scratch + 0x8000
fleet = scratch + 0xc000
identifier = scratch + 0x14000
delivery_flag = BASE + next(s.VirtualAddress for s in image.sections
                           if s.Name.rstrip(b"\0") == b".gdstate")


def run(site, stops, registers, writes=(), calls=None, limit=1024):
    cpu = Uc(UC_ARCH_X86, UC_MODE_64)
    cpu.mem_map(scratch, 0x20000)
    cpu.mem_write(stack, pack("<Q", returned))
    cpu.reg_write(RSP, stack)
    calls = calls or {}
    for address in calls:
        cpu.mem_write(address, b"\xc3")
    for reg, val in registers.items():
        cpu.reg_write(reg, val)

    pages = set()
    def map_page(uc, access, address, size, value, ignored):
        page = address & ~0xfff
        if not BASE <= page < image_end or page in pages:
            return False
        uc.mem_map(page, 4096)
        uc.mem_write(page, image.get_data(page-BASE, 4096).ljust(4096, b"\0"))
        pages.add(page)
        return True

    reached = []
    def stop(uc, address, size, ignored):
        if address in stops:
            reached.append(address)
            uc.emu_stop()
        elif address in calls:
            calls[address](uc)

    cpu.hook_add(UC_HOOK_MEM_UNMAPPED, map_page)
    cpu.hook_add(UC_HOOK_CODE, stop)
    for address, value in writes:
        map_page(cpu, None, address, len(value), None, None)
        cpu.mem_write(address, bytes(value))

    cpu.emu_start(BASE+site, 0, count=limit)
    assert len(reached) == 1, (hex(site), reached)
    return cpu, reached[0]


def leaf_cstring(cpu, pointer, length):
    return image.get_data(cpu.reg_read(pointer)-BASE, cpu.reg_read(length))


def verify_catalogue(*, previews=False):
    site = 0x4C57880
    display = site + 7 + unpack("<i", image.get_data(site + 3, 4))[0]
    count = unpack("<i", image.get_data(0x4C579C4, 4))[0] // ROW_SIZE
    displayed = [image.get_data(display + i * ROW_SIZE + 52, 2) for i in range(count)]
    assert displayed[14:17] == [bytes((0, kind)) for kind in (16, 18, 24)]
    assert displayed.count(bytes((0, 24))) == 1 and displayed[35][0] == 17
    for index, offer in enumerate(OFFERS):
        cpu, following = run(0x4C80DF8, [returned], {RDX:offer.kind})
        record = image.get_data(cpu.reg_read(RAX)-BASE, ROW_SIZE)
        assert record[52:54] == bytes((0,offer.kind))
        for site, registers in [(0x78EE9A0,{RCX:offer.kind}),
                                (0x4C80890,{RCX:0,RDX:offer.kind}),
                                (0x4C809E0,{RCX:0,RDX:offer.kind})]:
            cpu, following = run(site, [returned], registers)
            assert leaf_cstring(cpu,RAX,RDX) == offer.title
        cpu, following = run(0x4C57A38, [BASE+0x4C57B1C], {RDI:0,RBX:offer.kind})
        assert cpu.reg_read(RAX) == (ROW_COUNT + index if previews else offer.row)

    for kind in (9,15,17,25,31):
        following = BASE+(0x4C80E0C if kind == 31 else 0x4C80DFD)
        run(0x4C80DF8,[following],{RDX:kind})
        for site, offset in [(0x78EE9A0,6),(0x4C80890,7),(0x4C809E0,7)]:
            reg = {RCX:kind} if site == 0x78EE9A0 else {RCX:0,RDX:kind}
            run(site,[BASE+site+offset],reg)

    for kind in (2,28):
        for site in (0x4C80890,0x4C809E0):
            run(site,[BASE+site+7],{RCX:2,RDX:kind})
    for category,kind in [(0,9),(0,15),(2,2),(2,28)]:
        run(0x4C57A38,[BASE+0x4C57A42],{RDI:category,RBX:kind})
    print("Separate machine lookups, titles and stock fallbacks pass")


def verify_deliveries():
    for kind,stock,tag in [(2,9,2),(28,15,28),(9,9,0),(15,15,0)]:
        cpu, following = run(0x757A4F8,[BASE+0x757A4FE],{RAX:order,RBP:frame},[
            (order+0x11c8,bytes((kind,))),(frame+0x3290,pack("<Q",world)),
            (world+0x2e50,pack("<QQ",fleet,1)),(fleet+0x616,b"\x09"),
            (fleet+8,pack("<QQ",identifier,18)),(identifier,b"runtime-spawn-k440"),
            (delivery_flag,b"\xff"),
        ])
        assert cpu.reg_read(RBX)&0xff == stock
        assert cpu.mem_read(delivery_flag,1) == bytes((tag,))
    cpu, following = run(0x757A4F8,[BASE+0x757B1BA],{RAX:order,RBP:frame},[
        (order+0x11c8,b"\x02"),(frame+0x3290,pack("<Q",world)),
        (world+0x2e50,pack("<QQ",fleet,2)),
        (fleet+0x620+0x616,b"\x09"),
        (fleet+0x620+8,pack("<QQ",identifier,len(MAN_ID))),(identifier,MAN_ID),
    ])
    assert cpu.mem_read(delivery_flag,1) == b"\xff"

    for kind,following in [(2,0x739DB3C),(28,0x739DAFE),(9,0x739DAFE)]:
        cpu, _ = run(0x739DAF0,[BASE+following],{RBP:frame,RCX:identifier,RAX:25},[
            (delivery_flag,bytes((kind,))),
        ])
        assert cpu.mem_read(delivery_flag,1) == b"\0"
        if kind==2:
            address = cpu.reg_read(RDX)-BASE
            assert image.get_data(address+1,image.get_data(address,1)[0]) == MAN_ID
            assert cpu.reg_read(RCX) == frame+0x6a0
        if kind==28:
            address, size = tuple(int.from_bytes(cpu.mem_read(frame+x,8),"little")
                                  for x in (0x808,0x810))
            assert image.get_data(address-BASE,size) == b"volvo-l120h"
        if kind==9:
            assert cpu.mem_read(frame+0x808,16) == pack("<QQ",identifier,25)

    for kind,following in [(2,0x4BC4C8D),(28,0x4BC4C55),(9,0x4BC4C55)]:
        cpu, _ = run(0x4BC4C4B,[BASE+following],{R9:kind,RAX:identifier,RDX:25})
        if kind==2:
            address = cpu.reg_read(RDX)-BASE
            assert image.get_data(address+1,image.get_data(address,1)[0]) == MAN_ID
        if kind==28:
            address, size = tuple(int.from_bytes(cpu.mem_read(stack+x,8),"little")
                                  for x in (0x28,0x30))
            assert image.get_data(address-BASE,size) == b"volvo-l120h"
        if kind==9:
            assert cpu.mem_read(stack+0x28,16) == pack("<QQ",identifier,25)
    print("MAN/Volvo purchase dispatch and constructor identity, stock preservation and duplicate MAN guard pass")


def verify_owned_counts():
    for native, id_text, view, counted in [
        (9,MAN_ID,2,True),(9,MAN_ID,9,False),
        (9,b"runtime-spawn-10-k440",9,True),(9,b"runtime-spawn-10-k440",2,False),
        (15,b"runtime-spawn-29-volvo-l120h",28,True),
        (15,b"runtime-spawn-29-volvo-l120h",15,False),
        (15,b"runtime-spawn-2-wl-19",15,True),(15,b"runtime-spawn-2-wl-19",28,False),
        (15,b"runtime-spawn-NaN-volvo-l120h",28,False),
        (9,b"runtime-spawn-29-volvo-l120h",28,False),
    ]:
        next_site = 0x4C8EF7A if counted else 0x4C8EF50
        cpu, following = run(0x4C8EF63,[BASE+next_site],
                            {R14:fleet,RBP:frame},[
                                (frame+0x798,bytes((view,))),
                                (fleet+0x616,bytes((native,))),
                                (fleet+8,pack("<QQ",identifier,len(id_text))),
                                (identifier,id_text),
                            ])
        assert cpu.reg_read(R14) == fleet+0x620
        assert cpu.reg_read(RAX) == view
    print("The owned counter distinguishes Volvo from WL-19 and MAN from K440")


if __name__ == '__main__':
    verify_catalogue(previews="--previews" in sys.argv[2:])
    verify_deliveries()
    verify_owned_counts()
