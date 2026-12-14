"""Exercise the Steam 0.1.4.10 dealer routes in Unicorn without opening a save."""
from struct import pack, unpack
import sys

import pefile
from unicorn import Uc, UC_ARCH_X86, UC_MODE_64, UC_HOOK_CODE, UC_HOOK_MEM_UNMAPPED
from unicorn.x86_const import (
    UC_X86_REG_RAX as RAX, UC_X86_REG_RBP as RBP, UC_X86_REG_RBX as RBX,
    UC_X86_REG_RCX as RCX, UC_X86_REG_RDI as RDI, UC_X86_REG_RDX as RDX,
    UC_X86_REG_R8 as R8, UC_X86_REG_R9 as R9, UC_X86_REG_R12 as R12, UC_X86_REG_R14 as R14,
    UC_X86_REG_RSP as RSP,
)
from dealer_catalogue_01410 import FW30_ID, FW46_ID, BASE, EWR_ID, JD50G_ID, CRANE_ID, EC530EL_ID, EC950EL_ID, MAN_ID, OFFERS, Q52_ID, ROW_COUNT, ROW_SIZE

EXCAVATORS = (EC530EL_ID, EC950EL_ID, FW30_ID, FW46_ID)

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

    for address in calls:
        if BASE <= address < image_end:
            map_page(cpu, None, address, 1, None, None)
        cpu.mem_write(address, b"\xc3")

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
    for offer in OFFERS:
        if offer.numbered_slug in EXCAVATORS or offer.numbered_slug in (JD50G_ID, EWR_ID, Q52_ID):
            continue
        cpu, following = run(0x4C80DF8, [returned], {RDX:offer.kind})
        record = image.get_data(cpu.reg_read(RAX)-BASE, ROW_SIZE)
        assert record[52:54] == bytes((0,offer.kind))
        for site, registers in [(0x78EE9A0,{RCX:offer.kind}),
                                (0x4C80890,{RCX:0,RDX:offer.kind}),
                                (0x4C809E0,{RCX:0,RDX:offer.kind})]:
            cpu, following = run(site, [returned], registers)
            assert leaf_cstring(cpu,RAX,RDX) == offer.title
        cpu, following = run(0x4C57A38, [BASE+0x4C57B1C], {RDI:0,RBX:offer.kind})
        assert cpu.reg_read(RAX) == (ROW_COUNT + OFFERS.index(offer) if previews else offer.row)

    for kind in (9,15,25,31):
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


def verify_excavator(mod_id, other_installed=False):
    offer, = [entry for entry in OFFERS if entry.numbered_slug == mod_id]
    other = next(entry for entry in OFFERS if entry.numbered_slug in EXCAVATORS and entry != offer)
    cpu, _ = run(0x4C80DF8, [returned], {RDX:offer.kind})
    assert image.get_data(cpu.reg_read(RAX)-BASE+52, 2) == bytes((0, offer.kind))
    cpu, _ = run(0x78EE9A0, [returned], {RCX:offer.kind})
    assert leaf_cstring(cpu, RAX, RDX) == offer.title
    cpu, _ = run(0x757A4F8, [BASE+0x757A4FE], {RAX:order,RBP:frame},
                 [(order+0x11c8,bytes((offer.kind,)))])
    assert cpu.reg_read(RBX) & 0xff == offer.stock_kind
    assert cpu.mem_read(delivery_flag, 1) == bytes((offer.kind,))
    cpu, _ = run(0x739DAF0, [BASE+0x739DAFE], {RBP:frame,RCX:identifier,RAX:25},
                 [(delivery_flag, bytes((offer.kind,)))])
    address, size = unpack("<QQ", cpu.mem_read(frame+0x808,16))
    assert image.get_data(address-BASE,size) == mod_id
    for slug, expected in [(b"runtime-spawn-7-"+mod_id, offer.kind),
                           (b"runtime-spawn-43-"+mod_id, offer.kind),
                           (b"runtime-spawn-7-"+other.numbered_slug,
                            other.kind if other_installed else offer.stock_kind),
                           (b"runtime-spawn-7-x75f", offer.stock_kind),
                           (b"runtime-spawn-NaN-"+mod_id, offer.stock_kind)]:
        cpu, _ = run(0x4C8EF63, [BASE+0x4C8EF7A], {R14:fleet,RBP:frame},[
            (frame+0x798,bytes((expected,))), (fleet+0x616,bytes((offer.stock_kind,))),
            (fleet+8,pack("<QQ", identifier, len(slug))), (identifier,slug),
        ])
        assert cpu.reg_read(R14) == fleet+0x620
    print(f"{mod_id.decode()} dealer delivery and separate numbered ownership pass")


