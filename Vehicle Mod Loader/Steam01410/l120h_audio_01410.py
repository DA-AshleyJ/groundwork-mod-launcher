"""0.1.4.10 private L120H, 50G and Scania paths via the native per-machine mixer.

The world mixer uses per-machine cues. The local player also has a distinct
startup bank which needs its own loader voices to keep WL-19 independent.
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


# Keep the v1 vehicle archive readable by older launchers. The travel
# recording uses the existing empty-travel field only on this machine.
JD_SLOTS = {
    0: ("Engine_low_exterior.wav", b"audio/excavator/rusty/engine-idle-loop.wav"),
    1: ("Engine_load_exterior.wav", b"audio/excavator/rusty/engine-load-loop.wav"),
    2: ("Hydraulic_pressure.wav", b"audio/excavator/hydraulic-loop.wav"),
    3: ("Hydraulic_lift.wav", b"audio/excavator/boom-raise-loop.wav"),
    4: ("Bucket_empty_travel.wav", b"audio/excavator/track-loop.wav"),
    6: ("Hydraulic_relief.wav", b"audio/excavator/cylinder-relief-loop.wav"),
}


# TT-64 has two separately controlled drive voices using the same stock file.
# Give them different takes. Leave reverse and hydraulic cues alone.
SCANIA_SLOTS = {
    7: ("Engine_low_exterior.wav", b"audio/trucks/truck-heavy-diesel/engine-idle-loop.wav"),
    8: ("Engine_load_exterior.wav", b"audio/trucks/truck-heavy-diesel/engine-driving-loop.wav"),
    9: ("Engine_accel_exterior.wav", b"audio/trucks/truck-heavy-diesel/engine-driving-loop.wav"),
}


def scania_recordings(package):
    """Validated, cache-hashed PCM sidecar for the selected tractor only."""
    import io
    import wave
    if not package or not any(name.endswith("_interior.wav") for name in package.audio):
        return None
    clips = []
    for view in ("exterior", "interior"):
        for cue in ("low", "load", "accel"):
            name = f"Engine_{cue}_{view}.wav"
            if name not in package.audio:
                raise ValueError(f"Missing Scania engine recording {name}")
            with wave.open(io.BytesIO(package.audio[name])) as audio:
                if (audio.getframerate(), audio.getsampwidth(), audio.getnchannels()) != (48000, 2, 1):
                    raise ValueError(f"Expected 48 kHz mono PCM16 for {name}")
                data = audio.readframes(audio.getnframes())
                if len(data) < 96000 or len(data) != audio.getnframes() * 2:
                    raise ValueError(f"Incomplete loop in {name}")
                clips.append(data)
    return b"GWSV8PCM" + pack("<6I", *(len(c)//2 for c in clips)) + b"".join(clips)


def private_key(cue, stock, model="l120h"):
    stem = f"audio/gws-{model}/cue-{cue}".encode("ascii")
    return stem.ljust(len(stock) - 4, b"-") + b".wav"


def for_model(package):
    """Read only native looping cues defined for this exact model."""
    if package and package.mod_id == "johndeere50g":
        model, slots = "jd50g", JD_SLOTS
    elif package and package.mod_id == "scania-xt-6x4":
        model, slots = "scania", SCANIA_SLOTS
    elif package and package.mod_id == "volvo-l120h":
        model, slots = "l120h", SLOTS
    else:
        return {}
    result = {}
    for cue, (filename, stock) in slots.items():
        data = package.audio.get(filename)
        if data is not None:
            if not 0 < len(data) <= MAX_AUDIO:
                raise ValueError(f"Invalid audio size for {filename}")
            _wave_clip(data, filename)
            result[cue] = (private_key(cue, stock, model), stock, data)
    if sum(len(clip) for _, _, clip in result.values()) > MAX_TOTAL_AUDIO:
        raise ValueError(f"{model} audio exceeds the package audio limit")
    return result


def validate_stock(read, base, *, jd50g=False, scania=False):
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
    if jd50g and read(CUE_LIST - 11, 6) != bytes(JD_SLOTS):
        raise ValueError("Unexpected 0.1.4.10 50G cue list")
    if scania and read(CUE_LIST - 18, 5) != bytes((2, 7, 8, 9, 10)):
        raise ValueError("Unexpected 0.1.4.10 TT-64 cue list")
    profiles = {kind: SLOTS for kind in KINDS}
    if jd50g:
        profiles[13] = JD_SLOTS
    if scania:
        profiles[18] = SCANIA_SLOTS
    for kind, slots in profiles.items():
        row = COUNT_TABLE + unpack("<i", read(COUNT_TABLE + kind * 4, 4))[0]
        ptr = PATH_TABLE + unpack("<i", read(PATH_TABLE + kind * 4, 4))[0]
        for slot, (_, key) in slots.items():
            size = unpack("<Q", read(row + slot * 8, 8))[0]
            address = unpack("<Q", read(ptr + slot * 8, 8))[0]
            if size != len(key) or read(address - base, size) != key:
                raise ValueError("Unexpected 0.1.4.10 stock audio profile")


def install(read, base, embed, thunk, patch, rel, match_numbered, clips, jd50g=None, scania=None):
    if not (clips or jd50g or scania):
        return None
    validate_stock(read, base, jd50g=bool(jd50g), scania=bool(scania))
    refs, choices, results = {}, [], []
    for model, slots, recordings, suffix, kinds in (
        ("l120h", SLOTS, clips, b"-volvo-l120h", KINDS),
        ("jd50g", JD_SLOTS, jd50g, b"-johndeere50g", (13,)),
        ("scania", SCANIA_SLOTS, scania, b"-scania-xt-6x4", (18,)),
    ):
        if not recordings:
            continue
        for kind in kinds:
            choices.append(f"cmp edx,{kind}\nje select_{model}")
        results.append(f"select_{model}:")
        results.append(match_numbered("r8", 8, 0x10, b"runtime-spawn-", suffix, model+"_digits", "stock"))
        for cue, (alias, stock, _) in sorted(recordings.items()):
            if cue not in slots or alias != private_key(cue, stock, model) or stock != slots[cue][1]:
                raise ValueError(f"Unsupported {model} audio route")
            key = f"{model}_cue_{cue}"
            refs[key] = embed(alias, 1)
            results.append(f"cmp ecx,{cue}\njne next_{key}\nlea rax,[rip+{key}]\nmov edx,{len(alias)}\nret\nnext_{key}:")
        results.append("jmp stock")
    choose = "\n".join(choices)
    route = "\n".join(results)
    target = thunk(f"""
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
        {choose}
    stock:
        jmp {base+NATIVE_LOOKUP:#x}
        {route}
    """, refs=refs)
    patch(WORLD_LOOKUP, rel(b"\xe8", WORLD_LOOKUP, NATIVE_LOOKUP),
          rel(b"\xe8", WORLD_LOOKUP, target))
    if clips:
        install_local_loader(read, base, embed, thunk, patch, rel, match_numbered, clips, refs)
    return target


# The single-player loop bank is created once before any current machine
# identity can be used. Steam 0.1.4.10 preloads kind 15 but omits kind 28.
# Both share the same loader layout. Reserve 28 only inside the local bank.
LOCAL_END = 0x3C0DF47
LOCAL_REQUEST = 0x3C0DA9A
LOCAL_POSITION = 0x487B780
LOCAL_DISPATCH = 0x487B89B


def install_local_loader(read, base, embed, thunk, patch, rel, match_numbered, clips, refs):
    # Fail closed if a later executable starts assigning kind 28 in this bank.
    if (read(0x3C0D94F,42) != bytes.fromhex(
            "48c785e8060000150000000f1005ef3c40060f1185f006000048b8151617191a1b1d1e488985fd060000")
            or read(0xA011650,13) != bytes((0,1,6,9,10,11,13,14,15,16,18,19,20))
            or read(0x3C0D987,4) != bytes.fromhex("4883f815")
            or read(0x487B895,6) != bytes.fromhex("420fb644f804")):
        raise ValueError("Unexpected local machine audio bank layout")

    def hook(site, opcode, body, links=None):
        original = bytes.fromhex(opcode)
        target = thunk(body, refs=links, hook_inside=site)
        patch(site, original, rel(b"\xe9", site, target).ljust(len(original), b"\x90"))

    cues = [cue for cue in (7,2,3,5) if cue in clips]
    # Finish all stock rows normally. After the last kind-15 cue append only
    # supplied clips via the normal allocation, label and voice construction.
    hook(LOCAL_END, "4939f70f8540fbffff", f"""
        cmp r15,rsi
        jne {base+0x3C0DA90:#x}
        cmp byte ptr [rbp+0x797],15
        jne {base+0x3C0D980:#x}
        mov byte ptr [rbp+0x797],28
        lea r15,[rip+extra_cues]
        lea rsi,[r15+{len(cues)}]
        jmp {base+0x3C0DA90:#x}
    """, {"extra_cues":embed(bytes(cues),1)})

    choices, aliases, supplied = [], {}, []
    for cue in cues:
        key = f"l120h_cue_{cue}"
        aliases[key] = refs[key]
        supplied.append(f"cmp byte ptr [rcx+r15*8+5],{cue}\nje identify")
        choices.append(f"""
            cmp ecx,{cue}
            jne next_{cue}
            lea rax,[rip+{key}]
            mov edx,{len(clips[cue][0])}
            jmp {base+PRELOAD_LOOKUP+5:#x}
        next_{cue}:
        """)
    hook(LOCAL_REQUEST, "0fb69597070000", f"""
        movzx edx,byte ptr [rbp+0x797]
        cmp edx,28
        jne {base+PRELOAD_LOOKUP:#x}
        {" ".join(choices)}
        jmp {base+PRELOAD_LOOKUP:#x}
    """, aliases)

    # Use the native WL-19 emitter position for both banks. The original
    # component keeps its kind byte intact throughout the frame.
    hook(LOCAL_POSITION, "430fb644f904", f"""
        movzx eax,byte ptr [r9+r15*8+4]
        cmp eax,28
        jne keep_kind
        mov eax,15
    keep_kind:
        jmp {base+LOCAL_POSITION+6:#x}
    """)

    # RDX is the current machine on this path. AL is compared against the
    # active kind by each of the four native gain branches. Returning 28
    # instead of 15 for the unselected bank lets the game fade that voice out.
    select = match_numbered("rdx", 8, 16, b"runtime-spawn-", b"-volvo-l120h",
                            "loader_digits", "regular")
    comparisons = "\n".join(supplied)
    hook(LOCAL_DISPATCH, "488b8da0070000", f"""
        mov rcx,[rbp+0x7a0]
        movzx eax,byte ptr [rcx+r15*8+4]
        cmp eax,15
        je loader
        cmp eax,28
        jne done
        mov eax,15
    loader:
        cmp byte ptr [rbp+0x8d0],15
        jne done
        {comparisons}
        jmp done
    identify:
        push r10
        push r11
        test rdx,rdx
        jz regular
        cmp rdx,[rbp+0x8e0]
        jne regular
        cmp byte ptr [rdx+0x616],15
        jne regular
        {select}
        mov eax,15
        cmp byte ptr [rcx+r15*8+4],28
        je restore
        mov eax,28
        jmp restore
    regular:
        movzx eax,byte ptr [rcx+r15*8+4]
    restore:
        pop r11
        pop r10
    done:
        jmp {base+LOCAL_DISPATCH+7:#x}
    """)
