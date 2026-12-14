"""Read and write Groundwork vehicle packages without extracting ZIP entries.

The WL-19 runtime uses this exact baked, flat node order: wheel_4, door,
wheel_2, front, a2, p2, p1, a1, h2, h3, wheel_1, body, ground, wheel_3.
Each node needs its own mesh and must be a root in the default GLB scene.
The TT-64 tractor profile uses a hierarchy of cab, chassis and wheel anchors.
"""

from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import stat
import struct
import wave
import zipfile
import zlib

from package_protection import open_package
from stock_rigs import STOCK
from vehicle_uv import validate_texture_uvs


FORMAT = "groundwork-vehicle"
VERSION = 1
EXTENSION = ".gwsvehicle"
MANIFEST_PATH = "manifest.json"
MODEL_PATH = "model.glb"
THUMBNAIL_PATH = "thumbnail.png"
RIG_PATH = "tractor.rig.ron"
EXCAVATOR_RIG_PATH = "excavator.rig.json"
CRANE_RIG_PATH = "crane.rig.json"
MAX_RIG = 64 * 1024
MAX_THUMBNAIL = 2_000_000
EC530EL_ID = "volvo-ec530el"
EC950EL_ID = "volvo-ec950el"
JD50G_ID = "johndeere50g"
Q52_ID = "dunfell-q52"
Q52_MODEL_SHA256 = "191a919ff118f6628c6cc82f3c4cbd9ac4dd996442f7de706afc445b3433c04e"
EWR_ID = "volvo-ewr130e"
CRANE_ID = "liebherr-ltm1050"
CRANE_RUNTIME = "dr64-crane"
EC530EL_RUNTIME = "ex76-excavator"
EX76_IDS = frozenset((EC530EL_ID, EC950EL_ID, "fellward-f30x", "fellward-f46x"))
RUNTIMES = frozenset((*STOCK, "wl19", "volvo-full-dash", "tt64-tractor", EC530EL_RUNTIME, CRANE_RUNTIME))
WL19_PARTS = ("wheel_4", "door", "wheel_2", "front", "a2", "p2", "p1", "a1", "h2", "h3",
              "wheel_1", "body", "ground", "wheel_3")
EX76_PARTS = frozenset(("a1", "a2", "a3", "body", "cabin", "chassis", "door", "h1", "h2", "p1", "p2", "p3",
                       "track_1", "track_2", *(f"ex-76_wheel_{i}" for i in range(4))))
