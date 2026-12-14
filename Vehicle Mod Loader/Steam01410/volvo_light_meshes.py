"""Read the centres of disconnected authored lamp lenses from the Volvo GLB."""

from collections import defaultdict
import json
from struct import Struct, unpack_from

_XYZ = Struct("<3f")
_INDEX = {5121: Struct("<B"), 5123: Struct("<H"), 5125: Struct("<I")}


def _rows(document, binary, accessor, decoder):
    source = document["accessors"][accessor]
    view = document["bufferViews"][source["bufferView"]]
    offset = view.get("byteOffset", 0) + source.get("byteOffset", 0)
    stride = view.get("byteStride", decoder.size)
    return [decoder.unpack_from(binary, offset + i * stride) for i in range(source["count"])]


def primitive_clusters(document, binary, primitive):
    """Weld seams within one primitive and return bounds of its connected islands."""
    position_index = primitive["attributes"]["POSITION"]
    vertices = _rows(document, binary, position_index, _XYZ)
    accessor = primitive["indices"]
    indices = _rows(document, binary, accessor, _INDEX[document["accessors"][accessor]["componentType"]])
    parent = list(range(len(vertices)))
    seen = {}

    def root(index):
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    for index, xyz in enumerate(vertices):
        key = tuple(round(value, 5) for value in xyz)
        old = seen.setdefault(key, index)
        parent[index] = old
    for i in range(0, len(indices), 3):
        face = [root(indices[i+j][0]) for j in range(3)]
        parent[face[1]] = face[0]
        parent[face[2]] = face[0]
    groups = defaultdict(list)
    for index, xyz in enumerate(vertices):
        groups[root(index)].append(xyz)
    return [{
        "vertices": len(points),
        "min": [min(p[axis] for p in points) for axis in range(3)],
        "max": [max(p[axis] for p in points) for axis in range(3)],
    } for points in groups.values()]


def glb_parts(source):
    json_size, kind = unpack_from("<I4s", source, 12)
    if kind != b"JSON":
        raise ValueError("Expected the authored Dunfell GLB JSON chunk")
    return json.loads(source[20:20+json_size]), memoryview(source)[28+json_size:]


if __name__ == "__main__":
    from pathlib import Path
    from sys import argv
    from zipfile import ZipFile

    with ZipFile(Path(argv[1])) as mod:
        doc, binary = glb_parts(mod.read("model.glb"))
    for node in doc["nodes"]:
        if node.get("name") not in {"body", "front"}:
            continue
        for primitive in doc["meshes"][node["mesh"]]["primitives"]:
            material = doc["materials"][primitive["material"]]["name"]
            if material not in {"Lights | prismatic polycarbonate", "Lights | alloy reflector",
                                "Lights | black cast nylon", "Lights | red reflector",
                                "Charcoal sealed lamp casting", "Beacon honey amber lens"}:
                continue
            print(node["name"], material)
            items = sorted(primitive_clusters(doc, binary, primitive),
                           key=lambda group: -group["vertices"])
            for item in items[:25]:
                print(item["vertices"], *[[round(value, 4) for value in item[k]]
                                            for k in ("min", "max")])