def verify_fellward_billing(*, fw30=True, fw46=True):
    """Run native campaign writes and then present the stored rows to the UI."""
    from verify_interaction_names_01410 import read_slice
    from unicorn.x86_const import UC_X86_REG_RSI as RSI, UC_X86_REG_R15 as R15

    kinds = [3, 4, 25] + ([17] if fw30 else []) + ([32] if fw46 else [])
    for kind in kinds:
        stored = 17 if kind == 32 else kind
        # A purchase keeps its own slot and the original checkout ID.
        cpu, _ = run(0x4B55374, [BASE+0x4B5539B],
                     {RSI:world, R15:1, RDI:75000, R12:19, R14:0, RBX:kind},
                     [(world+0x18e8, pack("<Q",order))])
        assert unpack("<QQBB", cpu.mem_read(order+24,18)) == (75000,19,0,stored)
        assert cpu.reg_read(RBX) == kind
        # Materialise the whole 96-byte hire, not just the local stack byte.
        cpu, _ = run(0x4B538E7, [BASE+0x4B53998], {RBP:frame, RSI:world},
                     [(frame+0x30,bytes([kind])), (world+0x1910,pack("<QQQ",2,order,1))])
        assert cpu.mem_read(order+96+0x5c,2) == bytes([0,stored])
        assert cpu.reg_read(R15) == kind
        assert cpu.mem_read(order+96+0x30,8) == pack("<Q",1<<63)
        # The hire offer ID formatter must not index past the native table.
        cpu, _ = run(0x59393EB, [BASE+0x5939412], {R8:kind})
        slug = read_slice(cpu,stack+0x28)
        if kind in (17,25,32):
            assert slug == {17:b"bkm317",25:b"x75f",32:FW46_ID}[kind]
    cpu, _ = run(0x4B55388, [BASE+0x4B55391], {RAX:order, RCX:0, R14:2, RBX:32})
    assert cpu.mem_read(order+16,2) == bytes([2,32])

    # Old FW46X-only saves and both new contracts use 17. The untagged
    # legacy ID is ambiguous. Only a valid spawn or a new offer identifies 46.
    large = 32 if fw46 else 25
    for raw, key, offer_id, expected in (
        (17,b"runtime-spawn-188-fellward-f46x", b"dealer-hire-bkm317-1",large),
        (17,b"runtime-spawn-5-fellward-f30x", b"dealer-hire-bkm317-1",17),
        (17,b"runtime-spawn-8-fellward-f46x",b"dealer-hire-fellward-f46x-3",large),
        (17,b"runtime-spawn-x-fellward-f46x", b"dealer-hire-bkm317-3",17),
        (17,None,b"dealer-hire-fellward-f46x-23",large),
        (17,None,b"dealer-hire-bkm317-2",17),
        (25,b"runtime-spawn-6-x75f",b"dealer-hire-x75f-4",25),
        (4,b"runtime-spawn-22-volvo-ec950el",b"dealer-hire-zx17-4",4),
    ):
        row = [(order+0x5d,bytes([raw])), (order+8,pack("<QQ",identifier,len(offer_id))),
               (identifier,offer_id)]
        if key:
            row += [(order+0x30,pack("<QQQ",len(key),identifier+128,len(key))),
                    (identifier+128,key)]
        else:
            row += [(order+0x30,pack("<QQQ",1<<63,1,32))]
        cpu, _ = run(0x31274EE,[BASE+0x312753E],{R15:order+96,RBP:frame},row)
        title = read_slice(cpu,frame+0xb8)
        assert title == {17:b"Fellward FW30X" if fw30 else b"Removed vehicle",
                         32:b"Fellward FW46X",25:b"EX-76"}.get(expected,title)
        for view in (17,32,25,4):
            match = view == expected
            for site, hit, miss, regs in (
                (0x4C8EE0D,0x4C8EE12,0x4C8EDF0,{RBX:order+96,RAX:view}),
                (0x4C92B79,0x4C92B80,0x4C92B70,{RAX:order,RDX:0,RSI:view}),
                (0x4C6FD87,0x4C6FD8E,0x4C6FD72,{RAX:order,R8:0,RBX:view}),
            ):
                cpu, _ = run(site,[BASE+(hit if match else miss)],regs,row)
                assert cpu.reg_read(RSP) == stack
                assert all(cpu.reg_read(reg) == value for reg,value in regs.items())
    for raw,physical in ((17,25),(25,25),(4,4)):
        for actual in (physical,6):
            end = 0x4BC4EA7 if actual == physical else 0x4BC4DE0
            run(0x4BC4E96,[BASE+end],{RDI:fleet},
                [(stack+0x2f,bytes([raw])),(fleet+0x616,bytes([actual]))])
    print("Campaign billing, legacy hires, awaiting delivery, rental ownership and return checks pass.")


