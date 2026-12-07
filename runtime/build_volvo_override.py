"""Build a local, executable-hash-locked Volvo model override for a test copy."""
from pathlib import Path
import hashlib
import struct
import sys
import json
import re
import wave

sys.path.insert(0, str(Path(__file__).parent.parent / "modtools"))
import pefile
from keystone import Ks, KS_ARCH_X86, KS_MODE_64
from runtime.steam_01410_layout import GAME_SHA256 as STEAM_01410, matches_stock_or_isolated

EXPECTED = "2651a16bac519ed5c8d9838aec82a4d8dc225f092bdadbe17349aa9702e9975d"
STEAM_0148 = "c16d7b048c2492c731de1aa2f9dfa5c05ec05dbfb58a4da1aab1987f1b050d7c"
READ_RVA = 0x6469860
ASYNC_CALL_RVA = 0x3143502
PACKAGE_DECODE_RVA = 0x646b350
PACKAGE_LOOKUP_RVA = 0x646AE10
ASYNC_MAIN_LOOKUP_RVA = 0x58F275B
LOOKUP_MARKER = bytes.fromhex("0f 1f 80 12 34 56 78")
PROLOGUE = bytes.fromhex("55 41 57 41 56")
MODEL_KEYS = ("models/volvo-l120h.glb", "models/wl-19.glb", "models/lw170.glb",
              "models/wl-19.bc7.glb", "models/lw170.bc7.glb")
ADDITIVE_MODEL_KEY = "models/l120h.glb"
STEAM_0148_INDEX_CALLS = (0x58F65F5, 0x58F66EB, 0x646E540, 0x646E7BC, 0x646FF78)
LOCAL_PATH = r"assets\volvo-assets.pak"
PACK_MAGIC = b"VOLVO001"
PRIVATE_LOADER_PATHS = {
    "audio/volvo-w19/hydraulic-loop.wav": (0xA19CC48, 0x149F8BE26, "audio/excavator/hydraulic-loop.wav"),
    "audio/volvo-w19/boom-raise-loop.wav": (0xA19CC50, 0x149F8BE48, "audio/excavator/boom-raise-loop.wav"),
    "audio/volvo-w19/cylinder-relief-loop.wav": (0xA19CC68, 0x149F8BE94, "audio/excavator/cylinder-relief-loop.wav"),
}
BUILD_LAYOUTS = {
    EXPECTED: (READ_RVA, ASYNC_CALL_RVA, PACKAGE_DECODE_RVA, PACKAGE_LOOKUP_RVA,
               ASYNC_MAIN_LOOKUP_RVA, 0x93dffc0, PRIVATE_LOADER_PATHS),
    STEAM_0148: (
        0x646e3f0, 0x3143ba2, 0x646fee0, 0x646f9a0, 0x58f66eb, 0x93f7900,
        {
            "audio/volvo-w19/hydraulic-loop.wav": (0xa1b3b18, 0x149fa30c6, "audio/excavator/hydraulic-loop.wav"),
            "audio/volvo-w19/boom-raise-loop.wav": (0xa1b3b20, 0x149fa30e8, "audio/excavator/boom-raise-loop.wav"),
            "audio/volvo-w19/cylinder-relief-loop.wav": (0xa1b3b38, 0x149fa3134, "audio/excavator/cylinder-relief-loop.wav"),
        },
    ),
}
# The model-reader ABI and its five package index calls are shared by these
# two verified Steam releases. Audio profile references are still 0.1.4.8-only.
BUILD_LAYOUTS[STEAM_01410] = (0x64d1a00, 0x3154d62, 0x64d34f0, 0x64d2fb0,
                              0x5945e5b, 0x9474850, {})
