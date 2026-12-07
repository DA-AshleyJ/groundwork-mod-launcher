"""Load quarry office placements through the Steam 0.1.4.10 native project reader."""
from hashlib import sha256
import json
from math import isfinite, radians
from pathlib import Path
import re
from struct import pack, pack_into, unpack_from
from uuid import NAMESPACE_URL, uuid5
from zipfile import ZipFile

from keystone import KS_ARCH_X86, KS_MODE_64, Ks
import pefile

from runtime.steam_01410_layout import SAVE_ARGUMENTS, STOCK_SAVE_NAME


# The native reader normalises the project before this typed decode. Match the
# exact observed input for the checked Playthrough map, before adding objects.
MAP_SHA = "507638a91e963c3d18fabbf89ebd2b67201d9aba95bf1c675a8166ae76f71c18"
PROJECT_LENGTH = 17307932
PROJECT_FINGERPRINT = 0xFA4A58A6F43D1F19
DECODER_CALL = 0x768501F
DECODER = 0x72E4DB0
CALL_BYTES = b"\xe8" + pack("<i", DECODER - DECODER_CALL - 5)
OFFICE_ASSETS = {"office": "village-house", "service-barrel": "village-barrel",
                 "spare-barrel": "village-barrel"}


def build_project(map_file, sidecar):
    if sha256(map_file.read_bytes()).hexdigest() != MAP_SHA:
        raise ValueError("Quarry office placements require the original Playthrough map.")
    with sidecar.open("rb") as stream:
        wire = stream.read(65537)
    if len(wire) > 65536:
        raise ValueError("The placement JSON exceeds 64 KiB.")
    config = json.loads(wire.decode("utf-8-sig"))
    with ZipFile(map_file) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        project = json.loads(archive.read("project.json"))
    if not isinstance(config, dict) or project["id"] != manifest["id"]:
        raise ValueError("The quarry office JSON targets a different worksite or mod.")
    quick = "map_id" in config
    if quick:
        if type(config.get("version")) is not int or config["version"] != 1 or config["map_id"] != manifest["id"]:
            raise ValueError("Quick placements belong to a different worksite or version.")
    elif config.get("mod_id") != "quarry-site-office" or config.get("target_map") != manifest["slug"]:
        raise ValueError("The quarry office JSON targets a different worksite or mod.")
    rows = config.get("placements")
    if not isinstance(rows, list) or (not quick and len(rows) != len(OFFICE_ASSETS)):
        raise ValueError("Invalid quarry office placement list.")
    dim = manifest["dimensions"]
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Invalid quarry office placement.")
        key = row.get("id")
        asset = row.get("asset") if quick else row.get("asset_id")
        if (not isinstance(key, str) or key in seen
                or (quick and (not re.fullmatch(r"[0-9a-f]{32}", key) or asset != "village-house"))
                or (not quick and OFFICE_ASSETS.get(key) != asset)
                or not isinstance(asset, str)):
            raise ValueError("Invalid or duplicate quarry office placement ID or asset.")
        seen.add(key)
        label = "Quarry site office" if quick else row.get("label")
        xyz = row.get("position")
        scale = 0.62 if quick else row.get("scale", 1)
        heading = row.get("heading_degrees") if quick else row.get("heading", 0)
        if quick and (type(heading) is not int or not 0 <= heading < 360):
            raise ValueError("Invalid quarry office heading.")
        if (not isinstance(label, str) or not 1 <= len(label) <= 120 or not label.isprintable()
                or not isinstance(xyz, list) or len(xyz) != 3
                or not all(type(value) in (int, float) and isfinite(value)
                           for value in (*xyz, scale, heading))
                or not 0.01 <= scale <= 10
                or not dim["originX"] <= xyz[0] <= dim["originX"] + dim["widthM"]
                or not dim["originZ"] <= xyz[2] <= dim["originZ"] + dim["lengthM"]):
            raise ValueError(f"Invalid quarry office transform or label: {key}")
        if quick:
            # The project reader resolves prop height from the terrain. The
            # tool records a world-space hit, so do not add that Y as an offset.
            xyz = [xyz[0], 0, xyz[2]]
            heading = radians(heading)
        namespace = "quarry-site-office/quick/" if quick else "quarry-site-office/"
        entry_id = "entity-" + str(uuid5(NAMESPACE_URL, namespace + key))
        project["entities"].append({
            "id": entry_id, "assetId": asset, "label": label,
            "position": xyz, "heading": heading, "rotation": [0, heading, 0],
            "scale": scale, "tags": [],
        })
    return json.dumps(project, separators=(",", ":"), allow_nan=False).encode("utf-8")


