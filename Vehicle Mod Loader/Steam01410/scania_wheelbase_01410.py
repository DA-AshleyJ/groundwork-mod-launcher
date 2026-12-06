"""Per-instance wheelbase at two measured Steam 0.1.4.10 lookups."""
from struct import pack


WHEELBASE = 3.825
SITES = (
    (0x784D7FC, "f3440f1018", "movss xmm11,[rax]", "mov r9,rdi", "xmm11",
     "cmp byte ptr [rdi+0x606],0\njne restore"),
    (0x791A427, "f30f103408", "movss xmm6,[rax+rcx]", "mov r9,r8", "xmm6", ""),
)


def install(base, thunk, patch, rel, literal, match_numbered):
    entries = {}
    for site, signature, native_load, record, result, guard in SITES:
        # This is an inserted call at a scalar load. Save flags and all scratch
        # registers; surrounding code retains its native indices and pointers.
        matcher = match_numbered("r9",8,0x10,b"runtime-spawn-",b"-scania-xt-6x4",
                                 "serial","restore")
        source = f"""
            pushfq
            sub rsp,32
            mov [rsp],rax
            mov [rsp+8],r9
            mov [rsp+16],r10
            mov [rsp+24],r11
            {native_load}
            {guard}
            {record}
            cmp byte ptr [r9+0x616],18
            jne restore
            {matcher}
            movss {result},[rip+scania]
        restore:
            mov rax,[rsp]
            mov r9,[rsp+8]
            mov r10,[rsp+16]
            mov r11,[rsp+24]
            add rsp,32
            popfq
            ret
            {literal("scania",pack("<f",WHEELBASE))}
        """
        # pushfq (8 bytes), then sub rsp,32. Both are unwindable allocations.
        addr = thunk(source,unwind=bytes.fromhex("0105020005320102"))
        expected = bytes.fromhex(signature)
        patch(site,expected,rel(b"\xe8",site,addr).ljust(len(expected),b"\x90"))
        entries[f"scania-wheelbase-{site:x}"] = addr
    return entries
