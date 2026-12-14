"""Bake the existing road-speed canvas into the Scania's physical centre LCD.

The readout follows the existing 256 x 160 dashboard layout. Only that layout's
speed digits and mph legend are visible through the instrument's UV window.
"""
import argparse
import json
import struct
import zlib
from pathlib import Path
from zipfile import ZipFile

IMAGE = "Scania road speed MPH"
LCD = "FS22 dash PainelMiolo_PainelInfos"
TAG = bytes.fromhex("142933ff182e3aff1a313dff192c3eff")
WIDTH, HEIGHT = 256, 160

def png_chunk(name, payload):
    return struct.pack(">I", len(payload)) + name + payload + struct.pack(">I", zlib.crc32(name + payload))

def encode_panel(rgba):
    width = WIDTH * 4
    scanlines = b"".join(b"\x00" + rgba[i:i+width] for i in range(0, len(rgba), width))
    hdr = struct.pack(">2I5B", WIDTH, HEIGHT, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", hdr) +
            png_chunk(b"IDAT", zlib.compress(scanlines, level=0)) + png_chunk(b"IEND", b""))

def panel_bytes(art, enabled):
    with ZipFile(art) as source:
        rgba = bytearray(source.read("dashboard-background.rgba"))
    if len(rgba) != WIDTH*HEIGHT*4:
        raise ValueError("Unexpected road-speed canvas dimensions")
    # The live consumer replaces these startup dashes on its first update.
    for left in (17, 64):
        for y in range(61, 69):
            for x in range(left, left + 29):
                pixel = 4 * (y * WIDTH+x)
                rgba[pixel:pixel+4] = bytes((196, 213, 220, 255))
    if enabled:
        rgba[:len(TAG)] = TAG
    return encode_panel(rgba)

def _parts(data):
    magic, version, total, n, kind = struct.unpack_from("<4sIIII", data)
    if (magic, version, total, kind) != (b"glTF", 2, len(data), 0x4e4f534a):
        raise ValueError("Invalid Rookden GLB header")
    doc = json.loads(data[20:20+n])
    length, kind = struct.unpack_from("<II", data, 20+n)
    if kind != 0x004e4942 or length+28+n != len(data):
        raise ValueError("Expected one embedded GLB binary buffer")
    return doc, 28+n

def set_live_speed(data, enabled, art=None):
    """Identify this LCD independently of the L120H so both can update in a fleet."""
    art = Path(art) if art else Path(__file__).with_name("volvo-dash-art.zip")
    doc, start = _parts(data)
    image = next((i for i in doc.get("images",[]) if i.get("name")==IMAGE), None)
    if image is None:
        raise ValueError("This GLB has no prepared Rookden speed display")
    view=doc["bufferViews"][image["bufferView"]]
    png=panel_bytes(art,enabled)
    if len(png)!=view["byteLength"]:
        raise ValueError("Unexpected embedded speed display layout")
    offset=start+view.get("byteOffset",0)
    if data[offset:offset+len(png)] == png:
        return data
    return data[:offset]+png+data[offset+len(png):]

def prepare_model(data, art):
    doc,start=_parts(data)
    if any(i.get("name")==IMAGE for i in doc.get("images",[])):
        return set_live_speed(data,True,art)
    raw=bytearray(data[start:start+doc["buffers"][0]["byteLength"]])
    def append_view(payload,target=None):
        raw.extend(b"\0"*(-len(raw)%4))
        view={"buffer":0,"byteOffset":len(raw),"byteLength":len(payload)}
        if target:view["target"]=target
        index=len(doc["bufferViews"]);doc["bufferViews"].append(view);raw.extend(payload)
        return index
    nodes=[n for n in doc["nodes"] if n.get("name")==LCD]
    if len(nodes)!=1:raise ValueError("Expected a single Rookden centre instrument display")
    mesh=doc["meshes"][nodes[0]["mesh"]]
    if len(mesh["primitives"])!=1:raise ValueError("Unexpected instrument primitive count")
    primitive=mesh["primitives"][0]
    pos=doc["accessors"][primitive["attributes"]["POSITION"]]
    if (pos["type"],pos["componentType"])!=("VEC3",5126):raise ValueError("Expected float instrument coordinates")
    view=doc["bufferViews"][pos["bufferView"]];origin=view.get("byteOffset",0)+pos.get("byteOffset",0)
    uvs=[]
    for i in range(pos["count"]):
        x,y,_=struct.unpack_from("<3f",raw,origin+i*view.get("byteStride",12))
        u=(x-pos["min"][0])/(pos["max"][0]-pos["min"][0])
        v=(y-pos["min"][1])/(pos["max"][1]-pos["min"][1])
        uvs.extend(((3+106*u)/WIDTH,(156-151*v)/HEIGHT))
    uvview=append_view(struct.pack("<"+"f"*len(uvs),*uvs),34962)
    primitive["attributes"]["TEXCOORD_0"]=len(doc["accessors"])
    doc["accessors"].append({"bufferView":uvview,"componentType":5126,"count":pos["count"],"type":"VEC2"})
    image_index=len(doc.setdefault("images",[]))
    doc["images"].append({"name":IMAGE,"mimeType":"image/png","bufferView":append_view(panel_bytes(art,True))})
    sampler=len(doc.setdefault("samplers",[]))
    doc["samplers"].append({"magFilter":9729,"minFilter":9729,"wrapS":33071,"wrapT":33071})
    tex=len(doc.setdefault("textures",[]));doc["textures"].append({"source":image_index,"sampler":sampler})
    primitive["material"]=len(doc["materials"])
    doc["materials"].append({"name":"Scania backlit road speed","pbrMetallicRoughness":{"baseColorTexture":{"index":tex},"metallicFactor":0,"roughnessFactor":.71},"emissiveTexture":{"index":tex},"emissiveFactor":[.8,.8,.8],"doubleSided":True})
    doc["buffers"][0]["byteLength"]=len(raw);raw.extend(b"\0"*(-len(raw)%4))
    text=json.dumps(doc,separators=(",",":"),ensure_ascii=False).encode()
    text+=b" "*(-len(text)%4)
    return struct.pack("<4sIIII",b"glTF",2,28+len(text)+len(raw),len(text),0x4e4f534a)+text+struct.pack("<II",len(raw),0x004e4942)+raw

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("model",type=Path);ap.add_argument("--art",type=Path,default=Path(__file__).with_name("volvo-dash-art.zip"));ap.add_argument("--output",type=Path,required=True);args=ap.parse_args()
    final=prepare_model(args.model.read_bytes(),args.art)
    temp=args.output.with_name(args.output.name+".speed-tmp")
    temp.write_bytes(final);temp.replace(args.output)
