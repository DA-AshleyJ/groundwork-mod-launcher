"""Checked modded machine dealer overlay for Steam 0.1.4.10.

This module installs machine catalogue and delivery routes. Model rendering,
trailer commerce and Equipment publication have separate native adapters.
"""
from bisect import bisect_right
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from struct import iter_unpack, pack, pack_into, unpack_from
import sys

import pefile
from keystone import Ks, KS_ARCH_X86, KS_MODE_64
from runtime.vehicle_dealer_ids import MAN_DEALER_ID, STEAM_01410_LOADER_IDS

STEAM_01410 = "42902de1416fbb225e088c0eee89552fab25c6661b263afd94cbc5ceaf68ed7f"
BASE = 0x140000000
CATALOGUE = 0xA156E58
OWNED_FLEET_NAMES = 0xA23D078
OWNED_FLEET_NAME_LENGTHS = 0xA23CF80
REMOVED_VEHICLE_NAME = 0xB3BCB05
ROW_SIZE = 56
ROW_COUNT = 40
OWNED_FLEET_NAMES = 0xA23D078
OWNED_FLEET_NAME_LENGTHS = 0xA23CF80
REMOVED_VEHICLE_NAME = 0xB3BCB05
MAN_ID = b"runtime-spawn-0-man8"
VOLVO_ID = b"volvo-l120h"
SCANIA_ID = b"scania-xt-6x4"
EC530EL_ID = b"volvo-ec530el"
EC950EL_ID = b"volvo-ec950el"
JD50G_ID = b"johndeere50g"
EWR_ID = b"volvo-ewr130e"
Q52_ID = b"dunfell-q52"
FW30_ID = b"fellward-f30x"
FW46_ID = b"fellward-f46x"
CRANE_ID = b"liebherr-ltm1050"
VOLVO_PREFIX = b"runtime-spawn-"

@dataclass(frozen=True)
class Offer:
    kind: int
    stock_kind: int
    row: int
    title: bytes
    description: bytes
    preview: bytes
    numbered_slug: bytes | None = None
    category: bytes | None = None

OFFERS = (
    Offer(MAN_DEALER_ID, 9, 18, b"Tarwick Hooklift", b"Swaps five bodies with a hydraulic hook", b"gwm00",
          category=b"Hooklift Truck"),
    Offer(STEAM_01410_LOADER_IDS["volvo-l120h"], 15, 9, b"Dunfell Q19",
          b"Articulated loader with a front bucket", b"gwm01", VOLVO_ID),
    Offer(STEAM_01410_LOADER_IDS["scania-xt-6x4"], 18, 16, b"Rookden R48 6x4",
          b"6x4 tractor with fifth wheel, up to 45 mph", b"gwm03", SCANIA_ID),
    Offer(STEAM_01410_LOADER_IDS["volvo-ec530el"], 25, 6, b"Dunfell X54",
          b"Tracked excavator with Grade control", b"gwm04", EC530EL_ID),
    Offer(STEAM_01410_LOADER_IDS["volvo-ec950el"], 25, 6, b"Dunfell X96",
          b"Bulk digging with Grade control and bucket monitor", b"gwm08", EC950EL_ID),
    Offer(STEAM_01410_LOADER_IDS["liebherr-ltm1050"], 20, 39, b"Cragmere C54",
          b"Telescopic mobile crane with a lifting hook", b"gwm09", CRANE_ID,
          category=b"Mobile Crane"),
    Offer(STEAM_01410_LOADER_IDS["johndeere50g"], 13, 1, b"Fellward F06",
          b"Compact tracked excavator with a front blade", b"gwm11", JD50G_ID,
          category=b"Tracked Excavator"),
    Offer(STEAM_01410_LOADER_IDS["volvo-ewr130e"], 0, 2, b"Dunfell W14",
          b"Wheeled excavator with front axle steering", b"gwm17", EWR_ID,
          category=b"Wheeled Excavator"),
    Offer(STEAM_01410_LOADER_IDS["dunfell-q52"], 29, 8, b"Dunfell Q52",
          "Four-wheel drive quarry loader with a 6.2 mÃ‚Â³ bucket".encode(), b"gwm18", Q52_ID),
    Offer(STEAM_01410_LOADER_IDS["fellward-f30x"], 25, 6, b"Fellward FW30X",
          b"Crawler with 6.15 m boom and 3.2 m arm", b"gwm19", FW30_ID),
    Offer(STEAM_01410_LOADER_IDS["fellward-f46x"], 25, 6, b"Fellward FW46X",
          b"Crawler with 7 m boom and 3.35 m arm", b"gwm20", FW46_ID),
)

def aligned(value, alignment):
    return (value + alignment - 1) & -alignment

def literal(label, value):
    return f"{label}: .byte {','.join(map(str, value))}"

def compare(register, value, miss):
    code = []
    for offset in range(0, len(value), 4):
        part = value[offset:offset + 4]
        if len(part) == 4:
            code.append(f"cmp dword ptr [{register}+{offset}],{int.from_bytes(part, 'little')}; jne {miss}")
        else:
            for i, byte in enumerate(part):
                code.append(f"cmp byte ptr [{register}+{offset+i}],{byte}; jne {miss}")
    return "\n".join(code)

