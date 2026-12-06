"""Adapt the authored MAN body geometry to the stock detachable-deck render node."""

import json
import math
from struct import Struct, pack, unpack_from

_VEC3 = Struct("<3f")
_VEC4 = Struct("<4f")
_FRAME_SHIFT = .180 - .09088485 - .515
_BODY_BIND_XYZW = (.019115714356303215, 0.0, 0.0, .9998173117637634)
_BODY_BIND_AXLE = (0.0, .515 + _FRAME_SHIFT, -.83)
# Phase zero of the authored MAN roller-axle motion table, after the
# native 0.1.4.8 gooseneck datums were reconciled to the MAN chassis.
_TRANSPORT_AXLE = (0.0, .9115999341011047, 6.009101867675781)


def _rotate(xyz, rotation):
    x, y, z = xyz
    qx, qy, qz, qw = rotation
    tx, ty, tz = 2 * (qy * z - qz * y), 2 * (qz * x - qx * z), 2 * (qx * y - qy * x)
    return (
        x + qw * tx + qy * tz - qz * ty,
        y + qw * ty + qz * tx - qx * tz,
        z + qw * tz + qx * ty - qy * tx,
    )


def mounted_fit():
    """Convert the parked model bind to the native deck's loaded position."""
    x, y, z, w = _BODY_BIND_XYZW
    alignment = (-x, -y, -z, w)
    origin = _rotate(_BODY_BIND_AXLE, alignment)
    delta = tuple(a - b for a, b in zip(_TRANSPORT_AXLE, origin))
    return alignment, delta


def _bake(doc, binary, accessor_index, attribute, node):
    accessor = dict(doc["accessors"][accessor_index])
    view = doc["bufferViews"][accessor["bufferView"]]
    vector = _VEC4 if attribute == "TANGENT" else _VEC3
    if (accessor["componentType"] != 5126 or accessor.get("sparse")
            or view["buffer"] != 0 or accessor["type"] != f"VEC{vector.size // 4}"):
        raise ValueError("Unexpected authored body vertex format")
    translation = node.get("translation", (0, 0, 0))
    rotation = node.get("rotation", (0, 0, 0, 1))
    start = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
    stride = view.get("byteStride", vector.size)
    data = bytearray()
    high, low = [-math.inf] * 3, [math.inf] * 3
    for i in range(accessor["count"]):
        values = vector.unpack_from(binary, start + i * stride)
        xyz = _rotate(values[:3], rotation)
        if attribute == "POSITION":
            xyz = tuple(v + t for v, t in zip(xyz, translation))
            xyz = (xyz[0], xyz[1] + _FRAME_SHIFT, xyz[2])
            low = [min(a, b) for a, b in zip(low, xyz)]
            high = [max(a, b) for a, b in zip(high, xyz)]
        data.extend(vector.pack(*xyz, *values[3:]))
    binary.extend(bytes((-len(binary)) % 4))
    accessor["bufferView"] = len(doc["bufferViews"])
    accessor["byteOffset"] = 0
    if attribute == "POSITION":
        accessor["min"], accessor["max"] = low, high
    else:
        accessor.pop("min", None)
        accessor.pop("max", None)
    doc["bufferViews"].append({
        "buffer": 0, "byteOffset": len(binary), "byteLength": len(data), "target": 34962,
    })
    binary.extend(data)
    doc["accessors"].append(accessor)
    return len(doc["accessors"]) - 1


def body_model(source, slots):
    """Keep the exact authored body material/UVs with stock rig-addressable root geometry."""
    json_size, chunk = unpack_from("<I4s", source, 12)
    binary_size, binary_chunk = unpack_from("<I4s", source, 20 + json_size)
    if chunk != b"JSON" or binary_chunk != b"BIN\x00" or 28 + json_size + binary_size != len(source):
        raise ValueError("Expected a single-buffer body GLB")
    doc = json.loads(source[20:20 + json_size])
    binary = bytearray(source[28 + json_size:])
    nodes = {n["name"]: n for n in doc["nodes"]}
    root = nodes["Lowboy_Trailer"]
    parts = [nodes[f"Lowboy_Trailer_ArmAnim{i:02}"] for i in slots]
    axle_node = parts[0]
    if (math.dist(axle_node["rotation"], _BODY_BIND_XYZW) > 1e-6
            or math.dist(axle_node["translation"], (0, .515, -.83)) > 1e-6):
        raise ValueError("The authored body axle no longer matches the dock fit")
    primitives = []
    for node in parts:
        if any(k in node for k in ("matrix", "children", "scale", "skin")):
            raise ValueError("Unexpected authored MAN body transform")
        for source_primitive in doc["meshes"][node["mesh"]]["primitives"]:
            primitive = dict(source_primitive)
            attributes = dict(primitive["attributes"])
            for attribute in ("POSITION", "NORMAL", "TANGENT"):
                if attribute in attributes:
                    attributes[attribute] = _bake(doc, binary, attributes[attribute], attribute, node)
            primitive["attributes"] = attributes
            primitives.append(primitive)
    doc["meshes"].append({"name": "MAN detachable body", "primitives": primitives})
    root["mesh"] = len(doc["meshes"]) - 1
    native_nodes = [n for n in doc["nodes"] if not n["name"].startswith("Lowboy_Trailer_ArmAnim")]
    doc["nodes"] = native_nodes
    doc["scenes"] = [{"name": "MAN detachable body", "nodes": list(range(len(native_nodes)))}]
    doc.pop("animations", None)
    doc["buffers"][0]["byteLength"] = len(binary)
    metadata = json.dumps(doc, separators=(",", ":")).encode()
    metadata += b" " * (-len(metadata) % 4)
    binary.extend(bytes(-len(binary) % 4))
    return (
        pack("<4sII", b"glTF", 2, 28 + len(metadata) + len(binary))
        + pack("<I4s", len(metadata), b"JSON")
        + metadata
        + pack("<I4s", len(binary), b"BIN\0")
        + binary
    )
