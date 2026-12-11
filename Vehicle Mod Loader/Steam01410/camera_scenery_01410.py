"""Bake lightweight camera scenery from the worksite's actual placed entities."""

from array import array
from hashlib import sha256
from io import BytesIO
import json
import os
from tempfile import NamedTemporaryFile
from math import isfinite
from pathlib import Path
from struct import Struct
from zipfile import ZipFile


SCENERY_FILE = "ec530_scenery.bin"
HEADER = Struct("<8sII")
INSTANCE = Struct("<7f3I")
SURFACE_HEADER = Struct("<3fII8I")
MAX_ENTITIES = 32_768
MAX_PROJECT = 64 * 1024**2
MAX_HEIGHT = 64 * 1024**2
MAX_SURFACE = 4 * 1024**2

# Silhouette, full dimensions in metres, primary and secondary RGB.
# New-tree dimensions are replaced by the installed game's model metadata.
STRUCTURES = {
    "abandoned-camp": (3, (9, 3.8, 5), 0x625846, 0x424744),
    "caravan-trailer": (4, (2.6, 3.1, 6.5), 0x8D8970, 0x474845),
    "forest-bridge": (4, (5.1, 1.2, 12), 0x655744, 0x3C362B),
    "forest-cabin": (3, (5, 4.1, 6), 0x665145, 0x373E3D),
    "megacity-buildings-decor-72": (3, (21, 6.2, 14), 0x555B59, 0x414846),
    "megacity-floor-props-07": (4, (3, 2, 6), 0x4F5753, 0x434841),
    "old-refinery": (3, (29, 10, 18), 0x666766, 0x4A5051),
    "sawmill": (3, (19, 7.2, 13), 0x796852, 0x4E5051),
    "village-abandoned-warehouse": (3, (16, 7.4, 23), 0x575D5B, 0x454A47),
    "village-old-warehouse": (3, (13, 6.5, 17), 0x777A72, 0x46504E),
    "village-gas-station": (3, (18, 5, 10), 0xABA391, 0x514442),
    "village-old-house": (3, (6.5, 5.5, 9), 0x85715A, 0x555351),
    "village-house": (3, (7, 5.3, 9.5), 0x999284, 0x5A5050),
    "watchtower": (4, (2.6, 8.4, 2.7), 0x746751, 0x4C463B),
    "wooden-pier": (4, (3.7, .6, 13), 0x695447, 0x463E34),
}


def read_member(archive, name, limit):
    member = archive.getinfo(name)
    if member.file_size > limit:
        raise ValueError(f"Camera scenery map entry exceeds the size limit: {name}")
    return archive.read(member)


TREE_INPUTS = ("models/map/new-trees/tree-pack-physics.json", "textures/trees/pine-cross-atlas.json")


def tree_models(inputs):
    dimensions = {}
    physics, atlas = inputs
    if physics is not None:
        for model in json.loads(physics)["models"]:
            dimensions[model["assetId"]] = tuple(model["dimensions"])
    if atlas is not None:
        for model in json.loads(atlas)["models"]:
            width = float(model["extent"]) * .56
            dimensions[Path(model["model"]).stem] = (width, float(model["centre"][1]) * 2, width)
    return dimensions


def scenery_shape(asset, item, trees):
    if asset.startswith(("stylized-tree-", "new-tree-type-")):
        pine = asset.startswith("stylized-tree-") or asset.startswith("new-tree-type-2-")
        palette = item.get("treePalette")
        foliage = {"cold": 0x365637, "warm": 0x62663B, "autumn": 0x8B6234}.get(palette, 0x3D5C3A)
        return (1 if pine else 2, trees.get(asset, (4.8, 9.3, 4.8)), foliage, 0x574637)
    if asset.startswith(("swiggly-leaf-bush-", "cartoon-plant-")):
        return (6, (1.2, .65, 1.1), 0x63713E, 0x3D5633)
    if asset.startswith(("rock-plus-", "stone-small-")):
        size = (.78, .6, .72) if asset.startswith("rock-plus-") else (.44, .3, .4)
        return (5, size, 0x6E6E60, 0x4B514C)
    if asset.startswith(("fence-", "megacity-floor-props-fence-")):
        return (4, (2.15, 1.28, .16), 0x665744, 0x4F4738)
    return STRUCTURES.get(asset)


def elevation(grid, dimensions, x, z):
    columns, rows = dimensions["pointsX"], dimensions["pointsZ"]
    cell = dimensions["cellSizeM"]
    u = min(columns - 1, max(0, (x - dimensions["originX"]) / cell))
    v = min(rows - 1, max(0, (z - dimensions["originZ"]) / cell))
    col, row = min(int(u), columns - 2), min(int(v), rows - 2)
    dx, dz = u - col, v - row
    a = grid[row * columns + col : row * columns + col + 2]
    b = grid[(row + 1) * columns + col : (row + 1) * columns + col + 2]
    return (a[0] * (1 - dx) + a[1] * dx) * (1 - dz) + (b[0] * (1 - dx) + b[1] * dx) * dz


def bake(map_file, assets):
    """Return an optional camera scenery layer for the currently staged map."""
    return _bake(map_file, lambda: read_tree_inputs(assets))


def read_tree_inputs(assets):
    return tuple(path.read_bytes() if path.is_file() else None for path in (assets / name for name in TREE_INPUTS))