def machine_identity(pointer, miss, done, *, man=True, volvo=True, scania=False, ec530el=False, ec950el=False, crane=False, jd50g=False, ewr=False, q52=False, fw30=False, fw46=False):
    """EAX receives the catalogue kind for one checked native machine record."""
    man_case = f"""
        cmp eax,9
        jne identity_volvo
        cmp qword ptr [{pointer}+0x10],{len(MAN_ID)}
        jne {miss}
        mov r11,qword ptr [{pointer}+8]
        test r11,r11
        jz {miss}
        {compare('r11', MAN_ID, miss)}
        mov eax,2
        jmp {done}
    identity_volvo:
    """ if man else ""
    numbered = []
    for offer, enabled in zip(OFFERS[1:], (volvo, scania, ec530el, ec950el, crane, jd50g, ewr, q52, fw30, fw46), strict=True):
        if not enabled:
            continue
        slug = offer.numbered_slug
        next_offer = f"next_identity_{offer.kind}"
        numbered.append(f"""
        cmp eax,{offer.stock_kind}
        jne {next_offer}
        mov r10,qword ptr [{pointer}+0x10]
        cmp r10,{len(VOLVO_PREFIX)+1+len(slug)+1}
        jb {next_offer}
        cmp r10,{len(VOLVO_PREFIX)+20+len(slug)+1}
        ja {next_offer}
        mov r11,qword ptr [{pointer}+8]
        test r11,r11
        jz {miss}
        {compare('r11', VOLVO_PREFIX, miss)}
        lea r10,[r11+r10-{len(slug)+1}]
        {compare('r10', b'-'+slug, next_offer)}
        add r11,{len(VOLVO_PREFIX)}
    identity_number_{offer.kind}:
        cmp byte ptr [r11],48
        jb {miss}
        cmp byte ptr [r11],57
        ja {miss}
        inc r11
        cmp r11,r10
        jb identity_number_{offer.kind}
        mov eax,{offer.kind}
        jmp {done}
    {next_offer}:
        """)
    return "\n".join((f"movzx eax, byte ptr [{pointer}+0x616]", man_case, *numbered, f"jmp {miss}"))

def install_ewr_attachments(write, machine, jump):
    """Use the EX-25 coupler on the W14 while retaining the numbered dealer ID."""
    kind = STEAM_01410_LOADER_IDS["volvo-ewr130e"]
    # Each bucket switch has its own table-relative branch targets.
    for table_base, unavailable, ex25 in (
        (0xA261FE4, 0x4C8DE2A, 0x4C8DC28),  # row visibility
        (0xA26215C, 0x4C93C9F, 0x4C93C46),  # labels and prices
        (0xA261784, 0x4C7DDB8, 0x4C7DD94),  # buy and sell selection
    ):
        write(table_base + kind * 4, pack("<i", unavailable - table_base),
              pack("<i", ex25 - table_base))

    # Stock offers 0 and 1 accept a tiltrotator. Extend only that predicate,
    # preserving category checks, selection resets and the separate thumb rules.
    for site, expected, reg, result, inverted in (
        (0x4C8D974, "4080ff020f93c1", "dil", "cl", True),   # hidden
        (0x4C92786, "80f9020f92c0", "cl", "al", False),     # detail
        (0x4C744FE, "80f902410f92c0", "cl", "r8b", False),  # hire
        (0x4C781F8, "3c02410f92c0", "al", "r8b", False),    # checkout
        (0x4C7A76F, "80fa02410f92c2", "dl", "r10b", False),  # delivery
    ):
        resume = BASE + site + len(bytes.fromhex(expected))
        code = machine(f"""
            cmp {reg},{kind}
            je w14
            cmp {reg},2
            {"setae" if inverted else "setb"} {result}
            jmp {resume}
        w14:
            mov {result},{int(not inverted)}
            jmp {resume}
        """, {}, site)
        jump(site, expected, code)

    toggle = machine(f"""
        cmp byte ptr [rcx+0x227],{kind}
        je {BASE+0x4B4C9A8}
        cmp byte ptr [rcx+0x227],1
        jmp {BASE+0x4B4C9A6}
    """, {}, 0x4B4C99F)
    jump(0x4B4C99F, "80b92702000001", toggle)

    # Reuse EX-25 pricing, including the native discount and hire calculation.
    # The hire quote is a leaf function without an unwind record.
    for site, expected, reg, ex25 in (
        (0x4C9523E, "85c00f8410020000", "eax", 0x4C95456),  # option line
        (0x4C927DD, "85c90f84a0000000", "ecx", 0x4C92885),  # displayed total
        (0x4C93C52, "4585c0741d", "r8d", 0x4C93C74),       # hire display
        (0x4B4C8E6, "4585db7413", "r11d", 0x4B4C8FE),     # hire quote
        (0x4C7823D, "85c00f84bf000000", "eax", 0x4C78304),  # purchase
    ):
        resume = BASE + site + len(bytes.fromhex(expected))
        code = machine(f"""
            cmp {reg},{kind}
            je {BASE+ex25}
            test {reg},{reg}
            je {BASE+ex25}
            jmp {resume}
        """, {}, None if site == 0x4B4C8E6 else site)
        jump(site, expected, code)


