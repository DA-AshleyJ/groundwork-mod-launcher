"""Embed an original tiling dirt PNG and a raised soil surface in the tipper GLB."""
import json
import math
from pathlib import Path
import random
from struct import pack, unpack_from
import zlib

NODE = "Platform_Trailer_Ramp_7"
HIDDEN_Y = 1.416


def dirt_png():
    size = 128
    rng = random.Random(4468)
    frequency = 8
    patches = [[rng.uniform(-1, 1) for _ in range(frequency)] for _ in range(frequency)]
    pixels = bytearray()
    for y in range(size):
        pixels.append(0)
        row, ty = divmod(y, size//frequency)
        ty /= size//frequency
        following = (row+1)%frequency
        for x in range(size):
            column, tx = divmod(x, size//frequency)
            tx /= size//frequency
            right = (column+1)%frequency
            a = patches[row][column]*(1-tx)+patches[row][right]*tx
            b = patches[following][column]*(1-tx)+patches[following][right]*tx
            grain = (a*(1-ty)+b*ty)*19+rng.uniform(-12,12)
            if rng.random()<.055:
                grain += rng.uniform(15,45)
            pixels.extend((*[max(0,min(255,round(base+grain))) for base in (112,79,51)], 255))

    def chunk(name, data):
        return pack(">I",len(data))+name+data+pack(">I",zlib.crc32(name+data))

    # Keep an explicit opaque alpha mask. Some Groundwork material paths
    # reject the old RGB-only dirt image and render the soil as missing.
    return (b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",pack(">IIBBBBB",size,size,8,6,0,0,0))
            +chunk(b"IDAT",zlib.compress(pixels,9))+chunk(b"IEND",b""))


def padded(data, pad=b"\0"):
    return data+pad*((-len(data))%4)


def soil_model(glb, *, man=False):
    magic,version,total = unpack_from("<4sII",glb)
    json_size,json_kind = unpack_from("<I4s",glb,12)
    bin_offset = 20+json_size
    bin_size,bin_kind = unpack_from("<I4s",glb,bin_offset)
    assert (magic,version,total,json_kind,bin_kind)==(b"glTF",2,len(glb),b"JSON",b"BIN\0")
    assert bin_offset+8+bin_size==len(glb)
    model=json.loads(glb[20:bin_offset])
    assert len(model["buffers"])==1 and not any(n.get("name")==NODE for n in model["nodes"])
    binary=bytearray(glb[bin_offset+8:])

    def view(data, target=None):
        start=len(binary)
        binary.extend(padded(data))
        entry={"buffer":0,"byteOffset":start,"byteLength":len(data)}
        if target is not None:
            entry["target"]=target
        model["bufferViews"].append(entry)
        return len(model["bufferViews"])-1

    def accessor(items, components, kind, dtype, bytes_per_component, target, bounds=False):
        flatten=[n for item in items for n in item]
        data=pack("<"+dtype*len(flatten),*flatten)
        assert len(data)==len(items)*components*bytes_per_component
        entry={"bufferView":view(data,target),"count":len(items),"type":kind,
               "componentType":5126 if dtype=="f" else 5123}
        if bounds:
            entry.update(min=[min(col) for col in zip(*items)],max=[max(col) for col in zip(*items)])
        model["accessors"].append(entry)
        return len(model["accessors"])-1

    columns,rows=12,36
    vertices=[]
    for j in range(rows+1):
        f=j/rows
        for i in range(columns+1):
            u=i/columns
            x=(u*2-1)*(1.075-.075*abs(f*2-1)**4+.012*math.sin(f*33))
            z=-3.24+8.63*f+.017*math.sin(u*27)
            top=(math.sin(math.pi*u)*math.sin(math.pi*f))**.55
            y=.007+top*(.026+.018*math.sin(f*29+u*17)*math.sin(u*31-f*17))
            if man:
                x *= 1.02
                z = .085 + 4.78*f + .012*math.sin(u*27)
            vertices.append((x,y,z))
    indices=[]
    for j in range(rows):
        for i in range(columns):
            a=j*(columns+1)+i
            b=a+1
            c=a+columns+1
            d=c+1
            indices.extend((a,c,b,b,c,d))
    positions=accessor(vertices,3,"VEC3","f",4,34962,bounds=True)
    normals=accessor([(0,1,0)]*len(vertices),3,"VEC3","f",4,34962)
    tex=accessor([(x*.71,z*.69) for x,_,z in vertices],2,"VEC2","f",4,34962)
    faces=accessor([(i,) for i in indices],1,"SCALAR","H",2,34963)
    png=dirt_png()
    images=model.setdefault("images",[])
    images.append({"name":"Aggregate dirt","mimeType":"image/png","bufferView":view(png)})
    textures=model.setdefault("textures",[])
    textures.append({"source":len(images)-1})
    model["materials"].append({"name":"Aggregate dirt","doubleSided":True,"pbrMetallicRoughness":{
        "baseColorTexture":{"index":len(textures)-1},"metallicFactor":0,"roughnessFactor":.98}})
    model["meshes"].append({"name":"Aggregate soil surface","primitives":[{
        "attributes":{"POSITION":positions,"NORMAL":normals,"TEXCOORD_0":tex},
        "indices":faces,"material":len(model["materials"])-1}]})
    model["nodes"].append({"name":"Lowboy_Trailer_ArmAnim21" if man else NODE,"mesh":len(model["meshes"])-1,"translation":[0,-1000. if man else HIDDEN_Y,0]})
    model["scenes"][model.get("scene",0)]["nodes"].append(len(model["nodes"])-1)
    model["buffers"][0]["byteLength"]=len(binary)
    encoded=padded(json.dumps(model,separators=(",",":")).encode(),b" ")
    return (pack("<4sII",b"glTF",2,28+len(encoded)+len(binary))
            + pack("<I4s",len(encoded),b"JSON")+encoded
            + pack("<I4s",len(binary),b"BIN\0")+binary),png


def add_to_pack(source: Path,destination: Path):
    package=source.read_bytes()
    tag,offset,size=unpack_from("<8sII",package)
    assert tag==b"VOLVO001" and offset+size==len(package) and offset>=16
    model,png=soil_model(package[offset:])
    # Replace the staged hardlink without modifying the shared source asset.
    pending=destination.with_suffix(".soil.tmp")
    with pending.open("xb") as stream:
        stream.write(pack("<8sII",tag,offset,len(model))+package[16:offset]+model)
    pending.replace(destination)
    return png
