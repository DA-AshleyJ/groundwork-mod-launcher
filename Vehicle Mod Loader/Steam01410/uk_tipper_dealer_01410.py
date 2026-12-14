"""Distinct UK Aggregate Tipper dealer routes for Steam 0.1.4.10."""
from dataclasses import dataclass
from struct import pack, pack_into

from runtime.vehicle_dealer_ids import MAN_TRAILER_DEALER_IDS, TIPPER_DEALER_ID

BASE = 0x140000000

STOCK_CATEGORY = 2
STOCK_ROW = 22


@dataclass(frozen=True)
class TrailerOffer:
    kind: int
    token: int
    stock_kind: int
    slug: bytes
    title: bytes
    description: bytes
    preview: bytes
    legacy: tuple[bytes, ...] = ()
    category: bytes = b"Hooklift Body"

    @property
    def prefix(self):
        return b"runtime-" + self.slug + b"-"


from runtime.vehicle_dealer_ids import DADA_DEALER_ID

DADA = TrailerOffer(DADA_DEALER_ID,0x97,1,b"dada-low-loader",b"Redmere Low Loader",
                       b"Extendable deck, steering axles and rear ramps",b"gwm16", category=b"Low Loader")
UK = TrailerOffer(TIPPER_DEALER_ID, 0x81, 1, b"aggregate-tipper", b"UK Aggregate Tipper",
                  b"15.5 m3 tipping semi-trailer with PTO", b"gwm02", category=b"Aggregate Tipper")
MAN_TIPPER = TrailerOffer(MAN_TRAILER_DEALER_IDS["man-tipper-body"], 0x90, 0, b"man-hooklift-tipper", b"Tarwick Hooklift Tipper Body",
                          b"Detachable hooklift tipper body", b"gwm05", (b"runtime-low-loader-0",))
MAN_FLATBED = TrailerOffer(MAN_TRAILER_DEALER_IDS["man-flatbed-body"], 0x91, 0, b"man-hooklift-flatbed", b"Tarwick Hooklift Flatbed Body",
                           b"Detachable hooklift flatbed body", b"gwm06", (b"runtime-low-loader-1",))
MAN_DRAWBAR = TrailerOffer(MAN_TRAILER_DEALER_IDS["man-drawbar"], 0x92, 1, b"man-hooklift-drawbar", b"Tarwick Hooklift Drawbar",
                           b"Drawbar trailer for hooklift bodies", b"gwm07",
                           (b"man-hooklift-drag-0", b"runtime-platform-trailer-3"), category=b"Hooklift Drawbar")
CARGO_BODIES = tuple(
    TrailerOffer(MAN_TRAILER_DEALER_IDS[f"man-{slug}-body"], token, 0,
                 b"man-hooklift-"+slug.encode(), b"Tarwick Hooklift "+title, description, preview)
    for slug,token,title,description,preview in (
        ("dropside",0x93,b"Dropside",b"Low steel sides and folding ramp",b"gwm12"),
        ("cage",0x94,b"Mesh Cage",b"High mesh sides and folding ramp",b"gwm13"),
        ("bolster",0x95,b"Bolster Bed",b"Four pairs of load stakes and rear ramp",b"gwm14"),
    )
)
UK_KIND, UK_TOKEN, UK_TITLE, UK_DESCRIPTION, UK_SLUG, UK_PREFIX = (
    UK.kind, UK.token, UK.title, UK.description, UK.slug, UK.prefix,
)
STOCK_TRAILER_KIND = UK.stock_kind