def install(read, write, append, machine, jump, flag, *, uk_tipper=False, dada=False, previews=False,
            man=True, volvo=True, scania=False, ec530el=False, ec950el=False, crane=False, jd50g=False, ewr=False, q52=False, fw30=False, fw46=False, man_drawbar=False, listings=None):
    """Helpers use RVAs. Machine accepts data references and a native frame site."""
    records = read(CATALOGUE, ROW_COUNT * ROW_SIZE)
    stock_ids = {row[53] for row in (records[i:i + ROW_SIZE]
                 for i in range(0, len(records), ROW_SIZE)) if row[52] == 0}
    offers = tuple(offer for offer, enabled in zip(OFFERS, (man, volvo, scania, ec530el, ec950el, crane, jd50g, ewr, q52, fw30, fw46), strict=True) if enabled)
    if listings:
        from dataclasses import replace
        def customised(offer):
            entry = listings.get(offer.numbered_slug)
            if not entry:
                return offer
            return replace(offer, title=entry["title"].encode(), description=entry["description"].encode())
        offers = tuple(map(customised, offers))
    from uk_tipper_dealer_01410 import CARGO_BODIES, MAN_DRAWBAR, MAN_FLATBED, MAN_TIPPER, STOCK_ROW, UK

    trailers = ((UK,) if uk_tipper else ()) + ((MAN_TIPPER, MAN_FLATBED) if man else ())
    if man and man_drawbar:
        trailers += (MAN_DRAWBAR,)
    if man:
        trailers += CARGO_BODIES
    if dada:
        from uk_tipper_dealer_01410 import DADA
        if any(records[i+52:i+54] == bytes((2,DADA.kind)) for i in range(0,len(records),ROW_SIZE)):
            raise ValueError("Redmere ID already assigned")
        trailers += (DADA,)
    if not offers and not trailers:
        return ()
    for offer in offers:
        row = records[offer.row * ROW_SIZE:(offer.row + 1) * ROW_SIZE]
        if row[52:54] != bytes((0, offer.stock_kind)) or offer.kind in stock_ids:
            raise ValueError(f"Changed stock table for {offer.title!r}.")
    if len(records) != ROW_COUNT * ROW_SIZE:
        raise ValueError("Incomplete native catalogue.")

    new_rows = bytearray()
    for offer in offers:
        row = bytearray(records[offer.row * ROW_SIZE:(offer.row + 1) * ROW_SIZE])
        if offer.category is not None:
            pack_into("<QQ", row, 0, BASE + append(offer.category, 1), len(offer.category))
        pack_into("<QQ", row, 16, BASE + append(offer.description, 1), len(offer.description))
        row[53] = offer.kind
        new_rows.extend(row)
    trailer_indices = {}
    for index, offer in enumerate(trailers, ROW_COUNT + len(offers)):
        row = bytearray(records[STOCK_ROW*ROW_SIZE:(STOCK_ROW+1)*ROW_SIZE])
        if row[52:54] != b"\x02\0":
            raise ValueError("Unexpected stock trailer catalogue template")
        pack_into("<QQ", row, 0, BASE + append(offer.category, 1), len(offer.category))
        pack_into("<QQ", row, 16, BASE+append(offer.description,1), len(offer.description))
        row[53] = offer.kind
        new_rows.extend(row)
        trailer_indices[offer] = index
    count = ROW_COUNT + len(offers) + len(trailers)
    padding = bytes(52) + b"\xff\xff" + bytes(2) if count%2 else b""
    catalogue = records + new_rows + padding
    table = append(catalogue,8)
    display_table = table
    if scania:
        # The road-tractor group precedes the factory/supplies page boundary.
        # Keep purchase/card lookup indices stable and arrange only the UI copy.
        display = [catalogue[i:i+ROW_SIZE] for i in range(0,len(catalogue),ROW_SIZE)]
        if [row[52:54] for row in display[14:17]] != [bytes((0,k)) for k in (23,16,18)]:
            raise ValueError("Unexpected road tractor catalogue group.")
        scania_row = ROW_COUNT + next(i for i, offer in enumerate(offers) if offer.numbered_slug == SCANIA_ID)
        display[14], display[15], display[16], display[scania_row] = (
            display[15], display[16], display[scania_row], display[14])
        display_table = append(b"".join(display),8)
    references = [(0x4C57880,0),(0x4C578A1,35),(0x4C578DB,0)]
    for site,index in references:
        offset = index * ROW_SIZE
        old = b"\x48\x8d\x15" + pack("<i", CATALOGUE + offset - site - 7)
        write(site, old, b"\x48\x8d\x15" + pack("<i", display_table + offset - site - 7))
    for site,old,new in (
        (0x4C5790B,-(ROW_COUNT+1)*ROW_SIZE,-(count+1)*ROW_SIZE),
        (0x4C5795B,-(ROW_COUNT+1)*ROW_SIZE,-(count+1)*ROW_SIZE),
        (0x4C579C4,ROW_COUNT*ROW_SIZE,count*ROW_SIZE),
    ):
        write(site,pack("<i",old),pack("<i",new))
    mask = sum(1 << offer.kind for offer in offers)
    for site in (0x4C5793A,0x4C7455A):
        write(site,pack("<I",0x108211B0),pack("<I",0x108211B0 & ~mask))

    if ewr:
        install_ewr_attachments(write, machine, jump)

    rows = {f"row_{o.kind}": table + (ROW_COUNT+i)*ROW_SIZE for i,o in enumerate(offers)}
    choices = "\n".join(f"""
        cmp dl,{o.kind}
        jne lookup_next_{o.kind}
        lea rax,[rip+row_{o.kind}]
        ret
    lookup_next_{o.kind}:
    """ for o in offers)
    if offers:
        lookup = machine(choices + f"""
            cmp dl,0x1f
            jae {BASE+0x4C80E0C}
            jmp {BASE+0x4C80DFD}
        """, rows)
        jump(0x4C80DF8,"80fa1f730f",lookup)

    names = {f"name_{o.kind}": append(o.title, 1) for o in offers}

    # Owned Fleet reads these tables directly, bypassing the dealer title hooks.
    # Reserved IDs have relocation entries in the stock image, so their pointers
    # remain valid when the executable is rebased.
    for offer in offers:
        if offer.kind > 30:
            continue  # Routed through dealer-only tables below, never into a stock array.
        offset = offer.kind * 8
        write(OWNED_FLEET_NAMES + offset, pack("<Q", BASE + REMOVED_VEHICLE_NAME),
              pack("<Q", BASE + names[f"name_{offer.kind}"]))
        # The rental register indexes a different name table with the same lengths.
        write(0xA238B48 + offset, pack("<Q", BASE + 0xA1A8A6B),
              pack("<Q", BASE + names[f"name_{offer.kind}"]))
        write(OWNED_FLEET_NAME_LENGTHS + offset, pack("<Q", len(b"Removed vehicle")),
              pack("<Q", len(offer.title)))

    extra_relocations = ()
    if fw30 or fw46:
        from fellward_dealer_01410 import extend_dealer
        extra_relocations = extend_dealer(read, write, append, machine, jump, offers, names, compare)

    def display_cases(register):
        return "\n".join(f"""
            cmp {register},{o.kind}
            jne title_next_{o.kind}
            lea rax,[rip+name_{o.kind}]
            mov edx,{len(o.title)}
            ret
        title_next_{o.kind}:
        """ for o in offers)

    if offers:
        from Steam01410.interaction_names_01410 import install as install_names
        identity = machine_identity("r8", "stock", "matched", man=man, volvo=volvo, scania=scania,
                                    ec530el=ec530el, ec950el=ec950el, crane=crane, jd50g=jd50g, ewr=ewr, q52=q52, fw30=fw30, fw46=fw46)
        install_names(machine, jump, identity,
                      {o.kind: (names[f"name_{o.kind}"], len(o.title)) for o in offers})
        label = machine(display_cases("cl")+f"""
            movzx eax,cl
            shl eax,3
            jmp {BASE+0x78EE9A6}
        """,names)
        jump(0x78EE9A0,"0fb6c1c1e003",label)

    trailer_names = {f"trailer_name_{offer.kind}": append(offer.title, 1) for offer in trailers}
    from Steam01410.transport_names_01410 import install as install_transport
    from uk_tipper_dealer_01410 import identity as trailer_identity
    install_transport(machine, jump, identity if offers else "jmp stock",
                      {o.kind: (names[f"name_{o.kind}"], len(o.title)) for o in offers},
                      trailer_identity("r8", compare, trailers),
                      {o.kind: (trailer_names[f"trailer_name_{o.kind}"], len(o.title)) for o in trailers})
    # The Owned Fleet detail renderer uses a separate category-2 switch which
    # otherwise prints the generic stock trailer name for every mod trailer.
    for site in (0x4C8FF00, 0x4C90D96):
        if trailers:
            cases = "\n".join(f"""
                cmp al,{offer.kind}
                jne owned_trailer_next_{offer.kind}
                lea r8,[rip+trailer_name_{offer.kind}]
                mov r9d,{len(offer.title)}
                lea rcx,[rbp+0x340]
                jmp {BASE+(0x4C90080 if site == 0x4C8FF00 else 0x4C90F20)}
            owned_trailer_next_{offer.kind}:
            """ for offer in trailers)
            label = machine(cases + f"mov r9d,8; jmp {BASE+site+6}", trailer_names)
            jump(site, "41b908000000", label)
    # Rental register rows, hire and return notices, and fleet details all
    # have their own category-2 branches. Keep the stock trailer fallback.
    if trailers:
        for site, register, following in (
            (0x3127804, "cl", 0x31278FF),
            (0x3127C01, "cl", 0x3127CFC),
            (0x4B50044, "r14b", 0x4B50159),
            (0x4B55590, "bl", 0x4B5569F),
            (0x4C805D3, "r13b", 0x4C806D1),
            (0x4C95696, "byte ptr [rbp+0x798]", 0x4C957A1),
        ):
            fleet = site == 0x4C95696
            ptr, size = ("r15", "r12d") if fleet else ("rax", "edx")
            expected = "41bc08000000" if fleet else "ba08000000"
            cases = "\n".join(f"""
                cmp {register},{o.kind}
                jne next_{o.kind}
                lea {ptr},[rip+trailer_name_{o.kind}]
                mov {size},{len(o.title)}
                jmp {BASE+following}
            next_{o.kind}:
            """ for o in trailers)
            resume = BASE + site + len(bytes.fromhex(expected))
            label = machine(cases + f"mov {size},8; jmp {resume}", trailer_names, site)
            jump(site, expected, label)

    title_cases = "".join(f"""
        cmp dl,{offer.kind}
        jne trailer_title_next_{offer.kind}
        lea rax,[rip+trailer_name_{offer.kind}]
        mov edx,{len(offer.title)}
        ret
    trailer_title_next_{offer.kind}:
    """ for offer in trailers)
    card_cases = "".join(f"""
        cmp ebx,{offer.kind}
        jne trailer_card_next_{offer.kind}
        mov eax,{trailer_indices[offer] if previews else STOCK_ROW}
        jmp {BASE+0x4C57B1C}
    trailer_card_next_{offer.kind}:
    """ for offer in trailers)
    trailer_title = f"""
        cmp cl,2
        jne machine_title
        {title_cases}
        jmp stock
    machine_title:
    """ if trailers else ""
    trailer_card = f"""
        cmp edi,2
        jne machine_card
        {card_cases}
        jmp stock
    machine_card:
    """ if trailers else ""

    for site in (0x4C80890,0x4C809E0):
        label = machine(f"""
            {trailer_title}
            test cl,cl
            jne stock
            {display_cases("dl")}
        stock:
            mov eax,edx
            mov edx,10
            jmp {BASE+site+7}
        """,names|trailer_names)
        jump(site,"89d0ba0a000000",label)

    machine_cards = "".join(f"""
        cmp ebx,{offer.kind}
        jne card_next_{offer.kind}
        mov eax,{ROW_COUNT+i if previews else offer.row}
        jmp {BASE+0x4C57B1C}
    card_next_{offer.kind}:
    """ for i, offer in enumerate(offers))
    card = machine(f"""
        {trailer_card}
        test edi,edi
        jne stock
        {machine_cards}
    stock:
        cmp rdi,0x15
        ja {BASE+0x4C57B58}
        jmp {BASE+0x4C57A42}
    """,{},0x4C57A38)
    jump(0x4C57A38,"4883ff150f8716010000",card)

    spawn_refs = {}
    if man:
        spawn_refs["man_format"] = append(bytes((len(MAN_ID),))+MAN_ID+b"\0",1)
    numbered = [offer for offer in offers if offer.numbered_slug]
    for offer in numbered:
        spawn_refs[f"slug_{offer.kind}"] = append(offer.numbered_slug, 1)
    pending_man = f"""
        cmp r9b,2
        jne possible_volvo
        lea rdx,[rip+man_format]
        xor r8d,r8d
        jmp {BASE+0x4BC4C8D}
    possible_volvo:
    """ if man else ""
    pending_numbered = "\n".join(f"""
        cmp r9b,{offer.kind}
        jne next_{offer.kind}
        lea rax,[rip+slug_{offer.kind}]
        mov edx,{len(offer.numbered_slug)}
        jmp stock
    next_{offer.kind}:
    """ for offer in numbered)
    if offers:
        pending = machine(f"""
        {pending_man}
        {pending_numbered}
    stock:
        mov qword ptr [rsp+0x28],rax
        mov qword ptr [rsp+0x30],rdx
        jmp {BASE+0x4BC4C55}
        """, spawn_refs,0x4BC4C4B)
        jump(0x4BC4C4B, "48894424284889542430", pending)

    delivery_man = f"""
        cmp bl,2
        jne possible_volvo
        mov r10,qword ptr [rbp+0x3290]
        mov r8,qword ptr [r10+0x2e58]
        mov r10,qword ptr [r10+0x2e50]
    next_machine:
        test r8,r8
        jz new_man
        cmp byte ptr [r10+0x616],9
        jne advance
        cmp qword ptr [r10+0x10],{len(MAN_ID)}
        jne advance
        mov r9,qword ptr [r10+8]
        test r9,r9
        jz advance
        {compare('r9',MAN_ID,'advance')}
        mov byte ptr [r11],0xff
        jmp {BASE+0x757B1BA}
    advance:
        add r10,0x620
        dec r8
        jmp next_machine
    new_man:
        mov byte ptr [r11],bl
        mov bl,9
        jmp stock
    possible_volvo:
    """ if man else ""
    delivery_numbered = "\n".join(f"""
        cmp bl,{offer.kind}
        jne next_{offer.kind}
        mov byte ptr [r11],bl
        mov bl,{offer.stock_kind}
        jmp stock
    next_{offer.kind}:
    """ for offer in numbered)
    if offers:
        delivery = machine(f"""
        mov bl,byte ptr [rax+0x11c8]
        lea r11,[rip+delivery_tag]
        mov byte ptr [r11],0
        {delivery_man}
        {delivery_numbered}
    stock:
        jmp {BASE+0x757A4FE}
        """,{"delivery_tag":flag},0x757A4F8)
        jump(0x757A4F8,"8a98c8110000",delivery)

    if man:
        message=b"YOU ALREADY OWN A TARWICK HOOKLIFT"
        failure=append(bytes((len(message),))+message+b"\0",1)
        notice = machine(f"""
        lea r11,[rip+delivery_tag]
        cmp byte ptr [r11],0xff
        jne stock
        mov byte ptr [r11],0
        lea rdx,[rip+failure]
        jmp {BASE+0x757B1E4}
    stock:
        lea rdx,[rip+stock_error]
        jmp {BASE+0x757B1E4}
        """,{"delivery_tag":flag,"failure":failure,"stock_error":0xB30069E},0x757B1DD)
        jump(0x757B1DD,"488d15ba54d803",notice)

    construct_man = f"""
        cmp edx,2
        jne possible_volvo
        lea rdx,[rip+man_format]
        lea rcx,[rbp+0x6a0]
        xor r8d,r8d
        jmp {BASE+0x739DB3C}
    possible_volvo:
    """ if man else ""
    construct_numbered = "\n".join(f"""
        cmp edx,{offer.kind}
        jne next_{offer.kind}
        lea rcx,[rip+slug_{offer.kind}]
        mov eax,{len(offer.numbered_slug)}
        jmp stock
    next_{offer.kind}:
    """ for offer in numbered)
    if offers:
        constructor = machine(f"""
        lea r11,[rip+delivery_tag]
        movzx edx,byte ptr [r11]
        mov byte ptr [r11],0
        {construct_man}
        {construct_numbered}
    stock:
        mov qword ptr [rbp+0x808],rcx
        mov qword ptr [rbp+0x810],rax
        jmp {BASE+0x739DAFE}
        """, {"delivery_tag":flag, **spawn_refs},0x739DAF0)
        jump(0x739DAF0,"48898d0808000048898510080000",constructor)

    if offers:
        ownership = machine(f"""
        {machine_identity("r14", "stock", "compare_kind", man=man, volvo=volvo, scania=scania,
                          ec530el=ec530el, ec950el=ec950el, crane=crane, jd50g=jd50g, ewr=ewr, q52=q52, fw30=fw30, fw46=fw46)}
    stock:
        movzx eax,byte ptr [r14+0x616]
    compare_kind:
        cmp al,byte ptr [rbp+0x798]
        movzx eax,byte ptr [rbp+0x798]
        lea r14,[r14+0x620]
        jne {BASE+0x4C8EF50}
        jmp {BASE+0x4C8EF7A}
        """,{},0x4C8EF63)
        jump(0x4C8EF63,"0fb68598070000413886160600004d8db62006000075d6",ownership)
    relocations = tuple(base + i*ROW_SIZE + offset for base in dict.fromkeys((table, display_table))
                        for i in range(count) for offset in (0,16))
    if trailers:
        from uk_tipper_dealer_01410 import install_trailers

        relocations += install_trailers(read,write,append,machine,jump,compare, {
            offer: table+index*ROW_SIZE for offer,index in trailer_indices.items()
        })
    if previews:
        from dealer_previews_01410 import install_previews
        entries=[(0,offer.kind,ROW_COUNT+i,offer.preview)
                 for i,offer in enumerate(offers)]
        entries.extend((2,offer.kind,index,offer.preview) for offer,index in trailer_indices.items())
        install_previews(write,append,machine,jump,catalogue=table,count=count,mask=mask,entries=entries)
    return relocations + extra_relocations