def verify_fellwards():
    verify_fellward_billing()
    from verify_interaction_names_01410 import check_register, pending, prompts, transport

    excavators = [entry for entry in OFFERS if entry.stock_kind == 25]
    assert {o.kind for o in excavators} == {3, 4, 17, 32}
    views = {o.kind for o in excavators} | {25}
    display = 0x4C57887 + unpack("<i", image.get_data(0x4C57883, 4))[0]
    count = unpack("<i", image.get_data(0x4C579C4, 4))[0] // ROW_SIZE
    rows = [image.get_data(display + i * ROW_SIZE + 52, 2) for i in range(count)]
    assert rows.count(bytes((0, 25))) == 1
    for offer in excavators:
        assert rows.count(bytes((0, offer.kind))) == 1
        verify_excavator(offer.numbered_slug, True)
        check_register(offer, False)
        for site, number in ((0x4C7901E, 7), (0x4BC1BD8, 42)):
            key = pending(offer, site, number)
            transport(25, key, offer.title)
            prompts(25, key, offer.title)
            for view in views:
                target = 0x4C8EF7A if view == offer.kind else 0x4C8EF50
                run(0x4C8EF63, [BASE+target], {R14:fleet,RBP:frame}, [
                    (frame+0x798,bytes((view,))), (fleet+0x616,bytes((25,))),
                    (fleet+8,pack("<QQ", identifier, len(key))), (identifier,key)])
        if offer.numbered_slug not in (FW30_ID, FW46_ID):
            continue
        cpu, _ = run(0x4C82115, [returned], {R9:offer.kind, RCX:order, RDX:world})
        ptr, size = unpack("<QQ", cpu.mem_read(order+16, 16))
        assert image.get_data(ptr-BASE,size) == offer.title
        assert cpu.mem_read(order+8,1) == bytes(1)
        for site,end,reg,result in ((0x4C80EB0,returned,RCX,RDX),
                                     (0x4C6C1F9,BASE+0x4C6C2C0,RCX,RAX),
                                     (0x4C95211,BASE+0x4C95844,R12,RDX),
                                     (0x4C958CA,BASE+0x4C9594C,R12,RAX)):
            stock, _ = run(site, [end], {reg:25, RBP:frame})
            cpu, _ = run(site, [end], {reg:offer.kind, RBP:frame})
            assert cpu.reg_read(result) == stock.reg_read(result) != 0
        cpu, _ = run(0x4C80B40, [returned], {RCX:0, RDX:offer.kind})
        assert leaf_cstring(cpu,RAX,RDX)==offer.preview
        cpu, _ = run(0x4C57A38, [BASE + 0x4C57B1C], {RDI:0, RBX:offer.kind})
        assert cpu.reg_read(RAX)==rows.index(bytes((0,offer.kind)))
    # A missing hire is a separate native sentinel, never a vehicle.
    cpu, _ = run(0x4C80EB0,[returned],{RCX:31})
    assert cpu.reg_read(RAX) == 0
    print("Four concurrent EX-76 machines have distinct previews, names, purchases, rentals, deliveries and ownership.")


