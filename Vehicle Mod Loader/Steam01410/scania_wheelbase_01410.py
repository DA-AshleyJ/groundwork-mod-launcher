"""Steering wheelbase and transport footprint for a numbered Scania XT."""
from struct import pack
from scania_axle_physics_01410 import AXLES


WHEELBASE = AXLES[0] - (AXLES[1] + AXLES[2]) / 2
SPAN = AXLES[0] - AXLES[2]
MIDPOINT = (AXLES[0] + AXLES[2]) / 2
SITES = (
    (0x784D7FC, "f3440f1018", "movss xmm11,[rax]", "mov r9,rdi",
     "cmp byte ptr [rdi+0x606],0\njne restore"),
    (0x791A45A, "f3440f101c08", "movss xmm11,[rax+rcx]", "mov r9,r8", ""),
)


def install(base, thunk, patch, rel, literal, match_numbered, *, wheel_half_track=1.062):
    entries = {}
    for site, signature, native_load, record, guard in SITES:
        # The steering model pivots at the tandem average. Loading onto a
        # trailer instead samples the entire tyre envelope. Wait for its
        # final track lookup and replace all four values together.
        values = [(11,WHEELBASE)] if site == 0x784D7FC else [
            (6,SPAN), (10,MIDPOINT), (9,2*wheel_half_track), (11,wheel_half_track)]
        loads = "\n".join(f"movss xmm{index},[rip+fitted{index}]" for index,_ in values)
        data = "\n".join(literal(f"fitted{index}",pack("<f",value)) for index,value in values)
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
            {loads}
        restore:
            mov rax,[rsp]
            mov r9,[rsp+8]
            mov r10,[rsp+16]
            mov r11,[rsp+24]
            add rsp,32
            popfq
            ret
            {data}
        """
        # pushfq (8 bytes), then sub rsp,32. Both are unwindable allocations.
        addr = thunk(source,unwind=bytes.fromhex("0105020005320102"))
        expected = bytes.fromhex(signature)
        patch(site,expected,rel(b"\xe8",site,addr).ljust(len(expected),b"\x90"))
        entries[f"scania-wheelbase-{site:x}"] = addr
    return entries