def identity(record, compare, offers):
    cases = []
    for offer in offers:
        tag = offer.kind
        aliases = "".join(f"""
            cmp qword ptr [{record}+0x50],{len(alias)}
            jne alias_next_{tag}_{i}
            {compare('rax',alias,f'alias_next_{tag}_{i}')}
            jmp selected_{tag}
        alias_next_{tag}_{i}:
        """ for i, alias in enumerate(offer.legacy))
        cases.append(f"""
            cmp r11b,{offer.stock_kind+1}
            jne next_{tag}
            {aliases}
            cmp qword ptr [{record}+0x50],{len(offer.prefix)+1}
            jb next_{tag}
            cmp qword ptr [{record}+0x50],{len(offer.prefix)+20}
            ja next_{tag}
            {compare('rax',offer.prefix,f'next_{tag}')}
            mov r11d,dword ptr [{record}+0x50]
            sub r11d,{len(offer.prefix)}
            add rax,{len(offer.prefix)}
        digit_{tag}:
            cmp byte ptr [rax],48
            jb ordinary_trailer
            cmp byte ptr [rax],57
            ja ordinary_trailer
            inc rax
            dec r11d
            jnz digit_{tag}
        selected_{tag}:
            mov r11d,{(tag<<8)|STOCK_CATEGORY}
            jmp trailer_done
        next_{tag}:
        """)
    return f"""
        movzx r11d,byte ptr [{record}+0x230]
        inc r11b
        mov rax,qword ptr [{record}+0x48]
        test rax,rax
        jz trailer_done
        {''.join(cases)}
    ordinary_trailer:
        movzx r11d,byte ptr [{record}+0x230]
        inc r11b
    trailer_done:
    """


def install_man_checkout(write, machine, jump, compare, singletons):
    allocator = 0x7913C10
    # Start each singleton from its own ordinal zero. Reserve the legacy
    # MAN body ordinals from the stock low-loader's separate allocator.
    for site, signature, initial, count in (
        (0x7913C91, "48899c2498000000", "mov qword ptr [rsp+0x98],rbx", "rbx"),
        (0x7913ED3, "4c8d642458", "lea r12,[rsp+0x58]", "rbx"),
        (0x7913FB4, "4531e44c8d6c2420", "xor r12d,r12d; lea r13,[rsp+0x20]", "r12"),
    ):
        custom = "".join(f"cmp r8b,{offer.token}; je singleton\n" for offer in singletons)
        entry = machine(f"""
            {initial}
            {custom}
            test r8b,r8b
            jne done
            cmp {count},2
            jae done
            mov {count},2
            jmp done
        singleton:
            xor {count},{count}
        done:
            jmp {BASE+site+len(bytes.fromhex(signature))}
        """, {}, site)
        jump(site, signature, entry)

    admission = {}
    for offer in singletons:
        candidate = offer.prefix + b"0"
        admission[offer] = machine(f"""
            sub rsp,0x58
            mov rax,[rbp+0x19d8]
            test rax,rax
            jz reject
            mov rdx,[rax]
            test rdx,rdx
            jz reject
            mov [rsp+0x48],rdx
            mov rax,[rdx+0x2a00]
            imul rax,rax,0x238
            mov r10,[rdx+0x29f8]
            add rax,r10
            mov [rsp+0x50],rax
        scan:
            cmp r10,[rsp+0x50]
            jae check_reservation
            {identity('r10',compare,(offer,))}
            cmp r11d,{(offer.kind<<8)|STOCK_CATEGORY}
            je reject
            add r10,0x238
            jmp scan
        check_reservation:
            lea rcx,[rsp+0x28]
            lea r9,[rdx+0x2880]
            add rdx,0x29f0
            mov r8d,{offer.token}
            call {BASE+allocator}
            xor r10d,r10d
            cmp qword ptr [rsp+0x38],{len(candidate)}
            jne release
            mov r11,[rsp+0x30]
            test r11,r11
            jz release
            {compare('r11',candidate,'release')}
            mov r10d,1
        release:
            mov [rsp+0x40],r10d
            cmp qword ptr [rsp+0x28],0
            je admitted
            lea rax,[rip+get_heap]
            call qword ptr [rax]
            mov rcx,rax
            xor edx,edx
            mov r8,[rsp+0x30]
            lea rax,[rip+free_heap]
            call qword ptr [rax]
        admitted:
            mov eax,[rsp+0x40]
            add rsp,0x58
            ret
        reject:
            xor eax,eax
            add rsp,0x58
            ret
        """, {"get_heap": 0x9878C18, "free_heap": 0x9878C10}, extra_stack=(4,0x58))

    for site, native, category, kind in (
        (0x4C792DE, 0x4B551A0, "dl", "r8b"),
        (0x4C78F8B, 0x4B4FA20, "r9b", "byte ptr [rsp+0x28]"),
    ):
        guarded_cases = []
        for offer, test in admission.items():
            guard = machine(f"""
                sub rsp,0x48
                mov [rsp+0x20],rcx
                mov [rsp+0x28],rdx
                mov [rsp+0x30],r8
                mov [rsp+0x38],r9
                call {BASE+test}
                test eax,eax
                jz blocked
                mov rcx,[rsp+0x20]
                mov rdx,[rsp+0x28]
                mov r8,[rsp+0x30]
                mov r9,[rsp+0x38]
                add rsp,0x48
                jmp {BASE+native}
            blocked:
                add rsp,0x48
                ret
            """, {}, extra_stack=(4,0x48))
            guarded_cases.append(f"cmp {kind},{offer.kind}; je {BASE+guard}")
        entry = machine(f"""
            cmp {category},2
            jne stock
            {chr(10).join(guarded_cases)}
        stock:
            jmp {BASE+native}
        """, {})
        write(site,b"\xe8"+pack("<i",native-site-5),b"\xe8"+pack("<i",entry-site-5))