ADDITIVE_INDEX_CALLS = {
    STEAM_0148: STEAM_0148_INDEX_CALLS,
    STEAM_01410: (0x5945d65, 0x5945e5b, 0x64d1b50, 0x64d1dcc, 0x64d3588),
}
LOADER_AUDIO = {
    "audio/vehicles/wheelloader/engine-idle-loop.wav": ("idle.wav", "Engine_low_exterior.wav"),
    "audio/vehicles/wheelloader/engine-driving-loop.wav": ("drive.wav", "Engine_load_exterior.wav"),
    "audio/vehicles/wheelloader/engine-acceleration.wav": ("acceleration.wav", "Engine_accel_exterior.wav"),
    "audio/vehicles/wheelloader/engine-start.wav": ("start.wav", "Engine_start_exterior.wav"),
    "audio/vehicles/wheelloader/work/bucket-ground-impact.wav": ("bucket-impact.wav", "Bucket_entry.wav"),
    "audio/vehicles/wheelloader/work/bucket-scrape-loop-1.wav": ("scrape-1.wav", "Bucket_scrape_1.wav"),
    "audio/vehicles/wheelloader/work/bucket-scrape-loop-2.wav": ("scrape-2.wav", "Bucket_scrape_2.wav"),
    "audio/vehicles/wheelloader/work/bucket-scrape-loop-3.wav": ("scrape-3.wav", "Bucket_scrape_3.wav"),
    "audio/vehicles/wheelloader/work/material-empty-bed.wav": ("empty-bed.wav", "Bucket_empty_travel.wav"),
    "audio/vehicles/wheelloader/work/material-loaded-bed.wav": ("loaded-bed.wav", "Bucket_loaded_travel.wav"),
    "audio/volvo-w19/hydraulic-loop.wav": ("hydraulic.wav", "Hydraulic_pressure.wav"),
    "audio/volvo-w19/boom-raise-loop.wav": ("boom-raise.wav", "Hydraulic_lift.wav"),
    "audio/volvo-w19/cylinder-relief-loop.wav": ("cylinder-relief.wav", "Hydraulic_relief.wav"),
}
REQUIRED_LOADER_AUDIO = {"idle.wav", "drive.wav", "acceleration.wav", "bucket-impact.wav"}
STOCK_COMPARE = (
    "models/pu-44.glb", "models/old-pickup.glb",
    "models/dz-05.glb", "models/small-dozer.glb", "models/cat980c.glb",
)
PROBE_FLAGS = (
    "EXT_meshopt_compression", "KHR_draco_mesh_compression", "MSFT_texture_dds",
    "KHR_texture_basisu", "image/ktx2", "image/png", "image/jpeg",
    "KHR_lights_punctual", '"animations"', '"extras"', "body_geometry",
    "collision", "physics", "steering_wheel", '"skins"',
)

def make_pack(model_path, pack_path):
    model = model_path.read_bytes()
    if not 20 <= len(model) <= 0x08000000:
        raise ValueError("Unexpected model size")
    if struct.unpack_from("<4sII",model) != (b"glTF",2,len(model)):
        raise ValueError("Invalid glTF 2.0 binary header")
    with pack_path.open("xb") as file:
        file.write(struct.pack("<8sII",PACK_MAGIC,16,len(model)))
        file.write(model)
    print("Created", pack_path, hashlib.sha256(pack_path.read_bytes()).hexdigest())

def aligned(n, alignment):
    return (n + alignment - 1) // alignment * alignment

def make_audio_pack(audio_path, destination):
    clips = {}
    for filename, source in LOADER_AUDIO.values():
        source_path = audio_path / source
        if filename not in REQUIRED_LOADER_AUDIO and not source_path.is_file():
            continue
        with wave.open(str(source_path), "rb") as wav:
            if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (1, 2, 48000):
                raise ValueError(f"Expected 48 kHz mono PCM16: {source_path}")
            if wav.getnframes() == 0:
                raise ValueError(f"Empty audio clip: {source_path}")
        clip = source_path.read_bytes()
        if struct.unpack_from("<4sI4s", clip) != (b"RIFF", len(clip) - 8, b"WAVE"):
            raise ValueError(f"Invalid RIFF header: {source_path}")
        clips[filename] = struct.pack("<8sII", PACK_MAGIC, 16, len(clip)) + clip
    destination.mkdir()
    for filename, clip in clips.items():
        (destination / filename).write_bytes(clip)

