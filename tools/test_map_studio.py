"""Offline checks for the new map wizard and terrain export."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from zipfile import ZipFile
import json

import map_studio as studio


class MapStudioTests(TestCase):
    starter = Path(__file__).resolve().parents[1] / "examples/starters/starter-worksite.groundwork-simulator-map"

    def make(self, folder, shape, seed=51, width=128):
        folder.mkdir()
        spec = dict(name="Test pit", slug="draft-test", shape=shape, surface=0,
                    width=width, length=64, seed=seed, relief=18)
        (folder/"create.json").write_text(json.dumps(spec), encoding="utf8")
        with ZipFile(self.starter) as source:
            return studio.generate(source, *studio.load(source), folder)

    def test_presets_and_spawn_pad(self):
        with TemporaryDirectory() as root:
            for shape in range(4):
                with self.subTest(shape=shape), ZipFile(self.make(Path(root)/str(shape), shape)) as source:
                    meta, doc, _ = studio.load(source)
                    heights = studio.floats(source.read(meta["entries"]["runtimeHeight"]))
                    self.assertEqual(len(heights), 129*65)
                    self.assertEqual(max(heights) == min(heights), shape == 0)
                    self.assertEqual(doc["spawns"][0]["vehicleSpawnId"], doc["spawns"][1]["id"])
                    for spawn in doc["spawns"]:
                        x, _, z = spawn["position"]
                        self.assertEqual(heights[(z+32)*129+x+64], 0)

    def test_deterministic_and_bounded(self):
        with TemporaryDirectory() as root:
            heights = []
            for i, seed in enumerate((1, 1, 2)):
                with ZipFile(self.make(Path(root)/str(i), 1, seed)) as source:
                    heights.append(source.read("terrain/runtime-height.f32"))
            self.assertEqual(heights[0], heights[1])
            self.assertNotEqual(heights[1], heights[2])
            with self.assertRaises(ValueError):
                self.make(Path(root)/"oversize", 1, width=4096)

    def test_reopen_edited_map(self):
        with TemporaryDirectory() as root:
            folder = Path(root)
            dest = folder/("edited"+studio.MAP)
            with ZipFile(self.make(folder/"original", 2)) as source:
                meta, doc, names = studio.load(source)
                entries = meta["entries"]
                edits = dict(digest=meta["contentHash"], name="Field trial", slug="field-trial",
                             moves=[], removed=[], adds=[dict(asset="forest-cabin", label="Office",
                                 x=12, y=0, z=3, angle=1.5, scale=1)])
                (folder/"edits.json").write_text(json.dumps(edits), encoding="utf8")
                ground = bytearray(source.read(entries["runtimeSurface"]))
                ground[0] = 2
                (folder/"surface.bin").write_bytes(ground)
                heights = studio.floats(source.read(entries["runtimeHeight"]))
                heights[1] += 1
                (folder/"edited.bin").write_bytes(heights.tobytes())
                studio.save(source, meta, doc, names, {"forest-cabin": ("Prefabs", {})}, folder, dest)
            with ZipFile(dest) as saved:
                meta, doc, _ = studio.load(saved)
                self.assertEqual(doc["entities"][0]["position"], [12,0,3])
                self.assertEqual(doc["entities"][0]["rotation"][1], 1.5)
                for key in ("baseSurface", "runtimeSurface"):
                    self.assertEqual(saved.read(entries[key]), ground)
                self.assertEqual(saved.read(entries["materialSurface"])[:4], b"\x02"*4)
                self.assertEqual(saved.read(entries["runtimeGrass"])[0], 0)
                for key in ("baseHeight", "runtimeHeight"):
                    self.assertEqual(saved.read(entries[key]), heights.tobytes())


if __name__ == "__main__":
    main()
