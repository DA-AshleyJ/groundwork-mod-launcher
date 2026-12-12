"""Separate EWR130E voices without replacing any EX-25 cues."""
from l120h_audio_01410 import (SLOTS, EWR_BANK,
    COUNT_TABLE, PATH_TABLE, private_key, validate_stock)
from struct import unpack
from vehicle_package import _wave_clip

TRAVEL = b"audio/excavator/track-loop.wav"
TYRES = private_key(4, TRAVEL, "ewr")
SOURCES = {
    0: b"audio/excavator/idle-loop.wav",
    1: b"audio/vehicles/dz-51/engine-load-loop.wav",
    4: TRAVEL,
}

# Let the EC950 and EC530 voice hooks return to us. Keep the independently
# installed loader and lorry dispatchers in front of the native lookup.
SITE = 0x48ac1aa
ORIGINAL = bytes.fromhex("48898d50060000")
RESUME = SITE + len(ORIGINAL)
GAIN_SITE = 0x487bea5
GAIN_ORIGINAL = bytes.fromhex("0f29ad00070000")
GAIN_RESUME = GAIN_SITE + len(GAIN_ORIGINAL)


def install(read, base, embed, thunk, patch, rel, aliases, payloads, clip, ready, match_numbered):
    """Use a dealer-specific voice bank while sharing the native excavator hydraulics."""
    validate_stock(read, base)
    _wave_clip(clip, "Bucket_empty_travel.wav")
    lengths = COUNT_TABLE + unpack("<i",read(COUNT_TABLE,4))[0]
    strings = PATH_TABLE + unpack("<i",read(PATH_TABLE,4))[0]
    for cue, key in SOURCES.items():
        n = unpack("<Q",read(lengths + cue*8,8))[0]
        ptr = unpack("<Q",read(strings + cue*8,8))[0]
        if n != len(key) or read(ptr-base,n) != key:
            raise ValueError("Unexpected EX-25 mixer profile")
    if TYRES in aliases or TYRES in payloads or len(TYRES)!=len(TRAVEL):
        raise ValueError("Invalid tyre cue key")
    aliases[TYRES] = TRAVEL
    payloads[TYRES] = clip
    # An EWR seen from another vehicle or with an unavailable output device
    # keeps wheeled engine cues. Only the selected, ready EWR yields those
    # two voices to its cab/exterior recordings.
    identify = match_numbered("rdx", 8, 16, b"runtime-spawn-", b"-volvo-ewr130e",
                              "ewr_digits", "keep")
    if read(0xA023F21,6)!=bytes([0,1,2,3,4,6]):
        raise ValueError("Unexpected native excavator audio order")
    world = thunk(f"""
        test r14d,r14d
        jne done
        push rdx
        push r10
        push r11
        push rax
        lea rdx,[rip+playing]
        cmp dword ptr [rdx],1
        jne keep
        mov rdx,[rbp+0x5f8]
        test rdx,rdx
        jz keep
        cmp r13,[rdx+0x3178]
        jne keep
        cmp r13,[rdx+0x2e58]
        jae keep
        mov rdx,[rdx+0x2e50]
        test rdx,rdx
        jz keep
        imul rax,r13,0x620
        add rdx,rax
        cmp byte ptr [rdx+0x616],0
        jne keep
        {identify}
        mov rax,[rsp]
        cmp word ptr [rax],0x0100
        jne keep
        add qword ptr [rsp],2
    keep:
        pop rax
        pop r11
        pop r10
        pop rdx
    done:
        mov [rbp+0x650],rcx
        jmp {base+RESUME:#x}
    """,hook_inside=SITE,refs={"playing":ready})
    gain = thunk(f"""
        cmp byte ptr [rbp+0x8d0],0
        jne done
        push rdx
        lea rdx,[rip+playing]
        cmp dword ptr [rdx],1
        jne keep
        mov rdx,[rbp+0x7a0]
        cmp byte ptr [rdx+r15*8+4],{EWR_BANK}
        jne keep
        cmp byte ptr [rdx+r15*8+5],1
        ja keep
        xorps xmm3,xmm3
    keep:
        pop rdx
    done:
        xorps xmm0,xmm0
        ucomiss xmm0,dword ptr [rbp+0x6e0]
        movaps [rbp+0x700],xmm5
        jmp {base+GAIN_RESUME:#x}
    """,hook_inside=GAIN_SITE,refs={"playing":ready})
    for at, original, dest in ((SITE, ORIGINAL, world),(GAIN_SITE, GAIN_ORIGINAL, gain)):
        patch(at, original, rel(bytes([0xe9]),at,dest).ljust(len(original),bytes([0x90])))
    return {0: SLOTS[7][1], 1: SLOTS[5][1], 4: TYRES}