DR64_PARTS = frozenset((
    "US_Drill_Truck_Chassis",
    "US_Drill_Truck_Wheels_L1", "US_Drill_Truck_Wheels_R1",
    "US_Drill_Truck_Wheels_L2", "US_Drill_Truck_Wheels_R2",
    "US_Drill_Truck_Wheels_L3", "US_Drill_Truck_Wheels_R3",
    "Drill_Rig_Deck", "Drill_Rig_Mast_Pivot", "Drill_Rig_Mast",
    "Drill_Rig_Feed_Chain_Down", "Drill_Rig_Feed_Chain_Return", "Drill_Rig_Feed_Chain_Upper_Wrap",
    "Drill_Rig_Rotary_Head", "Drill_Rig_Drill_Shaft", "US_Drill_Truck_Authored_Drill_Pipe",
    "Drill_Rig_Drill_Bit",
    "Drill_Rig_Foot_FL", "Drill_Rig_Foot_FR", "Drill_Rig_Foot_RL", "Drill_Rig_Foot_RR",
    "Drill_Rig_Ram_FL", "Drill_Rig_Ram_FR", "Drill_Rig_Ram_RL", "Drill_Rig_Ram_RR",
))
# Authored filenames and runtime slots in build_volvo_override.LOADER_AUDIO.
AUDIO_TARGETS = {
    "Engine_low_interior.wav": "cab-idle.wav",
    "Engine_load_interior.wav": "cab-drive.wav",
    "Engine_accel_interior.wav": "cab-acceleration.wav",
    "Engine_low_exterior.wav": "idle.wav",
    "Engine_load_exterior.wav": "drive.wav",
    "Engine_accel_exterior.wav": "acceleration.wav",
    "Engine_start_exterior.wav": "start.wav",
    "Bucket_entry.wav": "bucket-impact.wav",
    "Bucket_scrape_1.wav": "scrape-1.wav",
    "Bucket_scrape_2.wav": "scrape-2.wav",
    "Bucket_scrape_3.wav": "scrape-3.wav",
    "Bucket_empty_travel.wav": "empty-bed.wav",
    "Bucket_loaded_travel.wav": "loaded-bed.wav",
    "Hydraulic_pressure.wav": "hydraulic.wav",
    "Hydraulic_lift.wav": "boom-raise.wav",
    "Hydraulic_relief.wav": "cylinder-relief.wav",
}
MAX_MANIFEST = 16 * 1024
MAX_MODEL = 128 * 1024 * 1024
MAX_STOCK_MODEL = 160 * 1024 * 1024
MAX_MODEL_JSON = 8 * 1024 * 1024
MAX_AUDIO = 8 * 1024 * 1024
MAX_TOTAL_AUDIO = 32 * 1024 * 1024
MAX_ZIP = MAX_RIG + MAX_STOCK_MODEL + MAX_TOTAL_AUDIO + MAX_THUMBNAIL + 1024 * 1024
MAX_DIRECTORY = 64 * 1024
MEMBER_LIMITS = {MANIFEST_PATH: MAX_MANIFEST, MODEL_PATH: MAX_STOCK_MODEL, THUMBNAIL_PATH: MAX_THUMBNAIL}
MEMBER_LIMITS[RIG_PATH] = MAX_RIG
MEMBER_LIMITS[EXCAVATOR_RIG_PATH] = MAX_RIG
MEMBER_LIMITS[CRANE_RIG_PATH] = MAX_RIG
MEMBER_LIMITS.update({f"audio/{name}": MAX_AUDIO for name in AUDIO_TARGETS})
_WINDOWS_DEVICES = frozenset(("con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)),
                             *(f"lpt{i}" for i in range(1, 10))))
_COMPONENT_BYTES = {5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4}
_COMPONENT_COUNTS = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}
_INDEX_STRUCTS = {5121: struct.Struct("<B"), 5123: struct.Struct("<H"), 5125: struct.Struct("<I")}
_ZIP_END = struct.Struct("<4s4H2IH")


@dataclass(frozen=True)
class VehiclePackage:
    name: str
    mod_id: str
    runtime: str
    model: bytes
    audio: dict[str, bytes]
    thumbnail: bytes | None = None
    rig: bytes | None = None
    listing: dict | None = None


def check_listing(value):
    if not isinstance(value, dict) or set(value) != {"title", "description"}:
        raise ValueError("Expected a shop title and description")
    for key, limit in (("title", 48), ("description", 140)):
        text = value[key]
        if not isinstance(text, str) or not text.strip() or not text.isprintable() or len(text.encode()) > limit:
            raise ValueError(f"Shop {key} must be printable and fit in {limit} UTF-8 bytes")
    return value


def _package_path(path):
    path = Path(path)
    if path.suffix.casefold() != EXTENSION:
        raise ValueError(f"Vehicle package must end in {EXTENSION}")
    return path