def verify_q52():
    """Exercise the same routes in a single-loader runtime and a combined fleet."""
    offer, = [entry for entry in OFFERS if entry.numbered_slug == Q52_ID]
    assert (offer.kind, offer.stock_kind, offer.row, offer.preview) == (12, 29, 8, b"gwm18")
    assert offer.title == b"Dunfell Q52" and Q52_ID == b"dunfell-q52"
    display = 0x4C57887 + unpack("<i", image.get_data(0x4C57883, 4))[0]
    count = unpack("<i", image.get_data(0x4C579C4, 4))[0] // ROW_SIZE
    rows = [image.get_data(display + i*ROW_SIZE + 52, 2) for i in range(count)]
    key = bytes((0, offer.kind))
    stock = bytes((0, offer.stock_kind))
    assert rows[offer.row] == stock and rows.count(stock) == rows.count(key) == 1
    assert rows.index(key) >= ROW_COUNT
    cpu, _ = run(0x4C80DF8, [returned], {RDX: offer.kind})
    assert image.get_data(cpu.reg_read(RAX) - BASE + 52, 2) == key
    run(0x4C80DF8, [BASE + 0x4C80DFD], {RDX: offer.stock_kind})
    for site in (0x4C80890, 0x4C809E0, 0x4C80B40):
        cpu, _ = run(site, [returned], {RCX: 0, RDX: offer.kind})
        assert leaf_cstring(cpu, RAX, RDX) == (offer.preview if site == 0x4C80B40 else offer.title)
        run(site, [BASE + site + 7], {RCX: 0, RDX: offer.stock_kind})
    cpu, _ = run(0x4C57A38, [BASE + 0x4C57B1C], {RDI: 0, RBX: offer.kind})
    assert cpu.reg_read(RAX) == rows.index(key)
    cpu, _ = run(0x78EE9A0, [returned], {RCX: offer.kind})
    assert leaf_cstring(cpu, RAX, RDX) == offer.title
    for site, following in ((0x4C8FE00, 0x4C90080), (0x4C90CDE, 0x4C90F20)):
        cpu, _ = run(site, [BASE + following], {RAX: offer.kind, RBP: frame})
        assert leaf_cstring(cpu, R8, R9) == offer.title
    for kind, expected in ((offer.kind, offer.kind), (offer.stock_kind, 0)):
        cpu, _ = run(0x757A4F8, [BASE + 0x757A4FE], {RAX: order, RBP: frame},
                     [(order + 0x11C8, bytes((kind,))), (delivery_flag, b"\xff")])
        assert cpu.reg_read(RBX) & 255 == offer.stock_kind
        assert cpu.mem_read(delivery_flag, 1) == bytes((expected,))
        cpu, _ = run(0x739DAF0, [BASE + 0x739DAFE], {RBP: frame, RCX: identifier, RAX: 6},
                     [(delivery_flag, bytes((expected,)))])
        assert cpu.mem_read(delivery_flag, 1) == b"\0"
        delivered = unpack("<QQ", cpu.mem_read(frame + 0x808, 16))
        cpu, _ = run(0x4BC4C4B, [BASE + 0x4BC4C55], {R9: kind, RAX: identifier, RDX: 6})
        pending = unpack("<QQ", cpu.mem_read(stack + 0x28, 16))
        for address, size in (delivered, pending):
            if expected:
                assert image.get_data(address - BASE, size) == Q52_ID
            else:
                assert (address, size) == (identifier, 6)
    for kind, slug, expected in (
        (29, b"runtime-spawn-1-dunfell-q52", 12),
        (29, b"runtime-spawn-150-dunfell-q52", 12),
        (29, b"runtime-spawn-15-wl-98c", 29),
        (29, b"runtime-spawn-x-dunfell-q52", 29),
        (29, b"runtime-spawn-1-dunfell-q52x", 29),
        (29, b"runtime-spawn-1-volvo-l120h", 29),
        (15, b"runtime-spawn-1-dunfell-q52", 15),
    ):
        for view in (12, 29, 28, 15):
            end = 0x4C8EF7A if expected == view else 0x4C8EF50
            cpu, _ = run(0x4C8EF63, [BASE + end], {R14: fleet, RBP: frame}, [
                (frame + 0x798, bytes((view,))), (fleet + 0x616, bytes((kind,))),
                (fleet + 8, pack("<QQ", identifier, len(slug))), (identifier, slug)])
            assert cpu.reg_read(R14) == fleet + 0x620
    print("Dunfell Q52 dealer card, purchase, delivery and separate ownership pass")


