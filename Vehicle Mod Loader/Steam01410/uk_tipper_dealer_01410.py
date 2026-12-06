"""Distinct UK Aggregate Tipper dealer routes for Steam 0.1.4.10."""
from struct import pack, pack_into

BASE = 0x140000000
UK_KIND = 0xFE
UK_TOKEN = 0x81
UK_TITLE = b"UK Aggregate Tipper"
UK_DESCRIPTION = b"Bulk aggregate trailer"
UK_SLUG = b"aggregate-tipper"
UK_PREFIX = b"runtime-" + UK_SLUG + b"-"
STOCK_CATEGORY = 2
STOCK_TRAILER_KIND = 1
STOCK_ROW = 22

def identity(record, compare):
    return f"""
        movzx r11d,byte ptr [{record}+0x230]
        inc r11b
        cmp r11b,{STOCK_CATEGORY}
        jne trailer_done
        mov rax,qword ptr [{record}+0x48]
        test rax,rax
        jz trailer_done
        cmp qword ptr [{record}+0x50],{len(UK_PREFIX)+1}
        jb trailer_done
        cmp qword ptr [{record}+0x50],{len(UK_PREFIX)+20}
        ja trailer_done
        {compare('rax',UK_PREFIX,'trailer_done')}
        mov r11d,dword ptr [{record}+0x50]
        sub r11d,{len(UK_PREFIX)}
        add rax,{len(UK_PREFIX)}
    next_digit:
        cmp byte ptr [rax],48
        jb ordinary_trailer
        cmp byte ptr [rax],57
        ja ordinary_trailer
        inc rax
        dec r11d
        jnz next_digit
        mov r11d,{(UK_KIND<<8)|STOCK_CATEGORY}
        jmp trailer_done
    ordinary_trailer:
        mov r11d,{STOCK_CATEGORY}
    trailer_done:
    """

def install_uk_tipper(read, write, append, machine, jump, compare, detail_row):
    for site, original, category, choice, order, before in (
        (0x4C7941F,"888ff0110000","byte ptr [rbp+0x19d6]","byte ptr [rbp+0x19d7]","rdi","cl"),
        (0x4C79EB0,"8881f0110000","r12b","bl","rcx","al"),
    ):
        route = machine(f"""
            cmp {category},2
            jne stock
            cmp {choice},{UK_KIND}
            jne stock
            mov byte ptr [{order}+0x11f0],{UK_TOKEN}
            jmp {BASE+site+6}
        stock:
            mov byte ptr [{order}+0x11f0],{before}
            jmp {BASE+site+6}
        """,{},site)
        jump(site,original,route)

    pending = machine(f"""
        cmp r8b,2
        jne stock
        cmp r9b,{UK_KIND}
        jne stock
        mov r8d,{UK_TOKEN}
        lea r9,[rdx+0x2880]
        add rdx,0x29f0
        jmp {BASE+0x7913C10}
    stock:
        sub rsp,0x58
        cmp r8b,4
        jmp {BASE+0x4BC4C08}
    """,{})
    jump(0x4BC4C00,"4883ec584180f804",pending)

    # Only the identity allocator receives the custom token. Native physics and
    # visual construction continue to receive a normal platform trailer kind.
    delivery = machine(f"""
        cmp bl,{UK_TOKEN}
        jne stock
        mov ebx,{STOCK_TRAILER_KIND}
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
    pointers=bytearray(pointer_prefix.ljust((UK_TOKEN+1)*8,b"\0"))
    sizes=bytearray(size_prefix.ljust((UK_TOKEN+1)*8,b"\0"))
    pack_into("<Q",pointers,UK_TOKEN*8,BASE+append(UK_SLUG,1))
    pack_into("<Q",sizes,UK_TOKEN*8,len(UK_SLUG))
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

    lookup=machine(f"""
        cmp cl,2
        jne stock
        cmp dl,{UK_KIND}
        jne stock
        lea rax,[rip+detail_row]
        ret
    stock:
        cmp cl,0x15
        ja {BASE+0x4C80E0C}
        jmp {BASE+0x4C80DE5}
    """,{"detail_row":detail_row})
    jump(0x4C80DE0,"80f9157727",lookup)

    resolve=machine(f"""
        lea r10,[rax+rcx]
        {identity('r10',compare)}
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
        {identity('rcx',compare)}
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
    return tuple(pointer_table+i*8 for i in (*range(4),UK_TOKEN))
