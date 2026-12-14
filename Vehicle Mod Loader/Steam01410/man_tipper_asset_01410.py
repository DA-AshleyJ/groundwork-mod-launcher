
"""Keep the existing MAN body mesh geometry while exposing its authored moving parts."""
import json
from struct import pack,unpack_from

from authored_bodies import _FRAME_SHIFT,body_model

def read(data):
    magic,version,size,count,kind=unpack_from("<4sIII4s",data)
    if (magic,version,size,kind)!=(b"glTF",2,len(data),b"JSON"):
        raise ValueError("Expected the authored Tarwick body GLB")
    binary_size,kind=unpack_from("<I4s",data,20+count)
    if kind!=b"BIN\0" or 28+count+binary_size!=len(data):
        raise ValueError("Expected one Tarwick body buffer")
    return json.loads(data[20:20+count]),data[28+count:]

def write_model(model, binary, json_length=0):
    metadata=json.dumps(model,separators=(",",":")).encode()
    metadata+=b" "*(max(json_length,len(metadata)+(-len(metadata)%4))-len(metadata))
    return (pack("<4sII",b"glTF",2,28+len(metadata)+len(binary))
            +pack("<I4s",len(metadata),b"JSON")+metadata
            +pack("<I4s",len(binary),b"BIN\0")+binary)


def _tipper_anchor(model, binary):
    # The native K440 splitter waits for a mesh on "tipper". Its animated
    # frame is offset from the MAN chassis. Keep all visible hook primitives
    # on the chassis and bind only a non-drawing triangle to the stock frame.
    payload = pack("<18f3H2x", *([0.0] * 9), *([0.0, 1.0, 0.0] * 3), 0, 1, 2)
    start = len(binary)
    views = model["bufferViews"]
    accessors = model["accessors"]
    first = len(accessors)
    for offset, length, kind, component in ((0, 36, "VEC3", 5126),
                                             (36, 36, "VEC3", 5126),
                                             (72, 6, "SCALAR", 5123)):
        accessors.append(dict(bufferView=len(views), componentType=component, count=3, type=kind))
        views.append(dict(buffer=0, byteOffset=start + offset, byteLength=length))
    accessors[first].update(min=[0, 0, 0], max=[0, 0, 0])
    model["buffers"][0]["byteLength"] = start + len(payload)
    mesh = {"name": "MAN_TipperAnchor", "primitives": [{
        "attributes": {"POSITION": first, "NORMAL": first + 1},
        "indices": first + 2, "material": 0,
    }]}
    return mesh, binary + payload


def parked_hook_asset(source):
    model,binary=read(source)
    nodes={node["name"]:node for node in model["nodes"]}
    chassis,tipper=nodes["body"],nodes["tipper"]
    if not all(set(node)=={"name","mesh"} for node in (chassis,tipper)):
        raise ValueError("Expected the Tarwick chassis and tipper meshes in matching space")
    meshes=model["meshes"]
    hook_index=tipper["mesh"]
    hook=meshes[hook_index]
    if not hook["primitives"] or not all(model["materials"][prim["material"]]["name"].startswith("MAN_Stowed_Hook/")
               for prim in hook["primitives"]):
        raise ValueError("The Tarwick tipper slot contains geometry other than the parked hook")
    meshes[chassis["mesh"]]["primitives"].extend(hook["primitives"])
    meshes[hook_index], binary = _tipper_anchor(model, binary)
    return write_model(model,binary,unpack_from("<I",source,12)[0])


def rigged_body_model(source):
    raw,_=read(source)
    fixed,binary=read(body_model(source,(10,)))
    existing={node["name"] for node in fixed["nodes"]}
    authored={node["name"]:node for node in raw["nodes"]}
    for slot in range(11,21):
        name=f"Lowboy_Trailer_ArmAnim{slot:02d}"
        node=dict(authored[name])
        if name in existing or any(key in node for key in ("matrix","children","scale","skin")):
            raise ValueError("Unexpected authored Tarwick tipper animation part")
        x,y,z=node["translation"]
        node["translation"]=[x,y+_FRAME_SHIFT,z]
        fixed["scenes"][0]["nodes"].append(len(fixed["nodes"]))
        fixed["nodes"].append(node)
    from PTO.add_tipper_soil import soil_model
    return soil_model(write_model(fixed,binary),man=True)[0]