def _metadata(name, mod_id, runtime):
    if not isinstance(name, str) or not 1 <= len(name) <= 80 or name != name.strip() or not name.isprintable():
        raise ValueError("Vehicle name must contain 1 to 80 printable characters")
    if (not isinstance(mod_id, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", mod_id)
            or mod_id in _WINDOWS_DEVICES):
        raise ValueError("Vehicle ID must use 1 to 64 lower-case letters, digits, hyphens or underscores")
    if not isinstance(runtime, str) or runtime not in RUNTIMES:
        raise ValueError("Unsupported vehicle runtime")
    # This Studio export uses the EX-20C skeleton but has a reserved additive offer.
    if mod_id == Q52_ID and runtime != "stock-cat980c":
        raise ValueError("The Dunfell Q52 needs the CAT980C rig")
    if mod_id == EWR_ID and runtime != "stock-ex-25":
        raise ValueError("The Dunfell W14 requires the EX-25 rig")
    if mod_id == JD50G_ID and runtime != "stock-ex-20c":
        raise ValueError("The Fellward F06 requires the EX-20C rig")
    if runtime in STOCK and mod_id in {"volvo-l120h", "scania-xt-6x4", "man-hooklift", "uk-aggregate-tipper",
                                      "groundwork-pto", "groundwork-control-dial"}:
        raise ValueError("Use a new mod ID for a stock vehicle replacement.")
    if (runtime == EC530EL_RUNTIME) != (mod_id in EX76_IDS):
        raise ValueError("The excavator runtime requires a supported excavator package ID")
    if (runtime == CRANE_RUNTIME) != (mod_id == CRANE_ID):
        raise ValueError("The DR-64 crane runtime requires the Cragmere C54 package ID")


def _rig_member(mod_id, runtime):
    if runtime == "tt64-tractor":
        return RIG_PATH
    if mod_id in EX76_IDS:
        return EXCAVATOR_RIG_PATH
    if runtime == CRANE_RUNTIME:
        return CRANE_RIG_PATH
    return None


def _validate_rig(mod_id, member, data):
    if member == EXCAVATOR_RIG_PATH and mod_id == EC530EL_ID:
        from ec530_rig import read_ec530_rig

        read_ec530_rig(data)
    elif member == EXCAVATOR_RIG_PATH:
        from excavator_rig import read_rig

        read_rig(data, mod_id)
    elif member == CRANE_RIG_PATH:
        rig = _json(data)
        required = {"version", "id", "asset", "pivots", "linkage_measurements", "attachment_points", "cameras", "collision_proxies"}
        if (not isinstance(rig, dict) or set(rig) != required or rig["version"] != 1
                or rig["id"] != CRANE_ID or rig["asset"] != "models/lcran.glb"):
            raise ValueError("Invalid Cragmere crane rig")


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key {key!r}")
        result[key] = value
    return result


def _invalid_number(value):
    raise ValueError(f"Invalid JSON number {value}")


def _json(data):
    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=_unique_object, parse_constant=_invalid_number)
    except (UnicodeError, RecursionError) as error:
        raise ValueError("Invalid package JSON") from error