def build(source, target, *, expected_sha=STEAM_01410,dada=False,equipment=False,uk_tipper=False,
          pto_runtime=None,previews=False,man=True,volvo=True,scania=False,ec530el=False,ec950el=False,crane=False,jd50g=False, ewr=False,q52=False,fw30=False,fw46=False,man_drawbar=False, listings=None, cab_camera=False):
    """Build one candidate from a verified stock or explicitly pinned staged image."""
    image = bytearray(Path(source).read_bytes())
    if sha256(image).hexdigest() != expected_sha:
        raise ValueError("Unexpected Steam dealer source fingerprint")
    pe = pefile.PE(data=image, fast_load=True)
    optional = pe.OPTIONAL_HEADER
    if optional.ImageBase != BASE or pe.sections[0].Misc_VirtualSize != 0x098760AB:
        raise ValueError("Unexpected 0.1.4.10 image layout")
    last=pe.sections[-1]
    header=last.get_file_offset()+40
    if header+80>optional.SizeOfHeaders or any(image[header:header+80]):
        raise ValueError("Not enough room for dealer section headers")
    raw_end=last.PointerToRawData+last.SizeOfRawData
    signature=optional.DATA_DIRECTORY[4]
    if raw_end!=len(image) and (signature.VirtualAddress!=raw_end or raw_end+signature.Size!=len(image)):
        raise ValueError("Unexpected Steam image overlay")
    raw=raw_end
    flag=optional.SizeOfImage
    origin=flag+optional.SectionAlignment
    work=bytearray()
    assembler=Ks(KS_ARCH_X86,KS_MODE_64)
    ex=optional.DATA_DIRECTORY[3]
    rel=optional.DATA_DIRECTORY[5]
    frames=list(iter_unpack("<III",pe.get_data(ex.VirtualAddress,ex.Size)))
    native=tuple(frames)
    starts=[frame[0] for frame in native]

    def read(rva,length):
        p=pe.get_offset_from_rva(rva)
        return bytes(image[p:p+length])

    def write(rva,expected,value):
        if len(expected)!=len(value) or read(rva,len(expected))!=expected:
            raise ValueError(f"Unexpected dealer instructions at RVA {rva:#x}")
        p=pe.get_offset_from_rva(rva)
        image[p:p+len(value)]=value

    def append(value, alignment):
        work.extend(bytes(-len(work)%alignment))
        rva=origin+len(work)
        work.extend(value)
        return rva

    def machine(asm,refs,frame=None,*,extra_stack=None):
        rva=origin+aligned(len(work),16)
        footer="\n".join(literal(label,pack("<Q",0xCBDF21653A008C11+i))
                         for i,label in enumerate(refs))
        compiled=bytearray(assembler.asm(asm+"\n"+footer,BASE+rva)[0])
        for i,wanted in enumerate(refs.values()):
            marker=compiled.index(pack("<Q",0xCBDF21653A008C11+i))
            uses=[]
            for pos in range(marker-6):
                if compiled[pos:pos+2] in (b"\x48\x8d",b"\x4c\x8d") and compiled[pos+2]&0xc7==5:
                    if pos+7+unpack_from("<i",compiled,pos+3)[0]==marker:
                        uses.append(pos)
            if len(uses)!=1:
                raise ValueError("Invalid dealer data reference")
            pos=uses[0]
            pack_into("<i",compiled,pos+3,wanted-rva-pos-7)
        assert append(compiled,16)==rva
        if frame is not None:
            parent=native[bisect_right(starts,frame)-1]
            if not parent[0]<=frame<parent[1]:
                raise ValueError("Missing checked native dealer unwind frame")
            frame_register = pe.get_data(parent[2]+3,1)[0]
            if extra_stack:
                prologue,allocation = extra_stack
                if allocation%8 or not 0<allocation<=0x7fff8 or not 0<prologue<256:
                    raise ValueError("Invalid Equipment unwind allocation")
                descriptor = bytes((0x21,prologue,2,frame_register,prologue,1)) + pack("<H",allocation//8)
            else:
                descriptor = bytes((0x21,0,0,frame_register))
            unwind=append(descriptor+pack("<III",*parent),4)
            frames.append((rva,rva+len(compiled),unwind))
        elif extra_stack is not None:
            prologue,allocation = extra_stack
            if allocation%8 or not 0<allocation<=0x7fff8 or not 0<prologue<256:
                raise ValueError("Invalid dealer unwind allocation")
            descriptor = bytes((1,prologue,2,0,prologue,1)) + pack("<H",allocation//8)
            frames.append((rva,rva+len(compiled),append(descriptor,4)))
        return rva

    def jump(site, expected, address):
        original=bytes.fromhex(expected)
        code=(b"\xe9"+pack("<i",address-site-5)).ljust(len(original),b"\x90")
        write(site,original,code)

    relocate=install(read,write,append,machine,jump,flag,uk_tipper=uk_tipper,dada=dada,previews=previews,
                     man=man,volvo=volvo,scania=scania,ec530el=ec530el,ec950el=ec950el,crane=crane,jd50g=jd50g, ewr=ewr,q52=q52,fw30=fw30,fw46=fw46,man_drawbar=man_drawbar, listings=listings)
    if pto_runtime is not None and not equipment:
        raise ValueError("The PTO runtime requires the Equipment dial adapter")
    state_size = 1
    crane_equipment_state = None
    if equipment:
        from man_drag_equipment_01410 import STATE_SIZE, install_equipment
        equipment_state = flag+0x20
        state_size = 0x20+STATE_SIZE
        if pto_runtime is not None:
            from pto_equipment_runtime_01410 import STATE_RUNTIME_SIZE, install_pto_equipment_tick
            phase=next(s for s in pe.sections if s.Name.rstrip(b"\0")==b".ptodata")
            if (not phase.Characteristics&0x80000000 or phase.Misc_VirtualSize<0x3f4
                    or pto_runtime["phase_data"]!=phase.VirtualAddress
                    or pto_runtime["gameplay_view"]!=phase.VirtualAddress+0x3e0
                    or read(pto_runtime["gameplay_view"],8)!=b"PTOGAME2"):
                raise ValueError("Unexpected writable PTO state and gameplay view")
            if pto_runtime.get("man_pto"):
                pe.parse_data_directories(directories=[1])
                functions={b"GetForegroundWindow",b"GetWindowThreadProcessId",b"GetCurrentProcessId"}
                if pto_runtime.get("man_drawbar_pto"):
                    functions.add(b"GetAsyncKeyState")
                win32={item.name:item.address-BASE for entry in pe.DIRECTORY_ENTRY_IMPORT
                       for item in entry.imports if item.name in functions}
                if win32.keys()!=functions:
                    raise ValueError("Missing the stock PTO focus APIs")
                win32={name.decode():rva for name,rva in win32.items()}
                pto_runtime={**pto_runtime,"imports":pto_runtime["imports"]|win32}
            if dada:
                from marker_motion import install as install_dada_lights
                pto_runtime["dada"]=phase.VirtualAddress+4096
                install_dada_lights(machine,jump,compare,pto_runtime["dada"]+144)
            install_pto_equipment_tick(machine,jump,compare,state=equipment_state,
                                       read=read,append=append,install_rpm=not crane,**pto_runtime)
            state_size=max(state_size,0x20+STATE_RUNTIME_SIZE)
            if pto_runtime.get("drawbar"):
                from man_drawbar_01410 import RUNTIME_STATE_SIZE
                state_size=max(state_size,0x20+RUNTIME_STATE_SIZE)
            if pto_runtime.get("man_pto"):
                from man_pto_01410 import STATE_SIZE as MAN_STATE_SIZE
                state_size=max(state_size,0x20+MAN_STATE_SIZE)
    if crane or cab_camera or q52:
        pe.parse_data_directories(directories=[1])
        names = {b"LoadLibraryExW", b"GetProcAddress"}
        imports = {item.name: item.address - BASE for entry in pe.DIRECTORY_ENTRY_IMPORT
                   for item in entry.imports if item.name in names}
        if imports.keys() != names:
            raise ValueError("Missing the stock cab loading APIs")
    if crane:
        from crane_hud_runtime_01410 import install as install_crane_hud
        from crane_panel_runtime_01410 import (
            BIND_VISUALS_OFFSET, LIFT_HOOK_OFFSET, LIFT_LENGTH_OFFSET, LIFT_OWNED_LENGTH_OFFSET, LIFT_OWNED_SLING_OFFSET,
            LIFT_PRESSED_OFFSET, LIFT_SOLVER_OFFSET, LIFT_TIP_OFFSET, LUFF_OFFSET, OPERATOR_CYCLE_OFFSET,
            OPERATOR_VIEW_OFFSET, ORBIT_OFFSET,
            RENDER_VISUALS_OFFSET, ROUTE_INPUT_OFFSET,
            STATE_SIZE as CRANE_PANEL_SIZE, install as install_crane_panel,
        )

        panel_offset = aligned(state_size, 16)
        state_size = panel_offset + CRANE_PANEL_SIZE
        panel_state = flag + panel_offset
        if equipment:
            from crane_input_runtime_01410 import install as install_crane_input
            from crane_lift_admission_01410 import install_lift_admission
            from crane_luff_runtime_01410 import install_luff
            from crane_operator_cab_runtime_01410 import install_operator_cab
            from crane_orbit_runtime_01410 import install as install_crane_orbit
            from crane_render_runtime_01410 import install_render
            from crane_rigging_runtime_01410 import (
                install_hook_selector, install_lift_deploy, install_lift_press, install_owned_line, install_solver_tip,
            )
            from pto_equipment_runtime_01410 import install_pto_rpm

            crane_equipment_state = flag + state_size
            state_size += STATE_SIZE
            install_crane_input(machine, jump, panel_state + ROUTE_INPUT_OFFSET,
                                equipment_state=crane_equipment_state)
            install_pto_rpm(machine, jump,
                            state=equipment_state if pto_runtime is not None else None,
                            phase_data=pto_runtime["phase_data"] if pto_runtime is not None else None,
                            crane_state=crane_equipment_state)
            install_luff(machine, jump, cache_luff=panel_state + LUFF_OFFSET)
            if not q52:
                install_render(machine, jump, append, imports,
                               cache_bind=panel_state + BIND_VISUALS_OFFSET,
                               cache_render=panel_state + RENDER_VISUALS_OFFSET)
            install_operator_cab(machine, jump, cache_cycle=panel_state + OPERATOR_CYCLE_OFFSET,
                                 cache_view=panel_state + OPERATOR_VIEW_OFFSET)
            install_crane_orbit(machine, jump, cache_orbit=panel_state + ORBIT_OFFSET)
            install_lift_admission(machine, jump, cache_solver=panel_state + LIFT_SOLVER_OFFSET)
            install_lift_press(machine, jump, cache_pressed=panel_state + LIFT_PRESSED_OFFSET)
            install_lift_deploy(machine, jump, cache_tip=panel_state + LIFT_TIP_OFFSET,
                                cache_length=panel_state + LIFT_LENGTH_OFFSET)
            install_hook_selector(machine, jump, cache_hook=panel_state + LIFT_HOOK_OFFSET)
            install_solver_tip(machine, jump, cache_tip=panel_state + LIFT_SOLVER_OFFSET)
            install_owned_line(machine, jump, cache_length=panel_state + LIFT_OWNED_LENGTH_OFFSET,
                               cache_sling=panel_state + LIFT_OWNED_SLING_OFFSET)
        install_crane_panel(machine, jump, append, panel_state, imports, equipment_state=crane_equipment_state)
        install_crane_hud(machine, write)
    if equipment:
        install_equipment(machine, jump, equipment_state, crane_state=crane_equipment_state)
    if q52:
        # The two machines share the stock binding and render sites.
        from q52_render import install_render as install_q52

        cache = aligned(state_size, 8)
        state_size = cache + 40
        if state_size > optional.SectionAlignment:
            raise ValueError("No room for the Q52 render state")
        install_q52(machine, jump, append, imports, write, cache=flag + cache, crane=crane, ewr=ewr, read=read)
    if cab_camera:
        from cab_camera_runtime_01410 import install_camera

        cache = aligned(state_size, 8)
        state_size = cache + 8
        if state_size > optional.SectionAlignment:
            raise ValueError("No room for the cab camera state")
        install_camera(machine, jump, append, imports, flag + cache)
    grouped={}
    for address in relocate:
        grouped.setdefault(address & ~0xfff,[]).append(0xa000 | (address&0xfff))
    blocks=bytearray(pe.get_data(rel.VirtualAddress,rel.Size))
    for page,items in sorted(grouped.items()):
        if len(items)%2:
            items.append(0)
        payload=pack(f"<{len(items)}H",*items)
        blocks.extend(pack("<II",page,8+len(payload))+payload)
    directory=append(blocks,4)
    exceptions=b"".join(pack("<III",*item) for item in sorted(frames))
    table=append(exceptions,4)

    code_raw=raw+optional.FileAlignment
    code_size=aligned(len(work),optional.FileAlignment)
    for h,name,vsize,vaddr,rsize,raddr,flags in (
        (header,b".gdstate",state_size,flag,optional.FileAlignment,raw,0xc0000040),
        (header+40,b".gdealer",len(work),origin,code_size,code_raw,0x60000020),
    ):
        pack_into("<8sIIIIIIHHI",image,h,name,vsize,vaddr,rsize,raddr,0,0,0,0,flags)
    pack_into("<H",image,pe.FILE_HEADER.get_field_absolute_offset("NumberOfSections"),len(pe.sections)+2)
    for key,value in (
        ("SizeOfImage",aligned(origin+len(work),optional.SectionAlignment)),
        ("SizeOfCode",optional.SizeOfCode+code_size),
        ("SizeOfInitializedData",optional.SizeOfInitializedData+optional.FileAlignment),
        ("CheckSum",0),
    ):
        pack_into("<I",image,optional.get_field_absolute_offset(key),value)
    pack_into("<II",image,ex.get_file_offset(),table,len(exceptions))
    pack_into("<II",image,rel.get_file_offset(),directory,len(blocks))
    pack_into("<II",image,signature.get_file_offset(),0,0)
    with Path(target).open("xb") as output:
        output.write(memoryview(image)[:raw_end])
        output.write(bytes(optional.FileAlignment))
        output.write(work.ljust(code_size,b"\0"))


if __name__=="__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("target",type=Path)
    parser.add_argument("source_sha256",nargs="?",default=STEAM_01410)
    parser.add_argument("--equipment",action="store_true")
    parser.add_argument("--uk-tipper",action="store_true")
    parser.add_argument("--previews",action="store_true")
    args = parser.parse_args()
    build(args.source,args.target,expected_sha=args.source_sha256,equipment=args.equipment,
          uk_tipper=args.uk_tipper,previews=args.previews)
