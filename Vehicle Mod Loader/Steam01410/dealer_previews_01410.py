"""Checked showroom preview vector for the additional 0.1.4.10 dealer rows."""
from struct import pack

BASE = 0x140000000
STOCK_COUNT = 40
ROW_SIZE = 56
STOCK_TABLE = 0xA156E58
OLD_TO_NEW = 0x34C3A0

def install_previews(write, append, machine, jump, *, catalogue, count, mask, entries):
    for old, before, after, fmt in (
        (0x3B54A07,STOCK_COUNT,count,"<b"),
        (0x3B54A2E,STOCK_COUNT-1,count-1,"<b"),
        (0x3B54A43,STOCK_COUNT,count,"<i"),
        (0x3B54A4A,-STOCK_COUNT,-count,"<b"),
        (0x3B54A5F,STOCK_COUNT*24,count*24,"<i"),
        (0x3B54A6A,STOCK_COUNT*24+8,count*24+8,"<i"),
        (0x3B54B10,STOCK_COUNT,count,"<i"),
        (0x3B54B76,STOCK_COUNT-1,count-1,"<b"),
        (0x3B54B83,STOCK_COUNT-1,count-1,"<b"),
        (0x3B54B9A,STOCK_COUNT-2,count-2,"<b"),
        (0x3B54BF4,-(STOCK_COUNT-1),-(count-1),"<b"),
        (0x3B54C22,STOCK_COUNT-1,count-1,"<i"),
        (0x3B54CD7,STOCK_COUNT,count,"<b"),
        (0x3B54CD9,STOCK_COUNT,count,"<i"),
        (0x3B54D8F,0x108211B0,0x108211B0&~mask,"<I"),
        (0x3B55396,0x6d+STOCK_COUNT*ROW_SIZE,0x6d+((count+1)&~1)*ROW_SIZE,"<i"),
        (0x3B553D2,0x6d+STOCK_COUNT*ROW_SIZE,0x6d+((count+1)&~1)*ROW_SIZE,"<i"),
    ):
        write(old+OLD_TO_NEW,pack(fmt,before),pack(fmt,after))
    for old,opcode,offset in ((0x3B54CFD,b"\x4c\x8d\x35",53),(0x3B54F88,b"\x4c\x8d\x3d",0)):
        site=old+OLD_TO_NEW
        write(site,opcode+pack("<i",STOCK_TABLE+offset-site-7),
              opcode+pack("<i",catalogue+offset-site-7))

    # Owned Fleet has its own two-row lookup, independent of the dealer grid.
    # Use the padded catalogue here as well so an added machine keeps its card.
    site = 0x4C91FCF
    opcode = b"\x4c\x8d\x0d"
    write(site, opcode + pack("<i", STOCK_TABLE-site-7),
          opcode + pack("<i", catalogue-site-7))
    write(0x4C91FEB, pack("<i", 0x6d+STOCK_COUNT*ROW_SIZE),
          pack("<i", 0x6d+((count+1)&~1)*ROW_SIZE))

    refs={}
    cases=[]
    for category,kind,index,slug in entries:
        label=f"image_{index}"
        refs[label]=append(slug,1)
        cases.append(f"""
            cmp cl,{category}
            jne next_{index}
            cmp dl,{kind}
            jne next_{index}
            lea rax,[rip+{label}]
            mov edx,{len(slug)}
            ret
        next_{index}:
        """)
    leaf = machine(f"""
        {''.join(cases)}
        mov eax,edx
        mov edx,10
        jmp {BASE+0x4C80B47}
    """,refs)
    jump(0x4C80B40,"89d0ba0a000000",leaf)

    platform_cards = [(kind, index) for category, kind, index, _ in entries if category == 2]
    if not platform_cards:
        return
    for site, source, reg, end, setup, signature in (
        (0x4C920DB, "byte ptr [rbp+0x798]", "edx", 0x4C92100, "", "ba16000000"),
        (0x3EA18B0, "byte ptr [r9+1]", "r9d", 0x3EA1903, "", "41b916000000"),
        (0x3EA18CB, "byte ptr [r9+0x227]", "r9d", 0x3EA1951,
         "mov r9,qword ptr [rbp+0x38]", "41b916000000"),
    ):
        cases = "".join(f"""
            cmp {source},{kind}
            jne next_card_{index}
            mov {reg},{index}
            jmp {BASE+end}
        next_card_{index}:
        """ for kind, index in platform_cards)
        leaf = machine(f"""
            {setup}
            {cases}
            mov {reg},22
            jmp {BASE+end}
        """, {}, site)
        jump(site, signature, leaf)