def _integer(value, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError("Invalid GLB integer or bound")
    return value


def _at(items, index):
    index = _integer(index)
    if index >= len(items):
        raise ValueError("GLB reference is outside its table")
    return items[index]


def _model_layout(data, runtime="wl19"):
    limit = MAX_STOCK_MODEL if runtime in STOCK else MAX_MODEL
    if not 32 <= len(data) <= limit or struct.unpack_from("<4sII", data) != (b"glTF", 2, len(data)):
        raise ValueError("Expected a bounded binary glTF 2.0 model")
    json_size, kind = struct.unpack_from("<I4s", data, 12)
    binary_at = 20 + json_size
    if kind != b"JSON" or not 0 < json_size <= MAX_MODEL_JSON or json_size % 4 or binary_at+8 > len(data):
        raise ValueError("Invalid GLB JSON chunk")
    binary_size, kind = struct.unpack_from("<I4s", data, binary_at)
    if kind != b"BIN\0" or binary_size % 4 or binary_at+8+binary_size != len(data):
        raise ValueError("Invalid GLB binary chunk")
    document = _json(data[20:binary_at])
    if not isinstance(document, dict):
        raise ValueError("Invalid GLB document")
    try:
        validate_texture_uvs(document)
        _model_parts(document, memoryview(data)[binary_at+8:], runtime)
    except (KeyError, TypeError, IndexError, AttributeError) as error:
        raise ValueError("Malformed vehicle model layout") from error


def _model_parts(document, binary, runtime="wl19"):
    nodes = document["nodes"]
    meshes = document["meshes"]
    if document["asset"]["version"] != "2.0":
        raise ValueError("Vehicle model must use glTF 2.0")
    if runtime in STOCK:
        _, required, optional = STOCK[runtime]
        bindings = set(required + optional)
        scene = _at(document["scenes"], document.get("scene", 0))
        pending = list(scene["nodes"])
        found, visited = set(), set()
        while pending:
            index = pending.pop()
            node = _at(nodes, index)
            if index in visited:
                raise ValueError("Vehicle scene repeats a node")
            visited.add(index)
            part = node.get("name")
            if part in bindings:
                if part in found:
                    raise ValueError(f"More than one node is named {part}. Rename the duplicate before packing.")
                found.add(part)
            if "mesh" in node:
                _at(meshes, node["mesh"])
            pending.extend(node.get("children", []))
        if not meshes or len(visited) != len(nodes) or not any("mesh" in node for node in nodes):
            raise ValueError("Use a single connected vehicle scene with mesh geometry.")
        missing = [part for part in required if part not in found]
        if missing:
            raise ValueError("Missing " + runtime[6:] + " nodes: " + ", ".join(missing))
    elif runtime == EC530EL_RUNTIME:
        scene = _at(document["scenes"], document.get("scene", 0))
        root_names = [_at(nodes, index)["name"] for index in scene["nodes"]]
        if len(set(root_names)) != len(root_names) or not EX76_PARTS.issubset(root_names):
            raise ValueError("Excavator scene is missing EX-76 tracks, cab or hydraulic parts")
        pending = list(scene["nodes"])
        visited = set()
        while pending:
            index = pending.pop()
            node = _at(nodes, index)
            if index in visited:
                raise ValueError("Excavator scene repeats a node")
            visited.add(index)
            if "mesh" in node:
                _at(meshes, node["mesh"])
            pending.extend(node.get("children", []))
        if len(visited) != len(nodes) or not meshes:
            raise ValueError("Excavator scene contains unattached geometry")
    elif runtime == CRANE_RUNTIME:
        scene = _at(document["scenes"], document.get("scene", 0))
        root_names = [_at(nodes, index)["name"] for index in scene["nodes"]]
        if len(set(root_names)) != len(root_names):
            raise ValueError("Crane scene repeats a root node")
        pending = list(scene["nodes"])
        visited = set()
        found = set()
        while pending:
            index = pending.pop()
            node = _at(nodes, index)
            if index in visited:
                raise ValueError("Crane scene repeats a node")
            visited.add(index)
            if node.get("name") in DR64_PARTS:
                found.add(node["name"])
            if "mesh" in node:
                _at(meshes, node["mesh"])
            pending.extend(node.get("children", []))
        if found != DR64_PARTS or len(visited) != len(nodes) or not meshes:
            raise ValueError("Crane scene is missing DR-64 chassis, deck, mast, head, feet or wheel parts")
    elif runtime == "tt64-tractor":
        scene = _at(document["scenes"], document.get("scene", 0))
        required = {"Semi_Day_Cab_" + part for part in
                    ("Chassis", "Body", "Wheels_L1", "Wheels_R1", "Wheels_L2", "Wheels_R2", "Wheels_L3", "Wheels_R3")}
        pending = list(scene["nodes"])
        visited = set()
        while pending:
            index = pending.pop()
            node = _at(nodes, index)
            if index in visited:
                raise ValueError("Tractor scene repeats a node")
            visited.add(index)
            name = node.get("name")
            if name in required:
                required.remove(name)
            if "mesh" in node:
                _at(meshes, node["mesh"])
            pending.extend(node.get("children", []))
        if required or not meshes:
            raise ValueError("Tractor scene is missing chassis, cab, wheels or geometry")
    else:
        if document["asset"]["version"] != "2.0" or tuple(node["name"] for node in nodes) != WL19_PARTS:
            raise ValueError("Model must use the exact 14-part WL-19 order documented by vehicle_package.py")
        scene = _at(document["scenes"], document.get("scene", 0))
        if scene["nodes"] != list(range(len(WL19_PARTS))) or any(node.get("children") for node in nodes):
            raise ValueError("WL-19 parts must be flat roots in the default GLB scene")
        if len(meshes) != len(WL19_PARTS) or {_integer(node["mesh"]) for node in nodes} != set(range(len(meshes))):
            raise ValueError("WL-19 parts must each have their own mesh")
    buffers = document["buffers"]
    if len(buffers) != 1 or "uri" in buffers[0]:
        raise ValueError("The model must embed its sole binary buffer")
    buffer_size = _integer(buffers[0]["byteLength"], 1)
    if not 0 <= len(binary)-buffer_size <= 3:
        raise ValueError("GLB buffer length does not match the binary chunk")

    views = document["bufferViews"]
    for view in views:
        offset = _integer(view.get("byteOffset", 0))
        length = _integer(view["byteLength"], 1)
        if _integer(view["buffer"]) != 0 or offset+length > buffer_size:
            raise ValueError("GLB buffer view is outside the embedded buffer")
    for image in document.get("images", []):
        if "uri" in image or image.get("mimeType") not in {"image/png", "image/jpeg", "image/ktx2", "image/webp"}:
            raise ValueError("Vehicle textures must be embedded PNG, JPEG, KTX2 or WebP images")
        _at(views, image["bufferView"])

    accessors = document["accessors"]
    for accessor in accessors:
        if "sparse" in accessor:
            raise ValueError("Sparse accessors are unsupported in vehicle models")
        view = _at(views, accessor["bufferView"])
        component_size = _COMPONENT_BYTES[accessor["componentType"]]
        element_size = component_size*_COMPONENT_COUNTS[accessor["type"]]
        stride = _integer(view.get("byteStride", element_size), element_size)
        offset = _integer(accessor.get("byteOffset", 0))
        count = _integer(accessor["count"], 1)
        if offset+(count-1)*stride+element_size > view["byteLength"]:
            raise ValueError("GLB accessor is outside its buffer view")
    for mesh in meshes:
        if not mesh["primitives"]:
            raise ValueError("Vehicle part has no mesh primitives")
        for primitive in mesh["primitives"]:
            attributes = primitive["attributes"]
            position = _at(accessors, attributes["POSITION"])
            if position["type"] != "VEC3" or position["componentType"] != 5126:
                raise ValueError("Expected a floating-point position vector in each vehicle part")
            if primitive.get("mode", 4) != 4:
                raise ValueError("Vehicle meshes must use triangle primitives")
            for accessor in attributes.values():
                if _at(accessors, accessor)["count"] != position["count"]:
                    raise ValueError("GLB vertex attribute counts differ")
            if "indices" in primitive:
                indices = _at(accessors, primitive["indices"])
                if indices["type"] != "SCALAR" or indices["componentType"] not in _INDEX_STRUCTS:
                    raise ValueError("Expected an unsigned index accessor in the vehicle model")
                view = views[indices["bufferView"]]
                if "byteStride" in view or indices["count"] % 3:
                    raise ValueError("GLB triangle indices must be contiguous triples")
                item = _INDEX_STRUCTS[indices["componentType"]]
                start = view.get("byteOffset", 0)+indices.get("byteOffset", 0)
                end = start+indices["count"]*item.size
                if any(index >= position["count"] for (index,) in item.iter_unpack(binary[start:end])):
                    raise ValueError("GLB triangle index is outside its vertices")
            elif position["count"] % 3:
                raise ValueError("Unindexed triangles must have complete vertex triples")


def _wave_clip(data, name):
    if not 44 <= len(data) <= MAX_AUDIO or struct.unpack_from("<4sI4s", data) != (b"RIFF", len(data)-8, b"WAVE"):
        raise ValueError(f"Invalid WAV header for {name}")
    try:
        with wave.open(BytesIO(data), "rb") as clip:
            if (clip.getnchannels(), clip.getsampwidth(), clip.getframerate(), clip.getcomptype()) != (1, 2, 48000, "NONE"):
                raise ValueError(f"Expected mono PCM16 audio at 48 kHz for {name}")
            frames = clip.getnframes()
            if frames == 0 or frames > len(data)//2 or len(clip.readframes(frames)) != frames*2:
                raise ValueError(f"Empty or truncated audio clip {name}")
    except (wave.Error, EOFError, struct.error) as error:
        raise ValueError(f"Invalid WAV audio for {name}") from error


def _bounded_file(path, limit):
    with Path(path).open("rb") as stream:
        data = stream.read(limit+1)
    if not data:
        raise ValueError(f"File is empty: {path}")
    if len(data) > limit:
        raise ValueError(f"{Path(path).name} exceeds the {limit / 1048576:g} MiB limit.")
    return data


def _audio_sources(directory):
    if directory is None:
        return {}
    available = {}
    source_names = {name.casefold():name for name in AUDIO_TARGETS}
    for entry in Path(directory).iterdir():
        canonical = source_names.get(entry.name.casefold())
        if canonical is None:
            continue
        if canonical in available:
            raise ValueError(f"Case-insensitive audio filename collision for {canonical}")
        if entry.is_symlink() or not entry.is_file():
            raise ValueError(f"Audio source is not a regular file: {entry}")
        available[canonical] = entry
    clips = {}
    total = 0
    for name, entry in sorted(available.items()):
        data = _bounded_file(entry, MAX_AUDIO)
        total += len(data)
        if total > MAX_TOTAL_AUDIO:
            raise ValueError("Total audio exceeds the package limit")
        _wave_clip(data, name)
        clips[name] = data
    return clips


def _entry(path, data):
    return {"path": path, "size": len(data), "sha256": sha256(data).hexdigest()}


def _thumbnail(data):
    if len(data) < 33 or data[:16] != b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR":
        raise ValueError("The dealer thumbnail must be a PNG")
    width, height = struct.unpack_from(">II", data, 16)
    if not (0 < width <= 1024 and 0 < height <= 1024):
        raise ValueError("The dealer thumbnail must be at most 1024 x 1024 px")
    return data


def vehicle_payloads(name, model_path, *, mod_id, runtime="wl19", audio_dir=None, thumbnail_path=None, rig_path=None):
    """Validate authoring inputs and assemble the files for a vehicle archive."""
    _metadata(name, mod_id, runtime)
    model = _bounded_file(model_path, MAX_STOCK_MODEL if runtime in STOCK else MAX_MODEL)
    _model_layout(model, runtime)
    audio = _audio_sources(audio_dir)
    manifest = {"format": FORMAT, "version": VERSION, "name": name, "mod_id": mod_id, "runtime": runtime,
                "model": _entry(MODEL_PATH, model),
                "audio": {source:_entry(f"audio/{source}", data) for source,data in audio.items()}}
    rig_member = _rig_member(mod_id, runtime)
    if rig_member is not None and (rig_path is not None or mod_id != EC530EL_ID):
        if rig_path is None:
            raise ValueError("This vehicle package requires its rig")
        rig = _bounded_file(rig_path, MAX_RIG)
        _validate_rig(mod_id, rig_member, rig)
        manifest["rig"] = _entry(rig_member, rig)
    elif rig_path is not None:
        raise ValueError("This vehicle runtime has no custom rig adapter")
    artwork = _thumbnail(_bounded_file(thumbnail_path, MAX_THUMBNAIL)) if thumbnail_path is not None else None
    if (runtime in (EC530EL_RUNTIME, CRANE_RUNTIME) or mod_id in (JD50G_ID, EWR_ID, Q52_ID)) and artwork is None:
        raise ValueError("This vehicle requires a dealer thumbnail")
    if artwork is not None:
        manifest["thumbnail"] = _entry(THUMBNAIL_PATH, artwork)
    encoded = json.dumps(manifest, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
    files = {MANIFEST_PATH: encoded, MODEL_PATH: model}
    if artwork is not None:
        files[THUMBNAIL_PATH] = artwork
    if "rig" in manifest:
        files[rig_member] = rig
    files.update({f"audio/{source}": data for source, data in audio.items()})
    return files


def pack_vehicle(output_path, name, model_path, *, mod_id, runtime="wl19", audio_dir=None, thumbnail_path=None, rig_path=None):
    """Validate and create a new .gwsvehicle archive. Existing files are never overwritten."""
    destination = _package_path(output_path)
    files = vehicle_payloads(name, model_path, mod_id=mod_id, runtime=runtime,
                             audio_dir=audio_dir, thumbnail_path=thumbnail_path, rig_path=rig_path)
    stream = destination.open("xb")
    try:
        with stream, zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED, compresslevel=4, allowZip64=False) as archive:
            for path, data in files.items():
                archive.writestr(zipfile.ZipInfo(path), data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=4)
    except BaseException:
        destination.unlink(missing_ok=True)
        raise
    return destination


def _members(archive):
    entries = archive.infolist()
    if not 2 <= len(entries) <= len(MEMBER_LIMITS):
        raise ValueError("Invalid number of vehicle package entries")
    members = {}
    folded = set()
    total_audio = 0
    for entry in entries:
        path = entry.orig_filename
        key = path.casefold()
        if key in folded:
            raise ValueError(f"Case-insensitive ZIP filename collision for {path!r}")
        folded.add(key)
        limit = MEMBER_LIMITS.get(path)
        file_type = stat.S_IFMT(entry.external_attr >> 16) if entry.create_system == 3 else 0
        if (limit is None or path != entry.filename or entry.is_dir() or entry.external_attr & 0x10
                or file_type not in {0, stat.S_IFREG}):
            raise ValueError(f"Unexpected vehicle package entry {path!r}")
        if entry.flag_bits & 1 or entry.compress_type not in {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}:
            raise ValueError(f"Unsupported compression or encryption for {path}")
        if not 0 < entry.file_size <= limit or not 0 < entry.compress_size <= MAX_ZIP:
            raise ValueError(f"Invalid ZIP member size for {path}")
        if path.startswith("audio/"):
            total_audio += entry.file_size
        members[path] = entry
    if total_audio > MAX_TOTAL_AUDIO:
        raise ValueError("Total ZIP audio exceeds the package limit")
    if MANIFEST_PATH not in members or MODEL_PATH not in members:
        raise ValueError("Vehicle packages require manifest.json and model.glb")
    return members


def _member_data(archive, info):
    with archive.open(info) as stream:
        data = stream.read(info.file_size+1)
    if len(data) != info.file_size:
        raise ValueError(f"Uncompressed size mismatch for {info.filename}")
    return data


def _read_payload(archive, members, record, path):
    if not isinstance(record, dict) or set(record) != {"path", "size", "sha256"}:
        raise ValueError(f"Invalid manifest file record for {path}")
    digest = record["sha256"]
    info = members[path]
    if (record["path"] != path or type(record["size"]) is not int or record["size"] != info.file_size
            or not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest)):
        raise ValueError(f"Invalid manifest path, size or SHA-256 for {path}")
    data = _member_data(archive, info)
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"SHA-256 mismatch for {path}")
    return data


