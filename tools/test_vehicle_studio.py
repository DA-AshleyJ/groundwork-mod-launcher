"""Offline authoring round trips using the repository starter model."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/"Vehicle Mod Loader"), str(ROOT/"Vehicle Mod Loader/Steam01410")]
import vehicle_studio as studio
import vehicle_package as vp


class StudioTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.src = ROOT/"examples/starters/starter-loader.gwsvehicle"
        self.recipe = self.folder/"recipe.json"
        self.output = self.folder/"edited.gwsvehicle"
        self.data = studio.run(self.src)
        self.data.update(listing=dict(title="Yard loader", description="Test loader"), id="local-loader")

    def build(self, source=None, output=None):
        self.recipe.write_text(json.dumps(self.data))
        return studio.run(source or self.src, self.recipe, output or self.output)

    def test_listing_and_exclusive_output(self):
        self.assertTrue(self.build()["dealer"])
        result = vp.read_package(self.output)
        self.assertEqual(result.listing, self.data["listing"])
        self.assertEqual(result.model, vp.read_package(self.src).model)
        with self.assertRaises(FileExistsError):
            self.build()

    def test_single_loader_slot(self):
        from runtime.vehicle_dealer_ids import studio_loader
        self.build()
        local = vp.read_package(self.output)
        self.assertIs(studio_loader({local.mod_id:local}),local)
        with self.assertRaisesRegex(ValueError, "one wheel loader"):
            studio_loader({local.mod_id:local, "volvo-l120h":local})
        with self.assertRaisesRegex(ValueError, "shop title"):
            studio_loader({"starter-loader":vp.read_package(self.src)})

    def test_wrapped(self):
        path = self.folder/"wrapped.zip"
        with ZipFile(self.src) as original, ZipFile(path, "x") as archive:
            archive.writestr("vehicle/", b"")
            for key in original.namelist():
                archive.writestr("vehicle/"+key.upper(), original.read(key))
        self.assertTrue(studio.run(path)["notes"])
        self.assertTrue(self.build(path)["valid"])

    def test_repair_model_and_rig(self):
        draft = self.folder/"example.gwsdraft"
        self.data["names"][0] = "custom"
        self.data["rig"] = '(required_nodes: ["wheel_4"],)'
        self.build(output=draft)
        self.data = studio.run(draft)
        self.assertIn('"custom"', self.data["rig"])
        self.data["rig"] = ""
        self.data["names"][0] = "wheel_4"
        self.assertTrue(self.build(draft)["valid"])

    def test_bad_inputs(self):
        for key, value in [("fingerprint","bad"), ("runtime","low-loader"), ("listing",{"title":"bad"}),
                           ("names",["a"]*14)]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                previous = self.data[key]
                self.data[key] = value
                try:
                    self.build()
                finally:
                    self.data[key] = previous
        self.assertFalse(self.output.exists())

    def test_unsafe_zip(self):
        for i, key in enumerate(("../model.glb","MODEL.GLB","extra.exe")):
            path=self.folder/f"{i}.zip"
            with ZipFile(self.src) as source, ZipFile(path,"x") as archive:
                for filename in source.namelist():
                    archive.writestr(filename,source.read(filename))
                archive.writestr(key,b"x")
            with self.assertRaises(ValueError):
                studio.run(path)


if __name__ == "__main__":
    unittest.main()