def install_trailers(read, write, append, machine, jump, compare, rows):
    offers = tuple(rows)
    for site, original, category, choice, order, before in (
        (0x4C7941F,"888ff0110000","byte ptr [rbp+0x19d6]","byte ptr [rbp+0x19d7]","rdi","cl"),
        (0x4C79EB0,"8881f0110000","r12b","bl","rcx","al"),
    ):
        cases = "".join(f"""
            cmp {choice},{offer.kind}
            jne next_{offer.kind}
            mov byte ptr [{order}+0x11f0],{offer.token}
            jmp {BASE+site+6}
        next_{offer.kind}:
        """ for offer in offers)
        route = machine(f"""
            cmp {category},2
            jne stock
            {cases}
        stock:
            mov byte ptr [{order}+0x11f0],{before}
            jmp {BASE+site+6}
        """,{},site)
        jump(site,original,route)

    pending_cases = "".join(f"""
        cmp r9b,{offer.kind}
        jne pending_next_{offer.kind}
        mov r8d,{offer.token}
        jmp allocate
    pending_next_{offer.kind}:
    """ for offer in offers)
    pending = machine(f"""
        cmp r8b,2
        jne stock
        {pending_cases}
    stock:
        sub rsp,0x58
        cmp r8b,4
        jmp {BASE+0x4BC4C08}
    allocate:
        lea r9,[rdx+0x2880]
        add rdx,0x29f0
        jmp {BASE+0x7913C10}
    """,{})
    jump(0x4BC4C00,"4883ec584180f804",pending)

    # Only the identity allocator receives the custom token. Native physics and
    # visual construction continue to receive a normal platform trailer kind.
    delivery_cases = "".join(f"""
        cmp bl,{offer.token}
        jne delivery_next_{offer.token}
        mov ebx,{offer.stock_kind}
        jmp stock
    delivery_next_{offer.token}:
    """ for offer in offers)
    delivery = machine(f"""
        {delivery_cases}
    stock:
        lea rax,[rip+stock_specs]
        jmp {BASE+0x75767FF}
    """,{"stock_specs":0xB3D97E8},0x75767F8)
    jump(0x75767F8,"488d05e92fe603",delivery)

    # Native allocation formats the same slug in all three reservation cases.
    # Extend its read-only slug and length tables using the verified indices.
    stock_pointers=0xB3D9470
    stock_sizes=0xB3D9490
    source_size=4*8
    pointer_prefix=read(stock_pointers,source_size)
    size_prefix=read(stock_sizes,source_size)
    if len(pointer_prefix)!=source_size or len(size_prefix)!=source_size:
        raise ValueError("Truncated trailer identifier table")
    table_size = (max(offer.token for offer in offers) + 1) * 8
    pointers = bytearray(pointer_prefix.ljust(table_size, b"\0"))
    sizes = bytearray(size_prefix.ljust(table_size, b"\0"))
    for offer in offers:
        pack_into("<Q", pointers, offer.token*8, BASE+append(offer.slug,1))
        pack_into("<Q", sizes, offer.token*8, len(offer.slug))
    pointer_table=append(pointers,8)
    size_table=append(sizes,8)
    for site,stock_address,new_address in (
        (0x7913C6B,stock_pointers,pointer_table),
        (0x7913EB4,stock_pointers,pointer_table),
        (0x7913C7E,stock_sizes,size_table),
        (0x7913EC8,stock_sizes,size_table),
        (0x7913FA9,stock_sizes,size_table),
    ):
        write(site,b"\x48\x8d\x0d"+pack("<i",stock_address-site-7),
              b"\x48\x8d\x0d"+pack("<i",new_address-site-7))

    lookup_cases = "".join(f"""
        cmp dl,{offer.kind}
        jne lookup_next_{offer.kind}
        lea rax,[rip+detail_{offer.kind}]
        ret
    lookup_next_{offer.kind}:
    """ for offer in offers)
    lookup=machine(f"""
        cmp cl,2
        jne stock
        {lookup_cases}
    stock:
        cmp cl,0x15
        ja {BASE+0x4C80E0C}
        jmp {BASE+0x4C80DE5}
    """,{f"detail_{offer.kind}": row for offer, row in rows.items()})
    jump(0x4C80DE0,"80f9157727",lookup)

    resolve=machine(f"""
        lea r10,[rax+rcx]
        {identity('r10',compare,offers)}
        movzx eax,r11b
        mov edx,r11d
        shr edx,8
        ret
    """,{})
    jump(0x4CDB2DD,"0fb6840830020000fec0",resolve)

    owned = machine(f"""
        cmp dword ptr [rbp+0x758],2
        je {BASE+0x4C8E8B0}
        cmp dword ptr [rbp+0x758],0x13
        je {BASE+0x4C8E8B0}
        cmp dword ptr [rbp+0x758],0
        je {BASE+0x4C8E8B0}
        jmp {BASE+0x4C8E928}
    """,{},0x4C8E916)
    jump(0x4C8E916,"83bd5807000013749183bd58070000007488",owned)

    count = machine(f"""
        cmp dl,1
        jb stock
        cmp dl,4
        ja stock
        xor r10d,r10d
        mov r9,qword ptr [rcx+0x2a00]
        test r9,r9
        jz done
        mov rcx,qword ptr [rcx+0x29f8]
    next_record:
        {identity('rcx',compare,offers)}
        cmp r11b,dl
        jne advance
        cmp dl,2
        jne record
        shr r11d,8
        cmp r11b,r8b
        jne advance
    record:
        inc r10
    advance:
        add rcx,0x238
        dec r9
        jnz next_record
    done:
        mov rax,r10
        ret
    stock:
        push rsi
        push rdi
        movzx eax,dl
        jmp {BASE+0x4BC2215}
    """,{})
    jump(0x4BC2210,"56570fb6c2",count)
    singletons = tuple(offer for offer in (MAN_TIPPER, MAN_DRAWBAR) if offer in rows)
    if singletons:
        install_man_checkout(write, machine, jump, compare, singletons)
    return tuple(pointer_table+i*8 for i in (*range(4), *(offer.token for offer in offers)))
