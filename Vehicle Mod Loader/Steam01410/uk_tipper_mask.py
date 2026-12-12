"""Restore the original UK soil surface and its opaque PNG to older tipper packs."""
from struct import unpack_from

from PTO.add_tipper_soil import NODE, dirt_png, padded, soil_model


def ensure_soil_mask(glb):
    # Both released packages are accepted. The rigged trailer predates the
    # soil node and the original cargo trailer has an RGB-only texture.
    # Build a private runtime copy after package verification.
    if NODE.encode() not in glb:
        return soil_model(glb)[0]

    from man_tipper_asset_01410 import read, write_model

    model, binary = read(glb)
    node, = (n for n in model["nodes"] if n.get("name") == NODE)
    primitive, = model["meshes"][node["mesh"]]["primitives"]
    material = model["materials"][primitive["material"]]
    texture = material["pbrMetallicRoughness"]["baseColorTexture"]["index"]
    image = model["images"][model["textures"][texture]["source"]]
    view = model["bufferViews"][image["bufferView"]]
    start, length = view["byteOffset"], view["byteLength"]
    if image["mimeType"] != "image/png" or binary[start:start+8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("Unexpected UK aggregate soil texture")
    # A single open sheet has no underside. The trailer renderer can
    # reverse winding, so use the same culling policy as the other panels.
    already_two_sided = material.get("doubleSided") is True
    material["doubleSided"] = True
    if binary[start+25] == 6:  # RGBA
        return glb if already_two_sided else write_model(model, binary)
    if (binary[start+25] != 2 or unpack_from(">II", binary, start+16) != (128, 128)
            or start + length + (-length % 4) != len(binary)):
        raise ValueError("Unexpected UK aggregate soil image layout")
    # The released RGB image was generated from the same fixed seed.
    png = dirt_png()
    binary = binary[:start] + padded(png)
    view["byteLength"] = len(png)
    model["buffers"][0]["byteLength"] = len(binary)
    return write_model(model, binary)
