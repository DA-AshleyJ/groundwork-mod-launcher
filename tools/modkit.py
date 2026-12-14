"""Build and check Groundwork packages using the launcher format contracts."""

import argparse
from codecs import BOM_UTF8
import csv
from hashlib import file_digest, sha256
import json
import math
from pathlib import Path, PurePosixPath
import re
import shutil
import sys
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "Vehicle Mod Loader")]
from vehicle_package import EWR_ID, JD50G_ID, Q52_ID, AUDIO_TARGETS, RUNTIMES, WL19_PARTS, _json, pack_vehicle, read_package, vehicle_payloads
from package_protection import is_protected
from stock_rigs import STOCK
from runtime.vehicle_dealer_ids import (
    MAN_DEALER_ID, MAN_TRAILER_DEALER_IDS, RELEASE_DEALER_IDS,
    STEAM_01410_LOADER_IDS, TIPPER_DEALER_ID, loader_offers,
)
from vehicle_man import MAN, drawbar_assets
from vehicle_tipper import PTO, TIPPER, read_addon, validate_cargo_pair

MAP = ".groundwork-simulator-map"
MANIFEST = "manifest.json"
PROJECT = "project.json"
MANIFEST_LIMIT = 65536
ID = r"[a-z0-9][a-z0-9_-]{0,63}"
ASSETS = {"Items": {"gold-table"}, "Production Facilities": {"mobile-trommel", "small-conveyor"},
          "Prefabs": None}
TOOLS = "Scripts / Tools"
LAYERS = (
    "baseHeight", "baseSurface", "baseGrass", "runtimeHeight", "runtimeSurface", "runtimeGrass",
    "protectedMask", "waterDepth", "waterVelocityX", "waterVelocityZ", "goldRichness",
    "goldDepth", "goldThickness", "goldDepthHigh", "materialSurface",
)
REQUIREMENTS = {
    "vehicle": "Vehicle needs a name, stable ID and embedded model.glb. Optional PNG thumbnail and named WAV clips.\n"
               "Required nodes in order: " + ", ".join(WL19_PARTS) + "\nRecognised WAV names: " + ", ".join(AUDIO_TARGETS),
    "map": "Map needs a version 1 export with root manifest.json and project.json, an unused map slug, "
           "grid dimensions and every file in manifest.entries. ZIP inputs must have a matching content hash.",
    "placement": "Placement needs a name, stable ID, category, target map slug and 1–512 rows. "
                 "CSV columns: asset_id,x,y,z. Optional: label,heading,scale (prefabs only).",
    "tool": "A tool archive needs a version 1 Scripts / Tools manifest with name and mod_id. "
            "Add optional files for storage. Import runnable scripts directly to launch them.",
}


def fail_if_missing(names, available):
    missing = [str(name) for name in names if name not in available]
    if missing:
        raise ValueError("Missing required entries: " + ", ".join(missing))


def json_object(data, name):
    value = _json(data.removeprefix(BOM_UTF8))
    if not isinstance(value, dict):
        raise ValueError(f"{name} must be a JSON object")
    return value


def require_id(value, field, pattern=ID):
    if not isinstance(value, str) or not re.fullmatch(pattern, value):
        raise ValueError(f"{field} needs a lower-case ID using letters, digits, hyphens or underscores")


def identity(doc, field):
    require_id(doc.get(field), field)
    name = doc.get("name")
    if not isinstance(name, str) or not 1 <= len(name) <= 120 or not name.strip() or not name.isprintable():
        raise ValueError("name needs 1–120 printable characters")


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def placement_manifest(doc):
    if doc.get("format") != "groundwork-mod" or type(doc.get("version")) is not int or doc["version"] != 1:
        raise ValueError("Expected a version 1 groundwork-mod manifest")
    identity(doc, "mod_id")
    category = doc.get("category")
    if category == TOOLS:
        return
    if not isinstance(category, str) or category not in ASSETS:
        raise ValueError("Choose Items, Production Facilities, Prefabs or Scripts / Tools")
    require_id(doc.get("target_map"), "target_map")
    rows = doc.get("placements")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 512:
        raise ValueError("Provide between 1 and 512 placements")
    for index, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise ValueError(f"Placement {index} must be an object")
        asset = row.get("asset_id")
        require_id(asset, f"Placement {index} asset_id", r"[a-z0-9][a-z0-9_-]{0,79}")
        if ASSETS[category] is not None and asset not in ASSETS[category]:
            raise ValueError(f"Placement {index}: {asset} is unavailable for {category}")
        xyz = row.get("position")
        if not isinstance(xyz, list) or len(xyz) != 3 or not all(map(finite, xyz)):
            raise ValueError(f"Placement {index}: provide finite [X, Y, Z] coordinates")
        if "heading" in row and not finite(row["heading"]):
            raise ValueError(f"Placement {index}: heading must be finite radians")
        if "scale" in row and (category != "Prefabs" or not finite(row["scale"]) or not 0 < row["scale"] <= 8):
            raise ValueError(f"Placement {index}: scale is only allowed for prefabs and must be in (0, 8]")
        if "label" in row and (not isinstance(row["label"], str) or not 1 <= len(row["label"]) <= 120
                               or not row["label"].isprintable()):
            raise ValueError(f"Placement {index}: label needs 1–120 printable characters")