def build(input_path, output_path, render_only=False, probe=False, validate_only=False, clone=False, json_probe=False, measure=None, audio=False, *, additive=False, model_sidecars=None):
    data = bytearray(input_path.read_bytes())
    source_sha = hashlib.sha256(data).hexdigest()
    pe = pefile.PE(data=data, fast_load=True)
    if source_sha not in BUILD_LAYOUTS and matches_stock_or_isolated(data, pe):
        source_sha = STEAM_01410
    layout = BUILD_LAYOUTS.get(source_sha)
    if layout is None:
        raise ValueError("Unsupported Groundwork executable")
    if audio and source_sha == STEAM_01410:
        raise ValueError("The custom audio routing has yet to be ported to this build.")
    if additive:
        if source_sha not in ADDITIVE_INDEX_CALLS:
            raise ValueError("Additive model testing requires a checked Steam build.")
        if audio or probe or validate_only or clone or json_probe or measure:
            raise ValueError("Additive model testing requires the unmodified stock audio and asset validation.")
    model_keys = (ADDITIVE_MODEL_KEY,) if additive else MODEL_KEYS
    index_aliases = audio or additive
    read_rva, decode_site, decode_rva, lookup_rva, lookup_site, memcpy_rva, private_paths = layout
    pe.parse_data_directories(directories=[1, 5] if audio else [1])
    header = pe.OPTIONAL_HEADER
    directory = header.DATA_DIRECTORY
    base = header.ImageBase
    imports = {i.name.decode("ascii"): i.address for dll in pe.DIRECTORY_ENTRY_IMPORT
               for i in dll.imports if i.name}
    offset = pe.get_offset_from_rva(read_rva)
    if data[offset:offset + 5] != PROLOGUE:
        raise ValueError("Unexpected instructions at the vehicle model reader")

    section = aligned(max(s.VirtualAddress + max(s.Misc_VirtualSize,s.SizeOfRawData)
                          for s in pe.sections), header.SectionAlignment)
    va = base + section
    raw = aligned(len(data), header.FileAlignment)
    assembler = Ks(KS_ARCH_X86, KS_MODE_64)

    def iat(name):
        return f"""
            lea r11, [rip + entry]
            mov r10, {imports[name] - va}
            add r11, r10
            call qword ptr [r11]
        """

    def key_tests(prefix, destination, keys=model_keys, *, path="r8", length="r9"):
        tests = []
        for number, key in enumerate(keys):
            encoded = key.encode("ascii")
            next_test = prefix + str(number + 1)
            tests.append(f"cmp {length}, {len(encoded)}\njne {next_test}")
            for pos in range(0,len(encoded),8):
                block = encoded[pos:pos+8]
                if len(block) == 8:
                    tests.append(f"mov r10, {int.from_bytes(block,'little')};cmp qword ptr [{path}+{pos}], r10;jne {next_test}")
                else:
                    for i,c in enumerate(block):
                        tests.append(f"cmp byte ptr [{path}+{pos+i}], {c};jne {next_test}")
            tests.append(f"jmp {destination}\n{next_test}:")
        return "\n".join(tests)

    model_select = ""
    model_paths = ""
    model_path_bytes = 0
    for index, (key, filename) in enumerate((model_sidecars or {}).items()):
        if key not in model_keys or not re.fullmatch(r"[a-z0-9-]+\.pak", filename):
            raise ValueError("Expected a configured model key and a local asset package name")
        model_select += key_tests(f"mesh_file_test_{index}_", f"select_mesh_file_{index}", (key,)) + "\n"
        model_select += f"jmp after_mesh_file_{index}\nselect_mesh_file_{index}:\n"
        model_select += f"lea rcx, [rip + mesh_file_{index}]\njmp open_file\nafter_mesh_file_{index}:\n"
        path = ("assets\\" + filename).encode("utf-16-le") + bytes(2)
        model_path_bytes += len(path)
        model_paths += f"mesh_file_{index}:\n.byte {','.join(map(str, path))}\n"

    audio_keys = tuple(LOADER_AUDIO) if audio else ()
    audio_select = ""
    audio_labels = ""
    alias_lookup = ""
    alias_labels = ""
    index_alias_lookup = ""
    index_alias_labels = ""
    alias_literals = b""
    stock_literals = ""
    stock_size = 0
    if audio:
        for index, (key, (filename, _)) in enumerate(LOADER_AUDIO.items()):
            audio_select += key_tests(f"audio_test_{index}_", f"audio_path_{index}", (key,)) + "\n"
            audio_labels += f"audio_path_{index}:\nlea rcx, [rip + audio_disk_{index}]\njmp audio_file\n"
            raw_path = "\\".join(("assets", "volvo-audio", filename)).encode("utf-16-le") + bytes(2)
            audio_select_line = ",".join(map(str, raw_path))
            audio_labels += f"audio_disk_{index}:\n.byte {audio_select_line}\n"
    aliases = [(alias, original) for alias, (_, _, original) in private_paths.items()] if audio else []
    if additive:
        aliases.append((ADDITIVE_MODEL_KEY, "models/wl-19.glb"))
    for index, (alias, original) in enumerate(aliases):
        if len(alias) != len(original):
            raise ValueError("Private asset key must match the stock key length")
        alias_lookup += key_tests(f"alias_test_{index}_", f"resolve_alias_{index}", (alias,)) + "\n"
        alias_labels += f"resolve_alias_{index}:\nlea r8, [rip + stock_alias_{index}]\njmp stock_decode\n"
        index_alias_lookup += key_tests(f"index_test_{index}_", f"index_alias_{index}", (alias,),
                                        path="rdx", length="r8") + "\n"
        index_alias_labels += f"index_alias_{index}:\nlea rdx, [rip + stock_alias_{index}]\njmp index_native\n"
        alias_literals += alias.encode("ascii") + b"\0"
        stock_name = original.encode("ascii") + b"\0"
        stock_literals += f"stock_alias_{index}:\n.byte {','.join(map(str, stock_name))}\n"
        stock_size += len(stock_name)

    wave_check = f"""
            jmp loaded
        validate_wave:
            cmp dword ptr [rdx], 0x46464952
            jne free_failed
            sub eax, 8
            cmp dword ptr [rdx+4], eax
            jne free_failed
            cmp dword ptr [rdx+8], 0x45564157
            jne free_failed
            mov ecx, -12
            {iat("GetStdHandle")}
            mov rcx, rax
            mov rdx, [rsp+0x50]
            mov r8d, [rsp+0x58]
            lea r9, [rsp+0x70]
            mov qword ptr [rsp+0x20], 0
            {iat("WriteFile")}
            mov ecx, -12
            {iat("GetStdHandle")}
            mov rcx, rax
            lea rdx, [rip + audio_newline]
            mov r8d, 1
            lea r9, [rsp+0x70]
            mov qword ptr [rsp+0x20], 0
            {iat("WriteFile")}
    """ if audio else ""

    index_adapter = f"""
    index_entry:
        .byte {','.join(map(str, LOOKUP_MARKER))}
        {index_alias_lookup}
        jmp index_native
        {index_alias_labels}
    index_native:
        jmp {base + lookup_rva}
    """ if index_aliases else ""

    def gltf_probe():
        checks = []
        for i, name in enumerate(PROBE_FLAGS):
            b = name.encode("ascii")
            scan = f"probe_scan_{i}"
            miss = f"probe_miss_{i}"
            checks.append(f"lea r11, [r9+20]\nlea r8, [r10-{len(b)}]\n{scan}:\ncmp r11, r8\nja probe_after_{i}")
            for j in range(0,len(b),4):
                piece=b[j:j+4]
                if len(piece)==4:
                    checks.append(f"cmp dword ptr [r11+{j}], {int.from_bytes(piece,'little')};jne {miss}")
                else:
                    for k,c in enumerate(piece):
                        checks.append(f"cmp byte ptr [r11+{j+k}], {c};jne {miss}")
            checks.append(f"or dword ptr [rsp+0x74], {1<<i}\njmp probe_after_{i}\n{miss}:\ninc r11\njmp {scan}\nprobe_after_{i}:")
        return "\n".join(checks)

    trace_json = f"""
        mov qword ptr [rsp+0x30],rax
        lea rdx,[rsp+0x60]
        mov r8d,40
        lea r9,[rsp+0x38]
        mov qword ptr [rsp+0x20],0
        {iat("WriteFile")}
        mov rcx,[rsp+0x30]
        mov rax,[rsp+0x40]
        mov rdx,[rax+8]
        add rdx,20
        mov r8d,[rsp+0x70]
    """ if json_probe else """
        lea rdx,[rsp+0x60]
        mov r8d,40
    """
    trace_positions = ""
    if measure is not None:
        blob=measure.read_bytes()
        idx=blob.index(b"GWGM0001")
        size,json_size,_,key=struct.unpack_from("<QII16s",blob,idx+8)
        if key!=b"models/wl-19.glb":
            raise ValueError("Expected the stock WL-19 header")
        doc=json.loads(blob[idx+40:idx+40+json_size])
        arrays=[]
        for node in doc["nodes"]:
            if node["name"] not in {"p1","p2","h2","h3"}:
                continue
            for part in doc["meshes"][node["mesh"]]["primitives"]:
                accessor=doc["accessors"][part["attributes"]["POSITION"]]
                view=doc["bufferViews"][accessor["bufferView"]]
                if accessor["componentType"]!=5126 or view.get("byteStride",12)!=12:
                    raise ValueError("Unsupported position accessor")
                start=28+json_size+view.get("byteOffset",0)+accessor.get("byteOffset",0)
                count=12*accessor["count"]
                if start+count>size:
                    raise ValueError("Accessor outside authenticated buffer")
                arrays.append((node["name"],start,count))
        manifest=output_path.with_suffix(".positions.json")
        manifest.write_text(json.dumps(arrays,indent=2),encoding="utf8")
        def send(start,count):
            return f"""
                mov rcx,[rsp+0x30]
                mov rax,[rsp+0x40]
                mov rdx,[rax+8]
                add rdx,{start}
                mov r8d,{count}
                lea r9,[rsp+0x38]
                mov qword ptr [rsp+0x20],0
                {iat("WriteFile")}
            """
        trace_positions = "\n".join(send(start,count) for _,start,count in arrays)
    trace = f"""
        mov rax, 0x313030304d475747
        mov [rsp+0x60], rax
        mov rax, [rsp+0x40]
        mov rcx, [rax+16]
        mov [rsp+0x68], rcx
        mov qword ptr [rsp+0x70], 0
        cmp rcx, 20
        jb write_probe
        mov r9, [rax+8]
        cmp dword ptr [r9], 0x46546c67
        jne write_probe
        mov edx, [r9+12]
        cmp edx, 0x400000
        ja write_probe
        lea r10, [rdx+20]
        cmp r10, rcx
        ja write_probe
        mov [rsp+0x70], edx
        add r10,r9
        {"" if json_probe else gltf_probe()}
    write_probe:
        mov rcx, [rsp+0x50]
        movups xmm0, [rcx]
        movups [rsp+0x78], xmm0
        mov ecx, -12
        {iat("GetStdHandle")}
        mov rcx, rax
        {trace_json}
        lea r9, [rsp+0x38]
        mov qword ptr [rsp+0x20], 0
        {iat("WriteFile")}
        {trace_positions}
        jmp keep_stock
    """ if probe else ""

    local_or_clone = f"""
        mov rcx, [rax+16]
        mov [rsp+0x70], rcx
        mov [rsp+0x60], rcx
        {iat("GetProcessHeap")}
        mov rcx, rax
        xor edx, edx
        mov r8, [rsp+0x70]
        {iat("HeapAlloc")}
        test rax, rax
        jz keep_stock
        mov [rsp+0x68], rax
        mov rcx, rax
        mov rdx, [rsp+0x40]
        mov rdx, [rdx+8]
        mov r8, [rsp+0x70]
        call {base+memcpy_rva}
    """ if clone else """
        lea rcx, [rsp+0x60]
        mov rdx, [rsp+0x48]
        mov r8, [rsp+0x50]
        mov r9, [rsp+0x58]
        call direct_local
        test rax, rax
        jz keep_stock
    """
    stub = f"""
    entry:
        {key_tests("test_", "read_checked")}
    original:
        push rbp
        push r15
        push r14
        jmp {base + read_rva + 5}
    read_checked:
        xor r11d, r11d
        jmp read_local
    direct_local:
        mov r11d, 1
    read_local:
        sub rsp, 0x78
        mov [rsp+0x74], r11b
        {"mov byte ptr [rsp+0x75], 0" if audio else ""}
        mov [rsp+0x40], rcx
        mov [rsp+0x48], rdx
        mov [rsp+0x50], r8
        mov [rsp+0x58], r9
        {audio_select}
        {model_select}
        lea rcx, [rip + disk_path]
        {"jmp open_file" if audio else ""}
        {audio_labels}
        {"audio_file: mov byte ptr [rsp+0x75], 1" if audio else ""}
    open_file:
        mov edx, 0x80000000
        mov r8d, 1
        xor r9d, r9d
        mov qword ptr [rsp+0x20], 3
        mov qword ptr [rsp+0x28], 0x80
        mov qword ptr [rsp+0x30], 0
        {iat("CreateFileW")}
        cmp rax, -1
        je restore
        mov [rsp+0x60], rax
        mov rcx, rax
        mov edx, 1
        lea r8, [rsp+0x20]
        mov r9d, 24
        {iat("GetFileInformationByHandleEx")}
        test eax, eax
        jz close_failed
        mov rax, [rsp+0x28]
        cmp rax, 36
        jb close_failed
        cmp rax, 0x08000010
        ja close_failed
        sub eax, 16
        mov [rsp+0x38], eax
        mov rcx, [rsp+0x60]
        lea rdx, [rsp+0x28]
        mov r8d, 16
        lea r9, [rsp+0x70]
        mov qword ptr [rsp+0x20], 0
        {iat("ReadFile")}
        test eax, eax
        jz close_failed
        cmp dword ptr [rsp+0x70], 16
        jne close_failed
        mov rax, {int.from_bytes(PACK_MAGIC,"little")}
        cmp [rsp+0x28], rax
        jne close_failed
        cmp dword ptr [rsp+0x30], 16
        jne close_failed
        mov eax, [rsp+0x38]
        cmp [rsp+0x34], eax
        jne close_failed
        {iat("GetProcessHeap")}
        mov rcx, rax
        xor edx, edx
        mov r8d, [rsp+0x38]
        {iat("HeapAlloc")}
        test rax, rax
        je close_failed
        mov [rsp+0x68], rax
        mov rcx, [rsp+0x60]
        mov rdx, rax
        mov r8d, [rsp+0x38]
        lea r9, [rsp+0x70]
        mov qword ptr [rsp+0x20], 0
        {iat("ReadFile")}
        test eax, eax
        jz free_failed
        mov eax, [rsp+0x38]
        cmp [rsp+0x70], eax
        jne free_failed
        mov rdx, [rsp+0x68]
        {"cmp byte ptr [rsp+0x75], 1; je validate_wave" if audio else ""}
        cmp dword ptr [rdx], 0x46546c67
        jne free_failed
        cmp dword ptr [rdx+4], 2
        jne free_failed
        cmp dword ptr [rdx+8], eax
        jne free_failed
        {wave_check}
    loaded:
        mov rcx, [rsp+0x60]
        {iat("CloseHandle")}
        mov rax, [rsp+0x40]
        mov ecx, [rsp+0x38]
        mov rdx, [rsp+0x68]
        mov [rax], rcx
        mov [rax+8], rdx
        mov [rax+16], rcx
        add rsp, 0x78
        ret
    free_failed:
        {iat("GetProcessHeap")}
        mov rcx, rax
        xor edx, edx
        mov r8, [rsp+0x68]
        {iat("HeapFree")}
    close_failed:
        mov rcx, [rsp+0x60]
        {iat("CloseHandle")}
    restore:
        cmp byte ptr [rsp+0x74], 0
        jne return_missing
        mov rcx, [rsp+0x40]
        mov rdx, [rsp+0x48]
        mov r8, [rsp+0x50]
        mov r9, [rsp+0x58]
        add rsp, 0x78
        jmp original
    return_missing:
        xor eax, eax
        add rsp, 0x78
        ret
    async_entry:
        .byte 0x0f, 0x1f, 0x80, 0x78, 0x56, 0x34, 0x12
        {key_tests("async_test_", "check_async_stock", ("models/wl-19.glb",) if measure else model_keys + STOCK_COMPARE if probe else model_keys + audio_keys)}
        jmp {base + decode_rva}
    check_async_stock:
        sub rsp, 0x88
        mov [rsp+0x40], rcx
        mov [rsp+0x48], rdx
        mov [rsp+0x50], r8
        mov [rsp+0x58], r9
        mov rax, [rsp+0xb0]
        mov [rsp+0x20], rax
        {alias_lookup}
        {"jmp stock_decode" if index_aliases else ""}
        {alias_labels}
    stock_decode:
        call {base + decode_rva}
        mov rax, [rsp+0x40]
        cmp qword ptr [rax], 0
        jl keep_stock
        {trace}
        {local_or_clone}
        mov rax, [rsp+0x40]
        cmp qword ptr [rax], 0
        je copy_override
        {iat("GetProcessHeap")}
        mov rcx, rax
        mov rax, [rsp+0x40]
        mov r8, [rax+8]
        xor edx, edx
        {iat("HeapFree")}
    copy_override:
        mov rax, [rsp+0x40]
        movups xmm0, [rsp+0x60]
        movups [rax], xmm0
        mov rcx, [rsp+0x70]
        mov [rax+16], rcx
    keep_stock:
        mov rax, [rsp+0x40]
        add rsp, 0x88
        ret
    {index_adapter}
    {"audio_newline: .byte 10" if audio else ""}
    disk_path:
        .byte {','.join(str(b) for b in LOCAL_PATH.encode('utf-16-le')+bytes(2))}
        {".byte " + ",".join(map(str, alias_literals)) if audio else ""}
        {stock_literals}
        {model_paths}
    """
    machine = bytes(assembler.asm(stub, va)[0])
    patch_entry = machine.index(bytes.fromhex("48 83 ec 78"))
    async_entry = machine.index(bytes.fromhex("0f 1f 80 78 56 34 12"))
    async_unwind_start = machine.index(bytes.fromhex("48 81 ec 88 00 00 00"), async_entry)
    code_end = len(machine) - len(LOCAL_PATH.encode("utf-16-le")) - 2 - int(audio) - len(alias_literals) - stock_size - model_path_bytes
    async_end = code_end
    addrel = struct.pack("<i", section - read_rva - 5)
    if not render_only:
        data[offset:offset+5] = b"\xe9" + addrel
    async_call_offset = pe.get_offset_from_rva(decode_site)
    original_call = b"\xe8"+struct.pack("<i",decode_rva-decode_site-5)
    if data[async_call_offset:async_call_offset+5] != original_call:
        raise ValueError("Unexpected asynchronous call")
    if not validate_only:
        data[async_call_offset:async_call_offset+5] = b"\xe8"+struct.pack("<i",section+async_entry-decode_site-5)
    if index_aliases:
        index_entry = machine.index(LOOKUP_MARKER, async_unwind_start)
        async_end = index_entry
        index_calls = ADDITIVE_INDEX_CALLS[source_sha] if additive else (lookup_site,)
        for call in index_calls:
            index_offset = pe.get_offset_from_rva(call)
            original_index_call = b"\xe8" + struct.pack("<i", lookup_rva - call - 5)
            if data[index_offset:index_offset+5] != original_index_call:
                raise ValueError(f"Unexpected package index call at {call:#x}")
            data[index_offset:index_offset+5] = b"\xe8" + struct.pack("<i", section + index_entry - call - 5)
    if audio:
        relocations = {entry.rva for block in pe.DIRECTORY_ENTRY_BASERELOC
                       for entry in block.entries if entry.type == 10}
        for alias, (cell, address, original) in private_paths.items():
            file_offset = pe.get_offset_from_rva(cell)
            if cell not in relocations or struct.unpack_from("<Q", data, file_offset)[0] != address:
                raise ValueError("Unexpected loader audio profile pointer")
            declared_length = struct.unpack("<Q", pe.get_data(cell - 104, 8))[0]
            if declared_length != len(original) or pe.get_data(address - base, declared_length) != original.encode():
                raise ValueError("Unexpected loader audio profile string")
            string_offset = machine.index(alias.encode("ascii") + b"\0", code_end)
            struct.pack_into("<Q", data, file_offset, va + string_offset)

    # One stack-only Win64 unwind record for the sub-rsp function.
    # Move the sorted runtime table intact into the new section with one new entry.
    unwind_at = aligned(len(machine), 4)
    unwind = bytes((1, 4, 1, 0, 4, 0xe2, 0, 0, 1, 7, 2, 0, 7, 1, 17, 0))
    pdata_at = unwind_at + len(unwind)
    old_table = pe.get_data(directory[3].VirtualAddress, directory[3].Size)
    if len(old_table) % 12 or not old_table:
        raise ValueError("Unexpected runtime function table")
    table = old_table + struct.pack("<6I", section+patch_entry, section+async_entry, section+unwind_at,
            section+async_unwind_start, section+async_end, section+unwind_at+8)
    payload = machine.ljust(unwind_at,b"\0") + unwind + table
    padded = aligned(len(payload),header.FileAlignment)
    record = pe.sections[-1].get_file_offset()+40
    if record+40>min(s.PointerToRawData for s in pe.sections) or any(data[record:record+40]):
        raise ValueError("No free PE section header")
    struct.pack_into("<8sIIIIIIHHI",data,record,b".volvo",len(payload),section,padded,raw,0,0,0,0,0x60000020)
    struct.pack_into("<H",data,pe.FILE_HEADER.get_field_absolute_offset("NumberOfSections"),len(pe.sections)+1)
    size = aligned(section+len(payload),header.SectionAlignment)
    struct.pack_into("<I",data,header.get_field_absolute_offset("SizeOfImage"),size)
    struct.pack_into("<I",data,header.get_field_absolute_offset("SizeOfCode"),header.SizeOfCode+padded)
    struct.pack_into("<I",data,header.get_field_absolute_offset("CheckSum"),0)
    struct.pack_into("<II",data,directory[3].get_file_offset(),section+pdata_at,len(table))
    # The stock signature describes the original executable only.
    struct.pack_into("<II",data,directory[4].get_file_offset(),0,0)
    data.extend(bytes(raw-len(data)))
    data.extend(payload.ljust(padded,b"\0"))
    if output_path.exists():
        raise FileExistsError(output_path)
    output_path.write_bytes(data)
    print("Patched test executable", output_path)
    print("SHA-256", hashlib.sha256(data).hexdigest())

