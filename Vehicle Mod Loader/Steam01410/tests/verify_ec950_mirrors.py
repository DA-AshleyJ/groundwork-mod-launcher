"""Check the fitted EC950EL side mirrors and independent instrument/rear textures."""
from io import BytesIO
import json
from math import dist
from pathlib import Path
from struct import unpack_from
import sys

from PIL import Image

steam = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(steam), str(steam.parent), str(steam.parent.parent)]
from EC530EL.mirror_bridge import EC950_LEFT_TAG, EC950_RIGHT_TAG, REAR_TAG, TAGS
from vehicle_package import read_package


def run(path):
    vehicle = read_package(Path(path))
    assert vehicle.mod_id == "volvo-ec950el"
    model = vehicle.model
    size, = unpack_from("<I", model, 12)
    doc = json.loads(model[20:20 + size])
    binary = memoryview(model)[28 + size:]
    display = json.loads(vehicle.rig)["cabin_display"]

    def view(index):
        block = doc["bufferViews"][index]
        start = block.get("byteOffset", 0)
        return binary[start:start + block["byteLength"]]

    def values(index, width, integer=False):
        item = doc["accessors"][index]
        assert item["componentType"] == (5123 if integer else 5126)
        payload = view(item["bufferView"])
        offset = item.get("byteOffset", 0)
        count = item["count"] * width
        return unpack_from(f"<{count}" + ("H" if integer else "f"), payload, offset)

    def texture(part):
        material = doc["materials"][part["material"]]
        pbr = material["pbrMetallicRoughness"]
        assert pbr["metallicFactor"] == 0 and min(material["emissiveFactor"]) > 0
        assert pbr["baseColorTexture"]["index"] == material["emissiveTexture"]["index"]
        src = doc["textures"][material["emissiveTexture"]["index"]]
        with Image.open(BytesIO(view(doc["images"][src["source"]]["bufferView"]))) as image:
            assert image.size == (256, 160) and image.mode == "RGBA"
            return image.tobytes()[:16]

    def part_at(node_name, material_name):
        node, = (n for n in doc["nodes"] if n["name"] == node_name)
        parts = doc["meshes"][node["mesh"]]["primitives"]
        found = [p for p in parts if doc["materials"][p["material"]]["name"] == material_name]
        assert len(found) == 1, (node_name, material_name, len(found))
        return found[0]

    tags = set(TAGS + (REAR_TAG,))
    for side, centre, expected in (
        ("left", (2.200339, 3.841221, 2.516039), EC950_LEFT_TAG),
        ("right", (-2.081076, 2.520867, 1.550521), EC950_RIGHT_TAG),
    ):
        part = part_at("body", f"EC950EL {side} mirror")
        tag = texture(part)
        assert tag == expected and tag not in tags
        tags.add(tag)
        attrs = part["attributes"]
        assert set(attrs) == {"POSITION", "NORMAL", "TEXCOORD_0"}
        assert values(part["indices"], 1, integer=True) == (0, 1, 2, 2, 1, 3)
        pos = values(attrs["POSITION"], 3)
        assert len(pos) == 12
        assert dist(centre, [sum(pos[i::3])/4 for i in range(3)]) < .00001
        assert abs(dist(pos[:3], pos[6:9]) - .20) < .00001
        assert abs(dist(pos[:3], pos[3:6]) - .345) < .00001
        # Upper left is +X, +Y from the driver's seat. Both lenses use a full frame.
        assert pos[0] > pos[6] and pos[1] > pos[4]
        assert values(attrs["TEXCOORD_0"], 2) == (0,0, 0,1, 1,0, 1,1)
        assert all(z < -.9 for z in values(attrs["NORMAL"], 3)[2::3])
    for label, key in (("live instrument", "instrument_tag"), ("reverse monitor", "rear_tag")):
        tag = texture(part_at("cabin", "EC950EL " + label))
        assert tag == bytes.fromhex(display[key]) and tag not in tags
        tags.add(tag)
    print("PASS EC950EL side mirror geometry, UVs, display materials and eight independent Volvo texture tags")


if __name__ == "__main__":
    run(sys.argv[1])