def csv_manifest(args):
    rows = []
    required = ("asset_id", "x", "y", "z")
    with args.source.open(encoding="utf-8-sig", newline="") as source:
        table = csv.DictReader(source, strict=True)
        fail_if_missing(required, table.fieldnames or [])
        columns = table.fieldnames
        if len(set(columns)) != len(columns) or set(columns) - set((*required, "label", "heading", "scale")):
            raise ValueError("CSV has duplicate or unrecognised columns")
        for row in table:
            try:
                if None in row or any(value is None for value in row.values()):
                    raise ValueError("column count differs from header")
                result = {"asset_id": row["asset_id"].strip(), "position": [float(row[key]) for key in "xyz"]}
                for key in ("heading", "scale"):
                    if row.get(key, "").strip():
                        result[key] = float(row[key])
                if row.get("label", "").strip():
                    result["label"] = row["label"].strip()
            except ValueError as error:
                raise ValueError(f"CSV line {table.line_num}: {error}") from error
            rows.append(result)
            if len(rows) > 512:
                raise ValueError("Provide at most 512 placements")
    return {"format": "groundwork-mod", "version": 1, "category": args.category, "name": args.name,
            "mod_id": args.id, "target_map": args.target, "placements": rows}


def safe_member(name):
    if not isinstance(name, str) or not name or any(character in name for character in ("\\", ":", "\0")):
        raise ValueError(f"Invalid archive path: {name!r}")
    if any(part in ("", ".", "..") for part in name.split("/")):
        raise ValueError(f"Invalid archive path: {name!r}")
    return name


def archive_names(archive):
    names = []
    for item in archive.infolist():
        if item.is_dir():
            safe_member(item.filename[:-1])
        else:
            names.append(safe_member(item.filename))
    if len(set(name.casefold() for name in names)) != len(names):
        raise ValueError("Archive contains duplicate filenames")
    return names


def bounded_json(opener, name, limit=MANIFEST_LIMIT):
    with opener(name) as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"{name} exceeds {limit} bytes")
    return json_object(data, name)


