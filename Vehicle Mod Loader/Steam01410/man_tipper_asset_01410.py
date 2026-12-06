
"""Keep the existing MAN body mesh geometry while exposing its authored moving parts."""
import json
from struct import pack,unpack_from

from authored_bodies import _FRAME_SHIFT,body_model

def read(data):
    magic,version,size,count,kind=unpack_from("<4sIII4s",data)
    if (magic,version,size,kind)!=(b"glTF",2,len(data),b"JSON"):
        raise ValueError("Expected the authored MAN body GLB")
    binary_size,kind=unpack_from("<I4s",data,20+count)
    if kind!=b"BIN\0" or 28+count+binary_size!=len(data):
        raise ValueError("Expected one MAN body buffer")
    return json.loads(data[20:20+count]),data[28+count:]

def write_model(model, binary, json_length=0):
    metadata=json.dumps(model,separators=(",",":")).encode()
    metadata+=b" "*(max(json_length,len(metadata)+(-len(metadata)%4))-len(metadata))
    return (pack("<4sII",b"glTF",2,28+len(metadata)+len(binary))
            +pack("<I4s",len(metadata),b"JSON")+metadata
            +pack("<I4s",len(binary),b"BIN\0")+binary)


def parked_hook_asset(source):
    model,binary=read(source)
    nodes={node["name"]:node for node in model["nodes"]}
    chassis,tipper=nodes["body"],nodes["tipper"]
    if not all(set(node)=={"name","mesh"} for node in (chassis,tipper)):
        raise ValueError("Expected the MAN chassis and tipper meshes in matching space")
    meshes=model["meshes"]
    hook_index=tipper["mesh"]
    hook=meshes[hook_index]
    if not all(model["materials"][prim["material"]]["name"].startswith("MAN_Stowed_Hook/")
               for prim in hook["primitives"]):
        raise ValueError("The MAN tipper slot contains geometry other than the parked hook")
    meshes[chassis["mesh"]]["primitives"].extend(hook["primitives"])
    del tipper["mesh"]
    del meshes[hook_index]
    for node in model["nodes"]:
        if node.get("mesh",-1)>hook_index:
            node["mesh"]-=1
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
            raise ValueError("Unexpected authored MAN tipper animation part")
        x,y,z=node["translation"]
        node["translation"]=[x,y+_FRAME_SHIFT,z]
        fixed["scenes"][0]["nodes"].append(len(fixed["nodes"]))
        fixed["nodes"].append(node)
    return write_model(fixed,binary)