def read_package(path):
    """Read a validated package into memory without extracting or running anything."""
    path = _package_path(path)
    with open_package(path, MAX_ZIP) as stream:
        size = stream.seek(0, 2)
        if not 0 < size <= MAX_ZIP:
            raise ValueError("Vehicle ZIP exceeds the package limit")
        _check_directory(stream, size)
        stream.seek(0)
        try:
            with zipfile.ZipFile(stream) as archive:
                return _read_archive(archive)
        except (zipfile.BadZipFile, zipfile.LargeZipFile, RuntimeError, EOFError, zlib.error) as error:
            raise ValueError("Invalid or truncated vehicle ZIP") from error


def _check_directory(stream, size):
    # Bound the central directory before zipfile parses and allocates its entries.
    # The writer uses a single-disk classic ZIP. Neither multi-disk ZIP nor ZIP64
    # is necessary within the supported package size.
    offset = max(0, size-65535-_ZIP_END.size)
    stream.seek(offset)
    tail = stream.read(size-offset)
    index = tail.rfind(b"PK\x05\x06")
    while index >= 0:
        if len(tail)-index >= _ZIP_END.size:
            _, disk, first_disk, disk_count, count, directory_size, directory_at, comment = _ZIP_END.unpack_from(tail,index)
            if index+_ZIP_END.size+comment == len(tail):
                if (disk != 0 or first_disk != 0 or disk_count != count
                        or not 2 <= count <= len(MEMBER_LIMITS)
                        or not 0 < directory_size <= MAX_DIRECTORY
                        or directory_at+directory_size != offset+index):
                    raise ValueError("Unsupported or oversized vehicle ZIP directory")
                return
        index = tail.rfind(b"PK\x05\x06", 0, index)
    raise ValueError("Invalid vehicle ZIP directory")


