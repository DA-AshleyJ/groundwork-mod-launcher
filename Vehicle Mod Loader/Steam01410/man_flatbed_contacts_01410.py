"""Bind shared flatbed geometry to the native surface and solid contact paths."""
from struct import pack
from keystone import Ks, KS_ARCH_X86, KS_MODE_64

QUERY = 0x791AF10
QUERY_BYTES = bytes.fromhex("41574156565753")
SOLIDS = 0x7918BB0
SOLIDS_BYTES = bytes.fromhex("55415741564155")


def append_contacts(image, pe, dll, content, origin, *, man=True, uk_tipper=False, track=0, chain=False):
    exports = {s.name:s.address for s in dll.DIRECTORY_ENTRY_EXPORT.symbols}
    assembler = Ks(KS_ARCH_X86, KS_MODE_64)
    wrappers = []
    def append(code, unwind):
        address = origin + len(content)
        data = bytearray(assembler.asm(code, address)[0])
        if "0x11223344" in code:
            offset = data.index(pack("<I",0x11223344))
            data[offset:offset+4] = pack("<i",track-(address+offset+4))
        content.extend(data)
        content.extend(bytes(-len(content) % 4))
        metadata = origin + len(content)
        content.extend(bytes.fromhex(unwind))
        wrappers.append((address, address + len(data), metadata))
        return address
    original_query = append(f"""
        .byte {','.join(map(str,QUERY_BYTES))}
        jmp {QUERY + len(QUERY_BYTES)}
    """, "0107050007300670056004e002f00000")
    profiles = [prefix for prefix, selected in ((b"ManFlatbed", man), (b"UkTipper", uk_tipper))
                if selected]
    pose = "lea r8,[rip+0x11223344]" if track else "xor r8d,r8d"
    surface_select = "\n".join(f"""
        mov rcx,[rsp+0x38]
        movss xmm1,[rsp+0x28]
        movss xmm2,[rsp+0x2c]
        lea r9,[rsp+0x30]
        {pose if prefix==b"ManFlatbed" else ""}
        mov [rsp+0x20],r8
        call {origin + exports[prefix + b'Surface']}
        cmp eax,-1
        jne authored
    """ for prefix in profiles)
    solid_select = "\n".join(f"""
        mov rcx,[rsp+0x28]
        mov rdx,[rsp+0x20]
        {pose if prefix==b"ManFlatbed" else ""}
        call {origin + exports[prefix + b'Solids']}
        test eax,eax
        jnz done_solids
    """ for prefix in profiles)
    if chain:
        from struct import unpack_from
        def upstream(site):
            data=pe.get_data(site,7)
            target=site+5+unpack_from("<i",data,1)[0]
            section=pe.get_section_by_rva(target)
            if data[0]!=233 or not section or section.Name.rstrip(bytes(1))!=b".ukcargo":
                raise ValueError("Missing fleet contact adapter")
            return target
        original_query=upstream(QUERY)
    query = append(f"""
        sub rsp,0x58
        mov [rsp+0x38],rcx
        movss [rsp+0x28],xmm1
        movss [rsp+0x2c],xmm2
        {surface_select}
        mov rcx,[rsp+0x38]
        movss xmm1,[rsp+0x28]
        movss xmm2,[rsp+0x2c]
        call {original_query}
        jmp done
    authored:
        movss xmm0,[rsp+0x30]
    done:
        add rsp,0x58
        ret
    """, "0104010004a20000")
    original_solids = append(f"""
        .byte {','.join(map(str,SOLIDS_BYTES))}
        jmp {SOLIDS + len(SOLIDS_BYTES)}
    """, "0107040007d005e003f00150")
    if chain:
        original_solids=upstream(SOLIDS)
    solids = append(f"""
        sub rsp,0x38
        mov [rsp+0x20],rcx
        mov [rsp+0x28],rdx
        call {original_solids}
        {solid_select}
    done_solids:
        mov rax,[rsp+0x20]
        add rsp,0x38
        ret
    """, "0104010004620000")
    for site, expected, target in ((QUERY,QUERY_BYTES,query),(SOLIDS,SOLIDS_BYTES,solids)):
        at = pe.get_offset_from_rva(site)
        if not chain and image[at:at+len(expected)] != expected:
            raise ValueError(f"Unexpected native flatbed contact entry at {site:#x}")
        image[at:at+len(expected)] = (b"\xe9"+pack("<i",target-site-5)).ljust(len(expected),b"\x90")
    return wrappers
