from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'Vehicle Mod Loader'))

from vehicle_uv import validate_texture_uvs


def model(info, *attributes):
    return {
        "materials": [{"name": "Paint", "pbrMetallicRoughness": {"baseColorTexture": info}}],
        "meshes": [{"primitives": [{"material": 0, "attributes": attrs} for attrs in attributes]}],
    }


class VehicleUVTests(unittest.TestCase):
    def test_empty_and_untextured(self):
        for doc in ({}, {"nodes": []}, {"meshes": [{"primitives": [{"attributes": {}}]}]}):
            self.assertIsNone(validate_texture_uvs(doc))
        validate_texture_uvs(model({"index": 0}, {"TEXCOORD_0": 0}))

    def test_bad_selector(self):
        for uv in (-1, True, 0.0, "0", None, [], {}, 2**32):
            with (
                self.subTest(uv=uv),
                self.assertRaisesRegex(ValueError, "Paint.*baseColorTexture.*texCoord"),
            ):
                validate_texture_uvs(model({"index": 0, "texCoord": uv}, {"TEXCOORD_0": 0}))

    def test_shared_material_requires_uvs_on_every_primitive(self):
        doc = model({"index": 0}, {"TEXCOORD_0": 0}, {"TEXCOORD_1": 1})
        with self.assertRaisesRegex(ValueError, "Paint.*TEXCOORD_0.*mesh 0, primitive 1"):
            validate_texture_uvs(doc)
        del doc["meshes"][0]["primitives"][1]["material"]
        validate_texture_uvs(doc)

    def test_extension_and_transform_override(self):
        transform = {"texCoord": 1}
        info = {"index": 0, "extensions": {"KHR_texture_transform": transform}}
        doc = model(info, {"TEXCOORD_1": 4})
        doc["materials"] = [{"extensions": {"KHR_materials_clearcoat": {"clearcoatTexture": info}}}]
        validate_texture_uvs(doc)
        transform["texCoord"] = 2
        with self.assertRaisesRegex(ValueError, "clearcoatTexture.*TEXCOORD_2"):
            validate_texture_uvs(doc)
        transform["texCoord"] = -1
        with self.assertRaisesRegex(ValueError, "clearcoatTexture.*-1"):
            validate_texture_uvs(doc)

    def test_bad_fallback_still_rejected(self):
        info = {"texCoord": -1, "extensions": {"KHR_texture_transform": {"texCoord": 0}}}
        with self.assertRaisesRegex(ValueError, "texCoord -1"):
            validate_texture_uvs(model(info, {"TEXCOORD_0": 0}))

    def test_variant(self):
        doc = model({"index": 0}, {})
        doc["meshes"][0]["primitives"][0] = {
            "attributes": {},
            "extensions": {"KHR_materials_variants": {"mappings": [{"material": 0}]}},
        }
        with self.assertRaisesRegex(ValueError, "TEXCOORD_0"):
            validate_texture_uvs(doc)

    def test_bad_containers_and_references(self):
        for doc in (
            None,
            [],
            {"meshes": None},
            {"materials": [0]},
            model(None, {}),
            {"meshes": [{"primitives": [None]}]},
            {"meshes": [{"primitives": [{"material": -1}]}]},
        ):
            with self.subTest(doc=doc), self.assertRaises(ValueError):
                validate_texture_uvs(doc)


if __name__ == "__main__":
    unittest.main()