def _read_archive(archive):
    members = _members(archive)
    manifest = _json(_member_data(archive, members[MANIFEST_PATH]))
    fields = {"format", "version", "name", "mod_id", "runtime", "model", "audio"}
    if not isinstance(manifest, dict) or set(manifest) - {"thumbnail", "rig", "listing"} != fields or manifest["format"] != FORMAT:
        raise ValueError("Invalid vehicle package manifest")
    if type(manifest["version"]) is not int or manifest["version"] != VERSION:
        raise ValueError("Unsupported vehicle package version")
    _metadata(manifest["name"], manifest["mod_id"], manifest["runtime"])
    audio_records = manifest["audio"]
    if not isinstance(audio_records, dict) or not set(audio_records) <= AUDIO_TARGETS.keys():
        raise ValueError("Manifest contains an unsupported audio clip")
    desired = {MANIFEST_PATH, MODEL_PATH, *(f"audio/{name}" for name in audio_records)}
    if "thumbnail" in manifest:
        desired.add(THUMBNAIL_PATH)
    rig_member = _rig_member(manifest["mod_id"], manifest["runtime"])
    if ("rig" in manifest and rig_member is None
            or "rig" not in manifest and rig_member is not None and manifest["mod_id"] != EC530EL_ID):
        raise ValueError("The rig must match the vehicle runtime")
    if "rig" in manifest:
        desired.add(rig_member)
    if desired != members.keys():
        raise ValueError("Manifest and ZIP entries disagree")
    model = _read_payload(archive, members, manifest["model"], MODEL_PATH)
    if manifest["mod_id"] == Q52_ID and manifest["model"]["sha256"] != Q52_MODEL_SHA256:
        raise ValueError("The Q52 cab and linkage require the matching Dunfell model")
    if manifest["mod_id"] == JD50G_ID:
        # Check the original package digest above. The compatibility fit is
        # limited to one known GLB hash. Validate the actual runtime bytes.
        from Steam01410.jd50g_fit import fit_model

        model = fit_model(model)
    _model_layout(model, manifest["runtime"])
    audio = {}
    for name, record in audio_records.items():
        data = _read_payload(archive, members, record, f"audio/{name}")
        _wave_clip(data, name)
        audio[name] = data
    artwork = _thumbnail(_read_payload(archive, members, manifest["thumbnail"], THUMBNAIL_PATH)) \
        if "thumbnail" in manifest else None
    if (manifest["runtime"] in (EC530EL_RUNTIME, CRANE_RUNTIME) or manifest["mod_id"] in (JD50G_ID, EWR_ID, Q52_ID)) and artwork is None:
        raise ValueError("This vehicle requires a dealer thumbnail")
    rig = _read_payload(archive, members, manifest["rig"], rig_member) if "rig" in manifest else None
    if rig is not None:
        _validate_rig(manifest["mod_id"], rig_member, rig)
    return VehiclePackage(manifest["name"], manifest["mod_id"], manifest["runtime"], model, audio, artwork, rig,
                          check_listing(manifest["listing"]) if "listing" in manifest else None)