def align(value, boundary):
    return (value + boundary - 1) // boundary * boundary


def install(source: Path, target: Path, map_file: Path, sidecar: Path, profile: str):
    if not re.fullmatch(r"gws-map-[a-f0-9]{12}", profile):
        raise ValueError("Invalid placement session save profile.")
    project = build_project(map_file, sidecar)
    image = bytearray(source.read_bytes())
    pe = pefile.PE(data=image, fast_load=True)
    tail = pe.sections[-1]
    optional = pe.OPTIONAL_HEADER
    if (pe.get_data(DECODER_CALL, len(CALL_BYTES)) != CALL_BYTES
            or tail.Name.rstrip(b"\0") not in (b".gwdial", b".gdealer")
            or tail.PointerToRawData + tail.SizeOfRawData != len(image)
            or not tail.Characteristics & 0x20000000):
        raise ValueError("Choose a prepared Steam 0.1.4.10 fleet runtime for the office.")
    # Both checked save-directory call sites must select the same private name.
    targets = set()
    for site in SAVE_ARGUMENTS:
        operand = pe.get_data(site, 7)
        if len(operand) != 7 or operand[:3] != b"\x48\x8d\x15":
            raise ValueError("The fleet runtime uses an unsupported save-directory layout.")
        targets.add(site + 7 + unpack_from("<i", operand, 3)[0])
    if len(targets) != 1:
        raise ValueError("The fleet runtime's save-directory references disagree.")
    profile_rva = targets.pop()
    if not re.fullmatch(rb"gws-map-[a-f0-9]{12}", pe.get_data(profile_rva, len(STOCK_SAVE_NAME))):
        raise ValueError("Choose an isolated fleet runtime.")
    offset = pe.get_offset_from_rva(profile_rva)
    image[offset:offset + len(STOCK_SAVE_NAME)] = profile.encode("ascii")

    entry = tail.VirtualAddress + tail.SizeOfRawData
    # The runtime reads the original map archive. Pass an augmented, in-memory
    # view to the native project decoder only when its input matches that map.
    code = f"""
        cmp qword ptr [rdx+8], {PROJECT_LENGTH}
        jne original
        mov r8, qword ptr [rdx]
        lea r11, [r8+{PROJECT_LENGTH}]
        movabs rax, 14695981039346656037
        movabs r10, 1099511628211
        hash_byte:
        movzx r9d, byte ptr [r8]
        xor rax, r9
        imul rax, r10
        inc r8
        cmp r8, r11
        jb hash_byte
        movabs r9, {PROJECT_FINGERPRINT}
        cmp rax, r9
        jne original
        lea rax, [rip+0x12345678]
        mov qword ptr [rdx], rax
        mov qword ptr [rdx+8], {len(project)}
        original:
        jmp {DECODER}
    """
    stub = bytearray(Ks(KS_ARCH_X86, KS_MODE_64).asm(code, entry)[0])
    ref = stub.index(pack("<i", 0x12345678))
    code_size = align(len(stub), 16)
    pack_into("<i", stub, ref, code_size - ref - 4)
    payload = stub.ljust(code_size, b"\0") + project
    added_size = align(len(payload), optional.FileAlignment)
    virtual = tail.SizeOfRawData + len(payload)
    pack_into("<I", image, tail.get_field_absolute_offset("Misc_VirtualSize"), virtual)
    pack_into("<I", image, tail.get_field_absolute_offset("SizeOfRawData"), tail.SizeOfRawData + added_size)
    pack_into("<I", image, optional.get_field_absolute_offset("SizeOfImage"),
              align(tail.VirtualAddress + virtual, optional.SectionAlignment))
    pack_into("<I", image, optional.get_field_absolute_offset("SizeOfCode"), optional.SizeOfCode + added_size)
    start = pe.get_offset_from_rva(DECODER_CALL)
    image[start:start + len(CALL_BYTES)] = b"\xe8" + pack("<i", entry - DECODER_CALL - 5)
    with target.open("xb") as stream:
        stream.write(image)
        stream.write(payload.ljust(added_size, b"\0"))
