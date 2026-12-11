"""0.1.4.10 private L120H paths via the native per-machine mixer.

The stock cue selector only receives machine *kind*.  Its preload caller must
stay unchanged: WL-19 and L120H reuse the same stock row.  The in-world caller
still has the world and machine index and keys its voice cache by index/cue.
Only that call gets the authored path for a matching L120H record.
"""

from struct import pack, unpack

from vehicle_package import MAX_AUDIO, MAX_TOTAL_AUDIO, _wave_clip


WORLD_LOOKUP = 0x48AC2B8
NATIVE_LOOKUP = 0x48A0A60
PRELOAD_LOOKUP = 0x3C0DAA1
CUE_LIST = 0xA023F2C
COUNT_TABLE = 0xA236E10
PATH_TABLE = 0xA236E88
KINDS = (15, 28)
SLOTS = {
    2: ("Hydraulic_pressure.wav", b"audio/excavator/hydraulic-loop.wav"),
    3: ("Hydraulic_lift.wav", b"audio/excavator/boom-raise-loop.wav"),
    5: ("Engine_load_exterior.wav", b"audio/vehicles/wheelloader/engine-driving-loop.wav"),
    7: ("Engine_low_exterior.wav", b"audio/vehicles/wheelloader/engine-idle-loop.wav"),
}


def private_key(cue, stock):
    stem = f"audio/gws-l120h/cue-{cue}".encode("ascii")
    return stem.ljust(len(stock) - 4, b"-") + b".wav"


def for_model(package):
    """Return only the four native looping cues, never remap stock audio."""
    if not package or package.mod_id != "volvo-l120h":
        return {}
    result = {}
    for cue, (filename, stock) in SLOTS.items():
        data = package.audio.get(filename)
        if data is not None:
            if not 0 < len(data) <= MAX_AUDIO:
                raise ValueError(f"Invalid audio size for {filename}")
            _wave_clip(data, filename)
            result[cue] = (private_key(cue, stock), stock, data)
    if sum(len(clip) for _, _, clip in result.values()) > MAX_TOTAL_AUDIO:
        raise ValueError("L120H audio exceeds the package audio limit")
    return result


def validate_stock(read, base):
    """Prove the known caller, deployed cue list and actual stock key bytes."""
    # The mixer gets R13 (machine index) earlier from its bounded world scan.
    before = bytes.fromhex("488b85f8050000488b90582e00004939d50f83461a0000"
                           "488b80502e00004969cd20060000440fb6b40816060000")
    if read(0x48AC0D3, len(before)) != before:
        raise ValueError("Unexpected 0.1.4.10 mixer machine lookup")
    for site in (WORLD_LOOKUP, PRELOAD_LOOKUP):
        if read(site, 5) != b"\xe8" + pack("<i", NATIVE_LOOKUP - site - 5):
            raise ValueError("Unexpected 0.1.4.10 audio selector call")
    if read(CUE_LIST, 4) != bytes((7, 2, 3, 5)):
        raise ValueError("Unexpected 0.1.4.10 L120H cue list")
    for kind in KINDS:
        row = COUNT_TABLE + unpack("<i", read(COUNT_TABLE + kind * 4, 4))[0]
        ptr = PATH_TABLE + unpack("<i", read(PATH_TABLE + kind * 4, 4))[0]
        for slot, (_, key) in SLOTS.items():
            size = unpack("<Q", read(row + slot * 8, 8))[0]
            address = unpack("<Q", read(ptr + slot * 8, 8))[0]
            if size != len(key) or read(address - base, size) != key:
                raise ValueError("Unexpected 0.1.4.10 stock audio profile")


def install(read, base, embed, thunk, patch, rel, match_numbered, clips):
    if not clips:
        return None
    validate_stock(read, base)
    refs = {}
    choices, results = [], []
    for cue, (alias, stock, _) in sorted(clips.items()):
        if cue not in SLOTS or alias != private_key(cue, stock) or stock != SLOTS[cue][1]:
            raise ValueError("Unsupported L120H audio route")
        key = f"l120h_cue_{cue}"
        refs[key] = embed(alias, 1)
        choices.append(f"cmp ecx,{cue}\nje result_{cue}")
        results.append(f"result_{cue}: lea rax,[rip+{key}]\nmov edx,{len(alias)}\nret")
    choose = "\n".join(choices)
    route = "\n".join(results)
    target = thunk(f"""
        cmp edx,15
        je l120h_possible
        cmp edx,28
        jne stock
    l120h_possible:
        mov r9,[rbp+0x5f8]
        test r9,r9
        jz stock
        cmp r13,[r9+0x2e58]
        jae stock
        mov r8,[r9+0x2e50]
        test r8,r8
        jz stock
        imul r9,r13,0x620
        add r8,r9
        cmp dl,[r8+0x616]
        jne stock
        {match_numbered('r8', 8, 0x10, b'runtime-spawn-', b'-volvo-l120h', 'l120h_digits', 'stock')}
        {choose}
    stock:
        jmp {base+NATIVE_LOOKUP:#x}
        {route}
    """, refs=refs)
    patch(WORLD_LOOKUP, rel(b"\xe8", WORLD_LOOKUP, NATIVE_LOOKUP),
          rel(b"\xe8", WORLD_LOOKUP, target))
    return target