def verify_trailers():
    from uk_tipper_dealer_01410 import DADA, CARGO_BODIES, MAN_DRAWBAR, MAN_FLATBED, MAN_TIPPER, UK

    trailers = (UK, MAN_TIPPER, MAN_FLATBED, MAN_DRAWBAR, *CARGO_BODIES, *((DADA,) if "--dada" in sys.argv else ()))
    display_ref = 0x4C57880
    display = display_ref + 7 + unpack("<i", image.get_data(display_ref+3,4))[0]
    count = unpack("<i", image.get_data(0x4C579C4,4))[0] // ROW_SIZE
    displayed = [image.get_data(display + i*ROW_SIZE + 52,2) for i in range(count)]

    for offer in trailers:
        descriptor = bytes((2, offer.kind))
        assert displayed.count(descriptor) == 1
        row = displayed.index(descriptor)
        cpu, _ = run(0x4C80DE0, [returned], {RCX:2,RDX:offer.kind})
        assert image.get_data(cpu.reg_read(RAX)-BASE+52,2) == descriptor
        for site in (0x4C80890,0x4C809E0,0x4C80B40):
            cpu, _ = run(site,[returned],{RCX:2,RDX:offer.kind})
            assert leaf_cstring(cpu,RAX,RDX) == (offer.preview if site == 0x4C80B40 else offer.title)
        cpu, _ = run(0x4C57A38,[BASE+0x4C57B1C],{RDI:2,RBX:offer.kind})
        assert cpu.reg_read(RAX) == row

        for site, registers in (
            (0x4C7941F,{RBP:frame,RDI:order}),
            (0x4C79EB0,{R12:2,RBX:offer.kind,RCX:order}),
        ):
            cpu, _ = run(site,[BASE+site+6],registers,
                         [(frame+0x19d6,descriptor)])
            assert cpu.mem_read(order+0x11f0,1) == bytes((offer.token,))
        cpu, _ = run(0x4BC4C00,[BASE+0x7913C10],{R8:2,R9:offer.kind,RDX:world})
        assert cpu.reg_read(R8) == offer.token
        assert cpu.reg_read(RDX) == world+0x29f0
        cpu, _ = run(0x75767F8,[BASE+0x75767FF],{RBX:offer.token})
        assert cpu.reg_read(RBX) == offer.stock_kind

        for name, expected in [(offer.prefix+b"42",offer.kind),
                               (offer.prefix+b"invalid",0),
                               *((alias,offer.kind) for alias in offer.legacy)]:
            writes = [(fleet+0x48,pack("<QQ",identifier,len(name))),(identifier,name),
                      (fleet+0x230,bytes((offer.stock_kind,)))]
            cpu, _ = run(0x4CDB2DD,[returned],{RAX:fleet,RCX:0},writes)
            assert cpu.reg_read(RDX) == expected
            assert cpu.reg_read(RAX) == (2 if expected else offer.stock_kind+1)
            cpu, _ = run(0x4BC2210,[returned],{RCX:world,RDX:2,R8:offer.kind},
                         [(world+0x29f8,pack("<QQ",fleet,1)),*writes])
            assert cpu.reg_read(RAX) == int(expected != 0)

    for offer in (MAN_TIPPER,MAN_DRAWBAR):
        for site, registers, native, extra in (
            (0x4C792DE,{RDX:2,R8:offer.kind},0x4B551A0,[]),
            (0x4C78F8B,{R9:2},0x4B4FA20,[(stack+0x20,bytes((offer.kind,)))]),
        ):
            common = [(frame+0x19d8,pack("<Q",order)),(order,pack("<Q",world)),
                      (world+0x29f8,pack("<QQ",fleet,0)),*extra]
            for ordinal in (0,1):
                candidate = offer.prefix + str(ordinal).encode("ascii")

                def allocate(cpu):
                    assert cpu.reg_read(R8) == offer.token
                    cpu.mem_write(cpu.reg_read(RCX),pack("<QQQ",0,identifier,len(candidate)))

                cpu, reached = run(site,[BASE+native,BASE+site+5],{RBP:frame,**registers},
                                    [*common,(identifier,candidate)],
                                    calls={BASE+0x7913C10:allocate})
                assert reached == BASE+(native if ordinal==0 else site+5)
                if ordinal:
                    assert cpu.reg_read(RAX) == 0
            legacy = offer.legacy[0]
            cpu, reached = run(site,[BASE+site+5],{RBP:frame,**registers},[
                *common,(world+0x29f8,pack("<QQ",fleet,1)),
                (fleet+0x48,pack("<QQ",identifier,len(legacy))),
                (fleet+0x230,bytes((offer.stock_kind,))),(identifier,legacy),
            ])
            assert cpu.reg_read(RAX) == 0
    print("All four trailer offers, ordering, delivery, owned stock and singleton checkout pass")