def _bake(map_file, inputs):
    with ZipFile(map_file) as archive:
        map_info = json.loads(read_member(archive, "manifest.json", 128 * 1024))
        paths = map_info["entries"]
        project = json.loads(read_member(archive, paths.get("project", "project.json"), MAX_PROJECT))
        entities = project.get("entities", ())
        dimensions = project["dimensions"]
        raw_height = read_member(archive, paths.get("runtimeHeight") or paths["baseHeight"], MAX_HEIGHT)
        raw_surface = read_member(archive, paths.get("runtimeSurface") or paths["baseSurface"], MAX_SURFACE)
    columns, rows = dimensions["pointsX"], dimensions["pointsZ"]
    grid = array("f")
    if (type(columns) is not int or type(rows) is not int or min(columns, rows) < 2
            or not 0 < dimensions["cellSizeM"] <= 64 or len(raw_height) != columns * rows * grid.itemsize):
        raise ValueError("The camera scenery map has an invalid height grid")
    grid.frombytes(raw_height)
    if len(raw_surface) != columns * rows:
        raise ValueError("The camera scenery map has an invalid surface grid")
    palette = project.get("surfacePalette", ())
    colors = []
    for entry in palette[:8]:
        value = entry.get("color") if isinstance(entry, dict) else None
        if not isinstance(value, str) or len(value) != 7 or not value.startswith("#"):
            raise ValueError("The camera scenery map has an invalid surface palette")
        colors.append(int(value[1:], 16))
    colors.extend([0x76543A] * (8 - len(colors)))
    trees = tree_models(inputs())
    records = []
    for item in entities:
        if not isinstance(item, dict) or not isinstance(item.get("assetId"), str):
            continue
        shape = scenery_shape(item["assetId"], item, trees)
        if shape is None:
            continue
        position, scale, heading = item.get("position"), item.get("scale", 1), item.get("heading", 0)
        if (not isinstance(position, list) or len(position) != 3
                or any(type(value) not in (int, float) or not isfinite(value) for value in (*position, scale, heading))
                or not .01 <= scale <= 30 or any(abs(value) > 65_536 for value in position)):
            continue
        x, y, z = position
        if item.get("rockElevationMode") != "absolute" and item.get("stoneElevationMode") != "absolute":
            y += elevation(grid, dimensions, x, z)
        if not isfinite(y) or abs(y) > 65_536:
            continue
        kind, size, primary, secondary = shape
        width, height, depth = (min(128, value * scale) for value in size)
        tint = item.get("tintColor")
        if isinstance(tint, str) and len(tint) == 7 and tint.startswith("#"):
            try:
                primary = int(tint[1:], 16)
            except ValueError:
                pass
        records.append((x, y, z, width, height, depth, heading, kind, primary, secondary))
    if len(records) > MAX_ENTITIES:
        # Retain distinctive structures and trees before small ground cover.
        records.sort(key=lambda record: (record[7] in (5, 6), -record[4]))
        records = records[:MAX_ENTITIES]
    surface = SURFACE_HEADER.pack(dimensions["originX"], dimensions["originZ"],
                                  dimensions["cellSizeM"], columns, rows, *colors)
    return (HEADER.pack(b"GWSRCN01", 2, len(records))
            + b"".join(INSTANCE.pack(*record) for record in records)
            + surface + raw_surface)


def atomic_write(path, data):
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        name = Path(temp.name)
        try:
            temp.write(data)
            temp.close()
            os.replace(name, path)
        finally:
            temp.close()
            name.unlink(missing_ok=True)


def worksite_scenery(map_file, assets, library):
    """Cache only the 0.1.4.10 scenery layer. Vehicle selection affects the outer runtime."""
    if library is None or os.environ.get("GROUNDWORK_DISABLE_SCENERY_CACHE") == "1" or map_file.stat().st_size > MAX_PROJECT:
        return bake(map_file, assets)
    raw_map = map_file.read_bytes()
    tree_inputs = read_tree_inputs(assets)
    # Version the generator whenever its representation, palette or placement rules change.
    key = sha256(b"steam-27121279/scenery-v2" + sha256(raw_map).digest())
    for data in tree_inputs:
        key.update(b"-" if data is None else b"+" + sha256(data).digest())
    record = library / "Camera scenery" / (key.hexdigest() + ".bin")
    try:
        with record.open("rb") as stream:
            checksum = stream.read(32)
            payload = stream.read(HEADER.size + MAX_ENTITIES * INSTANCE.size + SURFACE_HEADER.size + MAX_SURFACE + 1)
        if len(payload) >= HEADER.size and checksum == sha256(key.digest() + payload).digest():
            magic, version, count = HEADER.unpack_from(payload)
            offset = HEADER.size + count * INSTANCE.size
            if (magic, version) == (b"GWSRCN01", 2) and count <= MAX_ENTITIES and len(payload) >= offset + SURFACE_HEADER.size:
                _, _, _, columns, rows, *_ = SURFACE_HEADER.unpack_from(payload, offset)
                if 2 <= columns <= 4096 and 2 <= rows <= 4096 and len(payload) == offset + SURFACE_HEADER.size + columns * rows:
                    return payload
    except OSError:
        pass
    payload = _bake(BytesIO(raw_map), lambda: tree_inputs)
    try:
        record.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(record, sha256(key.digest() + payload).digest() + payload)
    except OSError:
        pass  # A full or read-only cache still permits the original build.
    return payload