def encode(doc):
    data = (json.dumps(doc, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n").encode("utf-8")
    if len(data) > MANIFEST_LIMIT:
        raise ValueError(f"Manifest exceeds {MANIFEST_LIMIT} bytes")
    return data


def map_manifest(doc):
    if (doc.get("format") != "groundwork-simulator-map" or type(doc.get("formatVersion")) is not int
            or doc["formatVersion"] != 1):
        raise ValueError("Expected a version 1 Groundwork map export")
    identity(doc, "slug")
    if doc["slug"] in ("main-map", "main-map-v2"):
        raise ValueError("Use a unique map slug in place of the stock campaign slug")
    entries = doc.get("entries")
    if not isinstance(entries, dict):
        raise ValueError("Map manifest needs its entries object")
    fail_if_missing(("manifest", "project", "baseHeight", "baseSurface", "runtimeHeight", "runtimeSurface"), entries)
    if entries["manifest"] != MANIFEST or entries["project"] != PROJECT:
        raise ValueError("Map manifest and project must be at the archive root")
    names = [safe_member(name) for name in entries.values()]
    if len(set(name.casefold() for name in names)) != len(names):
        raise ValueError("Map entries reference duplicate paths")
    dims = doc.get("dimensions")
    keys = ("cellsX", "cellsZ", "pointsX", "pointsZ")
    if not isinstance(dims, dict) or any(type(dims.get(key)) is not int or dims[key] <= 0 for key in keys):
        raise ValueError("Map needs positive integer cellsX, cellsZ, pointsX and pointsZ")
    if dims["pointsX"] != dims["cellsX"] + 1 or dims["pointsZ"] != dims["cellsZ"] + 1:
        raise ValueError("Point dimensions must be one larger than cell dimensions")
    if (any(not finite(dims.get(k)) for k in ("originX", "originZ", "widthM", "lengthM"))
            or min(dims["widthM"], dims["lengthM"]) <= 0):
        raise ValueError("Map needs a finite origin and positive widthM and lengthM")
    return entries, dims


def map_content(opener, names, doc, entries, dims):
    project = bounded_json(opener, PROJECT, 64 * 1024**2)
    for field in ("id", "slug", "name", "dimensions"):
        if field in doc and project.get(field) != doc[field]:
            raise ValueError(f"Map manifest and project disagree on {field}")
    for field in ("entities", "spawns"):
        if not isinstance(project.get(field), list):
            raise ValueError(f"{PROJECT} needs an array named {field}")
    terrain = project.get("terrain")
    if terrain is not None:
        if not isinstance(terrain, dict):
            raise ValueError(f"{PROJECT} terrain must be an object")
        fail_if_missing([safe_member(value) for key, value in terrain.items() if key.endswith("Entry")], names)
    points = dims["pointsX"] * dims["pointsZ"]
    cells = dims["cellsX"] * dims["cellsZ"]
    sizes = {entries[key]: (cells * 16 if key == "materialSurface" else
                            points * 4 if entries[key].endswith(".f32") else points)
             for key in LAYERS if key in entries and entries[key].endswith((".f32", ".u8"))}
    digest = sha256()
    incorrect = []
    for name in names:
        if name == MANIFEST:
            continue
        with opener(name) as stream:
            size = 0
            for chunk in iter(lambda: stream.read(1024**2), b""):
                digest.update(chunk)
                size += len(chunk)
        if name in sizes and size != sizes[name]:
            incorrect.append(f"{name} has {size} bytes, expected {sizes[name]}")
    if incorrect:
        raise ValueError("Terrain size mismatch: " + "; ".join(incorrect))
    return digest.hexdigest()


def inspect_map(archive):
    names = archive_names(archive)
    fail_if_missing((MANIFEST, PROJECT), names)
    doc = bounded_json(archive.open, MANIFEST)
    entries, dims = map_manifest(doc)
    fail_if_missing(entries.values(), names)
    if map_content(archive.open, names, doc, entries, dims) != doc.get("contentHash"):
        raise ValueError("Map contentHash does not match the entry bytes in archive order")
    return doc["name"]


def write_new(output, extension, write, validate=None):
    if output.suffix.casefold() != extension:
        raise ValueError(f"Output must end in {extension}")
    with output.open("xb") as stream:
        try:
            write(stream)
            stream.flush()
            if validate is not None:
                validate(output)
        except BaseException:
            stream.close()
            output.unlink(missing_ok=True)
            raise


def pack_map(args):
    source = args.source.resolve()
    if source.is_dir():
        def path(name):
            file = source.joinpath(*PurePosixPath(name).parts)
            if not file.resolve().is_relative_to(source):
                raise ValueError(f"Export entry points outside the export folder: {name}")
            return file

        opener = lambda name: path(name).open("rb")
        fail_if_missing((MANIFEST, PROJECT), [name for name in (MANIFEST, PROJECT) if path(name).is_file()])
        doc = bounded_json(opener, MANIFEST)
        entries, dims = map_manifest(doc)
        fail_if_missing(entries.values(), [name for name in entries.values() if path(name).is_file()])
        ordered = [PROJECT, *(entries[key] for key in LAYERS if key in entries)]
        ordered.extend(sorted(set(entries.values()) - set(ordered) - {MANIFEST, entries.get("thumbnail")}))
        if "thumbnail" in entries:
            ordered.append(entries["thumbnail"])
        doc["contentHash"] = map_content(opener, ordered, doc, entries, dims)
        manifest_bytes = encode(doc)

        def write(stream):
            with ZipFile(stream, "w", ZIP_DEFLATED, compresslevel=4) as zip_out:
                write_member(zip_out, MANIFEST, manifest_bytes)
                for name in ordered:
                    write_file_member(zip_out, name, path(name))
    else:
        with ZipFile(source) as archive:
            inspect_map(archive)

        def write(stream):
            with source.open("rb") as archive:
                shutil.copyfileobj(archive, stream)

    if args.output:
        write_new(args.output, MAP, write, check)
    return args.output or "Map inputs ready"


def write_member(archive, name, data):
    archive.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED, compresslevel=4)


def write_file_member(archive, name, file):
    # Stable ZIP metadata keeps an unchanged author build in the same save profile.
    entry = ZipInfo(name)
    entry.compress_type = ZIP_DEFLATED
    entry.file_size = file.stat().st_size
    with file.open("rb") as source, archive.open(entry, "w") as target:
        shutil.copyfileobj(source, target)


def pack_mod(args):
    doc = csv_manifest(args) if args.command == "pack-placements" else bounded_json(
        lambda _: args.source.open("rb"), MANIFEST)
    if "runtime_role" in doc or "requires" in doc:
        raise ValueError("Native add-ons require the dedicated runtime builder")
    placement_manifest(doc)
    data = encode(doc)
    extras = getattr(args, "file", [])
    if extras and doc["category"] != TOOLS:
        raise ValueError("Extra files are supported only for library tool archives")
    names = {MANIFEST}
    for path in extras:
        if not path.is_file():
            raise ValueError(f"Missing tool file: {path}")
        if safe_member(path.name).casefold() in names:
            raise ValueError(f"Duplicate archive filename: {path.name}")
        names.add(path.name.casefold())

    def write(stream):
        with ZipFile(stream, "w", ZIP_DEFLATED, compresslevel=4) as archive:
            write_member(archive, MANIFEST, data)
            for path in extras:
                write_file_member(archive, path.name, path)

    if args.output:
        write_new(args.output, ".gwsmod", write, check)
    return args.output or f"{doc['category']} inputs ready"


def vehicle(args):
    missing = []
    for path in (args.model, args.thumbnail, args.rig):
        if path is not None and not path.is_file():
            missing.append(str(path))
    if args.audio and not args.audio.is_dir():
        missing.append(str(args.audio))
    fail_if_missing(missing, ())
    if args.audio:
        recognised = {name.casefold() for name in AUDIO_TARGETS}
        ignored = sorted(path.name for path in args.audio.iterdir() if path.name.casefold() not in recognised)
        if ignored:
            print("Skipped unrecognised audio directory entries: " + ", ".join(ignored), file=sys.stderr)
    options = dict(mod_id=args.id, runtime=args.runtime, audio_dir=args.audio, thumbnail_path=args.thumbnail, rig_path=args.rig)
    if args.normalise or args.node_map:
        from convert_assets import normalise_glb
        from vehicle_package import _bounded_file, MAX_MODEL, MAX_STOCK_MODEL
        from vehicle_nodes import apply_nodes

        if args.model.suffix.casefold() != ".glb":
            raise ValueError("Export a GLB or use convert_assets.py model for Blender and other source formats")
        limit = MAX_STOCK_MODEL if args.runtime in STOCK else MAX_MODEL
        data = _bounded_file(args.model, limit)
        if args.node_map:
            data = apply_nodes(data, args.runtime, _json(_bounded_file(args.node_map, 65536)))
        if args.normalise:
            if args.runtime not in {"wl19", "volvo-full-dash"}:
                raise ValueError("Only WL-19 loader profiles use --normalise")
            data = normalise_glb(data)
        with TemporaryDirectory() as temp:
            prepared = Path(temp) / "model.glb"
            prepared.write_bytes(data)
            return pack_vehicle_input(args, prepared, options)
    return pack_vehicle_input(args, args.model, options)


def pack_vehicle_input(args, model, options):
    if args.output:
        return pack_vehicle(args.output, args.name, model, **options)
    vehicle_payloads(args.name, model, **options)
    return "Vehicle inputs ready"


def check(path):
    extension = path.suffix.casefold()
    if extension == ".gwsvehicle":
        return read_package(path).name
    if extension == ".gwsmod" and is_protected(path):
        return read_addon(path).metadata["name"]
    if extension in (MAP, ".gwsmod"):
        with ZipFile(path) as archive:
            if extension == MAP:
                return inspect_map(archive)
            fail_if_missing((MANIFEST,), archive_names(archive))
            doc = bounded_json(archive.open, MANIFEST)
            if not doc.get("runtime_role"):
                placement_manifest(doc)
                bad_entry = archive.testzip()
                if bad_entry is not None:
                    raise ValueError(f"ZIP integrity check failed for {bad_entry}")
                return doc["name"]
        return read_addon(path).metadata["name"]
    if extension in (".exe", ".cmd", ".bat", ".ps1") and path.is_file() and path.stat().st_size:
        return f"Direct-import tool: {path.name}"
    raise ValueError(f"Unsupported package or missing runnable tool: {path}")


def release_vehicle_ids(args):
    loaders = {}
    addons = {}
    fingerprints = {}
    for path in args.paths:
        extension = path.suffix.casefold()
        if extension == ".gwsvehicle":
            package = read_package(path)
            mod_id = package.mod_id
            loaders[mod_id] = package
        elif extension == ".gwsmod":
            addon = read_addon(path)
            mod_id = addon.metadata["mod_id"]
            addons[mod_id] = addon
        else:
            raise ValueError(f"Expected a vehicle or vehicle dependency package: {path}")
        if mod_id in fingerprints:
            raise ValueError(f"Duplicate mod ID: {mod_id}")
        with path.open("rb") as stream:
            fingerprints[mod_id] = file_digest(stream, "sha256").hexdigest()

    if TIPPER in addons:
        if PTO not in addons:
            raise ValueError("Include Groundwork PTO with the UK Aggregate Tipper")
        validate_cargo_pair(addons[TIPPER], addons[PTO])

    if args.game_version == "0.1.4.10":
        actual = steam_01410_dealer_ids(loaders, addons)
    else:
        if PTO in addons and TIPPER not in addons:
            raise ValueError("Include both UK Aggregate Tipper and Groundwork PTO")
        actual = legacy_dealer_ids(loaders, addons)
    return json.dumps({"dealer_ids": actual, "package_sha256": fingerprints},
                      indent=2, sort_keys=True)


def legacy_dealer_ids(loaders, addons):
    actual = loader_offers(loaders)
    for mod_id, dealer_id in actual.items():
        reserved_id = RELEASE_DEALER_IDS.get(mod_id)
        if reserved_id is None:
            raise ValueError(f"{mod_id} has no reserved release dealer ID")
        if dealer_id != reserved_id:
            raise ValueError(f"{mod_id} gets dealer ID {dealer_id} in this loadout; expected {reserved_id}")
    if TIPPER in addons:
        actual[TIPPER] = TIPPER_DEALER_ID
    return actual


def steam_01410_dealer_ids(loaders, addons):
    from runtime.vehicle_dealer_ids import DADA_DEALER_ID
    loaders=dict(loaders)
    dada=loaders.pop("dada-low-loader",None)
    if dada and dada.runtime != "stock-platform-trailer":
        raise ValueError("The Dada Low Loader requires the platform trailer rig.")
    routes = [STOCK[p.runtime][0] for p in loaders.values() if p.runtime in STOCK and p.mod_id not in (JD50G_ID, Q52_ID, EWR_ID)]
    if len(set(routes)) != len(routes):
        raise ValueError("Select only one replacement per stock vehicle type.")
    loaders = {key: p for key, p in loaders.items() if p.runtime not in STOCK or key in (JD50G_ID, Q52_ID, EWR_ID)}
    unsupported = sorted(loaders.keys() - STEAM_01410_LOADER_IDS.keys())
    if unsupported:
        raise ValueError("No Steam 0.1.4.10 dealer slot reserved for " + ", ".join(unsupported))
    if "scania-xt-6x4" in loaders and not loaders["scania-xt-6x4"].rig:
        raise ValueError("The Scania XT package requires its articulated tractor rig")
    machines = {mod_id: STEAM_01410_LOADER_IDS[mod_id] for mod_id in loaders}
    trailers = {TIPPER: TIPPER_DEALER_ID} if TIPPER in addons else {}
    if dada:
        trailers[dada.mod_id] = DADA_DEALER_ID
    if MAN in addons:
        if drawbar_assets(addons[MAN].payloads) is None:
            raise ValueError("The MAN package needs the drawbar assets for Steam 0.1.4.10")
        machines[MAN] = MAN_DEALER_ID
        trailers.update(MAN_TRAILER_DEALER_IDS)
    if len(set(machines.values())) != len(machines) or len(set(trailers.values())) != len(trailers):
        raise ValueError("Two active offers have the same dealer ID in a category")
    return machines | trailers


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    inspect = commands.add_parser("inspect-vehicle", help="suggest stock node matches without editing the GLB")
    inspect.add_argument("--runtime", choices=["wl19", *STOCK], required=True)
    inspect.add_argument("model", type=Path)
    preview = commands.add_parser("preview-vehicle", help="write a bounded 3D node preview")
    preview.add_argument("--output", type=Path, required=True)
    preview.add_argument("model", type=Path)
    editor = commands.add_parser("map-studio", help="read and export Mod Studio worksites")
    editor.add_argument("source", type=Path)
    editor.add_argument("--stock", type=Path, required=True)
    editor.add_argument("--folder", type=Path, required=True)
    editor.add_argument("--output", type=Path)
    studio = commands.add_parser("studio", help="inspect, repair or build a vehicle")
    studio.add_argument("source", type=Path)
    studio.add_argument("--recipe", type=Path)
    studio.add_argument("--output", type=Path)
    requirements = commands.add_parser("requirements", help="list required inputs")
    requirements.add_argument("category", choices=REQUIREMENTS)
    verify = commands.add_parser("check", help="validate existing packages")
    verify.add_argument("paths", type=Path, nargs="+")
    release_ids = commands.add_parser("check-vehicle-ids", help="verify release dealer IDs and print package hashes")
    release_ids.add_argument("paths", type=Path, nargs="+")
    release_ids.add_argument("--game-version", choices=("0.1.4.8", "0.1.4.10"), default="0.1.4.8",
                             help="Steam build to check (defaults to 0.1.4.8 for legacy scripts)")
    for command, description in (
        ("pack-vehicle", "validate vehicle model, rig, thumbnail and audio"),
        ("pack-map", "validate or package a map export folder or ZIP"),
        ("pack-mod", "validate or pack a JSON placement or tool manifest"),
        ("pack-placements", "build a placement package from CSV"),
    ):
        action = commands.add_parser(command, help=description)
        action.add_argument("model" if command == "pack-vehicle" else "source", type=Path)
        action.add_argument("-o", "--output", type=Path, help="new archive path; omit to check inputs only")
        if command in ("pack-vehicle", "pack-placements"):
            action.add_argument("--name", required=True)
            action.add_argument("--id", required=True)
        if command == "pack-vehicle":
            action.add_argument("--node-map", type=Path, help="reviewed GLB node assignments")
            action.add_argument("--normalise", action="store_true", help="put GLB parts in WL-19 order before validation")
            action.add_argument("--audio", type=Path)
            action.add_argument("--thumbnail", type=Path)
            action.add_argument("--rig", type=Path)
            action.add_argument("--runtime", choices=sorted(RUNTIMES), default="wl19")
        elif command == "pack-placements":
            action.add_argument("--category", choices=ASSETS, required=True)
            action.add_argument("--target", required=True)
        elif command == "pack-mod":
            action.add_argument("--file", type=Path, action="append", default=[])
    args = parser.parse_args(argv)
    if args.command == "requirements":
        print(REQUIREMENTS[args.category])
        return 0
    errors = (OSError, ValueError, OverflowError, csv.Error, BadZipFile, RuntimeError, NotImplementedError)
    if args.command == "map-studio":
        from map_studio import run as map_editor
        try:
            print(map_editor(args))
            return 0
        except errors + (KeyError, TypeError, IndexError, EOFError, RecursionError, AttributeError) as error:
            print(f"Map editor: {error}", file=sys.stderr)
            return 1
    if args.command == "studio":
        from vehicle_studio import run
        try:
            print(json.dumps(run(args.source, args.recipe, args.output)))
            return 0
        except errors + (KeyError, TypeError, IndexError, EOFError, RecursionError, AttributeError) as error:
            print(f"Studio: {error}", file=sys.stderr)
            return 1
    if args.command == "check":
        failed = False
        for path in args.paths:
            try:
                print(f"OK {path}: {check(path)}")
            except errors as error:
                failed = True
                print(f"ERROR {path}: {error}", file=sys.stderr)
        return int(failed)
    if args.command == "preview-vehicle":
        from vehicle_preview import preview
        try:
            print(preview(args.model, args.output))
            return 0
        except errors as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 1
    if args.command == "inspect-vehicle":
        from vehicle_nodes import inspect_nodes
        try:
            print(json.dumps(inspect_nodes(args.model, args.runtime)))
            return 0
        except errors as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 1
    action = {"pack-vehicle": vehicle, "pack-map": pack_map, "pack-mod": pack_mod,
              "pack-placements": pack_mod, "check-vehicle-ids": release_vehicle_ids}[args.command]
    try:
        print(action(args))
    except errors as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
