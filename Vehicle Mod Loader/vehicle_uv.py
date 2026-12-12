"""Check texture coordinates in a parsed glTF document before building a vehicle."""


def _object(value):
    if not isinstance(value, dict):
        raise ValueError("Expected an object in the glTF material or mesh layout.")
    return value


def _items(obj, key):
    values = _object(obj).get(key, [])
    if not isinstance(values, list):
        raise ValueError(f"Expected a glTF {key} array.")
    return values


def _bindings(material, index):
    name = material.get("name")
    label = f"Material {index}"
    if isinstance(name, str) and name:
        label += f" {name[:48]!r}"
    blocks = [("", material), ("", material.get("pbrMetallicRoughness", {}))]
    for key, block in _object(material.get("extensions", {})).items():
        blocks.append((f"{key}.", block))
    for prefix, block in blocks:
        for slot, info in _object(block).items():
            if not isinstance(slot, str) or not slot.endswith("Texture"):
                continue
            where = f"{label} {prefix}{slot}"
            if not isinstance(info, dict):
                raise ValueError(f"{where} needs a texture binding. Re-export or remove the texture.")
            extensions = _object(info.get("extensions", {}))
            transform = _object(extensions.get("KHR_texture_transform", {}))
            original = info.get("texCoord", 0)
            override = transform.get("texCoord", original)
            # Even an overridden base value must be a legal index in the GLB.
            for uv in (original, override):
                if type(uv) is not int or not 0 <= uv <= 0xFFFFFFFF:
                    value = repr(uv)[:24] if type(uv) in (int, float, bool, str) else "invalid"
                    raise ValueError(
                        f"{where} has invalid texCoord {value}. "
                        "Select an exported UV set (0 or higher) or remove the texture."
                    )
            yield where, f"TEXCOORD_{override}"


def validate_texture_uvs(document: dict) -> None:
    """Raise ValueError for invalid texture UV selectors or absent primitive UV sets."""
    bindings = [tuple(_bindings(_object(mat), i)) for i, mat in enumerate(_items(document, "materials"))]
    for mesh_id, mesh in enumerate(_items(document, "meshes")):
        for prim_id, prim in enumerate(_items(mesh, "primitives")):
            where = f"mesh {mesh_id}, primitive {prim_id}"
            attrs = _object(_object(prim).get("attributes", {}))
            materials = [prim["material"]] if "material" in prim else []
            extensions = _object(prim.get("extensions", {}))
            variants = extensions.get("KHR_materials_variants", {})
            materials.extend(_object(m).get("material") for m in _items(variants, "mappings"))
            for index in materials:
                if type(index) is not int or not 0 <= index < len(bindings):
                    raise ValueError(f"Invalid material reference on {where}. Reassign the material.")
                for label, uv in bindings[index]:
                    accessor = attrs.get(uv)
                    if type(accessor) is not int or accessor < 0:
                        raise ValueError(
                            f"{label} needs {uv} on {where}. "
                            "Export that UV set, choose an existing one or remove the texture."
                        )