def main():
    if len(sys.argv) == 4 and sys.argv[1] == "--pack-audio":
        make_audio_pack(Path(sys.argv[2]), Path(sys.argv[3]))
        raise SystemExit(0)
    if len(sys.argv) == 4 and sys.argv[1] == "--render-audio":
        build(Path(sys.argv[2]), Path(sys.argv[3]), render_only=True, audio=True)
        raise SystemExit(0)
    if len(sys.argv) == 4 and sys.argv[1] == "--pack":
        make_pack(Path(sys.argv[2]),Path(sys.argv[3]))
        raise SystemExit(0)
    if len(sys.argv) == 4 and sys.argv[1] == "--render-only":
        build(Path(sys.argv[2]), Path(sys.argv[3]), render_only=True)
        raise SystemExit(0)
    if len(sys.argv) == 4 and sys.argv[1] == "--render-probe":
        build(Path(sys.argv[2]), Path(sys.argv[3]), render_only=True, probe=True)
        raise SystemExit(0)
    if len(sys.argv) == 4 and sys.argv[1] == "--header-probe":
        build(Path(sys.argv[2]), Path(sys.argv[3]), render_only=True, probe=True, json_probe=True)
        raise SystemExit(0)
    if len(sys.argv) == 5 and sys.argv[1] == "--joint-probe":
        build(Path(sys.argv[2]),Path(sys.argv[3]),render_only=True,probe=True,json_probe=True,measure=Path(sys.argv[4]))
        raise SystemExit(0)
    if len(sys.argv) == 4 and sys.argv[1] == "--validate-only":
        build(Path(sys.argv[2]), Path(sys.argv[3]), validate_only=True)
        raise SystemExit(0)
    if len(sys.argv) == 4 and sys.argv[1] == "--render-clone-control":
        build(Path(sys.argv[2]), Path(sys.argv[3]), render_only=True, clone=True)
        raise SystemExit(0)
    if len(sys.argv) != 3:
        raise SystemExit("Supply the original game.exe and a new output path")
    build(Path(sys.argv[1]),Path(sys.argv[2]))


if __name__ == "__main__":
    main()
