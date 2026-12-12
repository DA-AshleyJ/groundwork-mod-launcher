"""Give the two measured EC950EL mirror surfaces independent live display textures.

Usage: python prepare_ec950_mirrors.py source.gwsvehicle destination.gwsvehicle
The source is the original unsealed 0.10.0 vehicle. Rebuilds preserve the rig,
screens, geometry, thumbnail and all non-model archive members.
"""
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from struct import pack, unpack_from
import sys
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
from zlib import compress, crc32

SOURCE_MODEL = "6bc0924bf8560ce6eca289090f731434570d544fcb72a76fce19970f84194a6d"
TAGS = ("5c485dff5f4a60ff604b61ff614c62ff", "624562ff654765ff664866ff674967ff")


def json_bytes(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def display_texture(tag):
    """The runtime matches the first four RGBA pixels before replacing the frame."""
    def chunk(kind, data):
        return pack(">I", len(data)) + kind + data + pack(">I", crc32(kind + data))
    first = bytes.fromhex(tag)
    pixels = first + first[-4:] * (256 * 160 - 4)
    rows = b"".join(b"\0" + pixels[i:i + 1024] for i in range(0, len(pixels), 1024))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", pack(">2I5B", 256, 160, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", compress(rows, 9)) + chunk(b"IEND", b""))


def convert(model):
    if sha256(model).hexdigest() != SOURCE_MODEL:
        raise ValueError("Expected the original EC950EL 0.10.0 model")
    size, = unpack_from("<I", model, 12)
    doc = json.loads(model[20:20 + size])
    binary = bytearray(model[size + 28:])
    primitives = doc["meshes"][3]["primitives"]
    previous = next(p for p in primitives if p["material"] == 21)
    vertices = previous["attributes"]

    def append(key, value):
        doc[key].append(value)
        return len(doc[key]) - 1

    def store(payload, target=None):
        binary.extend(bytes(-len(binary) % 4))
        view = dict(buffer=0, byteOffset=len(binary), byteLength=len(payload))
        binary.extend(payload)
        if target:
            view["target"] = target
        return append("bufferViews", view)

    def geometry(key, start):
        a = doc["accessors"][vertices[key]].copy()
        a.update(count=4, byteOffset=a.get("byteOffset", 0) + start*12)
        if key == "POSITION":
            offset = doc["bufferViews"][a["bufferView"]]["byteOffset"] + a["byteOffset"]
            points = [unpack_from("<3f", binary, offset+i*12) for i in range(4)]
            a["min"], a["max"] = [list(map(fn, zip(*points))) for fn in (min, max)]
        return append("accessors", a)

    # Each quad is ordered upper left, lower left, upper right, lower right
    # from the seated driver. Keep the existing topology and exact positions.
    uv = append("accessors", dict(bufferView=store(pack("<8f", 0,0, 0,1, 1,0, 1,1), 34962),
                                 componentType=5126, count=4, type="VEC2"))
    indices = append("accessors", dict(doc["accessors"][previous["indices"]], count=6))
    for side, name in enumerate(("EC950EL left mirror", "EC950EL right mirror")):
        image = append("images", dict(name=name, mimeType="image/png",
                                     bufferView=store(display_texture(TAGS[side]))))
        texture = append("textures", dict(sampler=2, source=image))
        # Use the same emissive, non-metallic display settings as the rear monitor.
        material = deepcopy(doc["materials"][41])
        material.update(name=name, doubleSided=True)
        material["pbrMetallicRoughness"]["baseColorTexture"]["index"] = texture
        material["emissiveTexture"]["index"] = texture
        if side == 0:
            doc["materials"][21] = material
            part = previous
        else:
            part = {"material": append("materials", material)}
            primitives.append(part)
        part.update(indices=indices, attributes=dict(POSITION=geometry("POSITION", side*4),
                    NORMAL=geometry("NORMAL", side*4), TEXCOORD_0=uv))
    doc["buffers"][0]["byteLength"] = len(binary)
    binary.extend(bytes(-len(binary) % 4))
    header = json_bytes(doc)
    header += b" " * (-len(header) % 4)
    return (pack("<4s3I4s", b"glTF", 2, len(header)+len(binary)+28, len(header), b"JSON")
            + header + pack("<I4s", len(binary), b"BIN\0") + binary)


def prepare(source, target):
    with ZipFile(source) as archive:
        files = {k: archive.read(k) for k in archive.namelist()}
    manifest = json.loads(files["manifest.json"])
    if manifest["mod_id"] != "volvo-ec950el" or manifest["model"]["sha256"] != SOURCE_MODEL:
        raise ValueError("Expected an unmodified Volvo EC950EL package")
    model = files["model.glb"] = convert(files["model.glb"])
    manifest["model"].update(size=len(model), sha256=sha256(model).hexdigest())
    files["manifest.json"] = json_bytes(manifest)
    result = BytesIO()
    with ZipFile(result, "w") as archive:
        for name, data in files.items():
            entry = ZipInfo(name)
            entry.create_system = 0
            archive.writestr(entry, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    with Path(target).open("xb") as output:
        output.write(result.getbuffer())
    print(sha256(result.getbuffer()).hexdigest(), target)


if __name__ == "__main__":
    prepare(*sys.argv[1:])