def verify_owned_fleet_labels(stock):
    from uk_tipper_dealer_01410 import DADA, CARGO_BODIES, MAN_DRAWBAR, MAN_FLATBED, MAN_TIPPER, UK

    for site, following in ((0x4C8FE00, 0x4C90080), (0x4C90CDE, 0x4C90F20)):
        tables = [at + 7 + unpack("<i", stock.get_data(at + 3, 4))[0]
                  for at in (site, site + 11)]
        for kind in (offer.kind for offer in OFFERS if offer.numbered_slug not in (JD50G_ID, EWR_ID, Q52_ID)):
            offer = next(item for item in OFFERS if item.kind == kind)
            cpu, _ = run(site, [BASE + following], {RAX: kind, RBP: frame})
            assert leaf_cstring(cpu, R8, R9) == offer.title, (hex(site), kind)
        for kind in (9, 15, 25):
            name, length = [unpack("<Q", stock.get_data(table + kind * 8, 8))[0]
                            for table in tables]
            expected = stock.get_data(name - BASE, length)
            cpu, _ = run(site, [BASE + following], {RAX: kind, RBP: frame})
            assert leaf_cstring(cpu, R8, R9) == expected, (hex(site), kind)
    for site, following in ((0x4C8FF00, 0x4C90080), (0x4C90D96, 0x4C90F20)):
        for offer in (UK, MAN_TIPPER, MAN_FLATBED, MAN_DRAWBAR, *CARGO_BODIES, *((DADA,) if "--dada" in sys.argv else ())):
            cpu, _ = run(site, [BASE + following], {RAX: offer.kind, RBP: frame})
            assert leaf_cstring(cpu, R8, R9) == offer.title, (hex(site), offer.kind)
        cpu, _ = run(site, [BASE + following], {RAX: 0, RBP: frame})
        assert leaf_cstring(cpu, R8, R9) == b"PLATFORM"
    print("Both Owned Fleet lookups name the enabled machines and seven trailers; stock fallbacks pass")


def verify_crane_labels(stock):
    offer = next(item for item in OFFERS if item.numbered_slug == CRANE_ID)
    cpu, _ = run(0x4C80DF8, [returned], {RDX: offer.kind})
    category, length = unpack("<QQ", image.get_data(cpu.reg_read(RAX) - BASE, 16))
    assert image.get_data(category - BASE, length) == b"Mobile Crane"
    for site, following in ((0x4C8FE00, 0x4C90080), (0x4C90CDE, 0x4C90F20)):
        cpu, _ = run(site, [BASE + following], {RAX: offer.kind, RBP: frame})
        assert leaf_cstring(cpu, R8, R9) == offer.title
    print("Crane category and both Owned Fleet names pass")


if __name__ == '__main__' and sys.argv[2:3] == ['--crane-labels']:
    with pefile.PE(sys.argv[3], fast_load=True) as stock:
        verify_crane_labels(stock)
elif __name__ == '__main__' and sys.argv[2:3] == ['--owned-fleet']:
    with pefile.PE(sys.argv[3], fast_load=True) as stock:
        verify_owned_fleet_labels(stock)
elif __name__ == '__main__' and '--q52' in sys.argv[2:]:
    verify_q52()
elif __name__ == '__main__' and '--ec530el-only' in sys.argv[2:]:
    verify_excavator(EC530EL_ID)
elif __name__ == '__main__' and '--fw30x-only' in sys.argv[2:]:
    verify_excavator(FW30_ID)
    verify_fellward_billing(fw46=False)
elif __name__ == '__main__' and '--fw46x-only' in sys.argv[2:]:
    verify_excavator(FW46_ID)
    verify_fellward_billing(fw30=False)
elif __name__ == '__main__' and '--fellward-fleet' in sys.argv[2:]:
    verify_fellwards()
elif __name__ == '__main__' and '--ec950el-only' in sys.argv[2:]:
    verify_excavator(EC950EL_ID)
elif __name__ == '__main__' and '--both-excavators' in sys.argv[2:]:
    for mod_id in (EC530EL_ID, EC950EL_ID):
        verify_excavator(mod_id, other_installed=True)
elif __name__ == '__main__' and '--trailers-only' in sys.argv[2:]:
    verify_trailers()
elif __name__ == '__main__':
    verify_catalogue(previews="--previews" in sys.argv[2:])
    verify_deliveries()
    verify_owned_counts()
