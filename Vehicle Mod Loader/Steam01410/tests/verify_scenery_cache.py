"""Exercise the worksite scenery cache without Steam, package keys or live saves."""

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
from struct import pack
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import camera_scenery_01410 as scenery


class SceneryCacheTest(unittest.TestCase):
    def test_lifecycle(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "worksite.zip"
            library = root / "library"
            with ZipFile(source, "w") as archive:
                archive.writestr("manifest.json", json.dumps({"entries": {
                    "project": "project.json", "baseHeight": "height.bin", "baseSurface": "surface.bin",
                }}))
                archive.writestr("project.json", json.dumps({"entities": [], "dimensions": {
                    "pointsX": 2, "pointsZ": 2, "cellSizeM": 1, "originX": 0, "originZ": 0,
                }, "surfacePalette": [{"color": "#76543A"}]}))
                archive.writestr("height.bin", pack("<4f", 0, 0, 0, 0))
                archive.writestr("surface.bin", bytes(4))

            def build():
                return scenery.worksite_scenery(source, root, library)

            expected = scenery.bake(source, root)
            self.assertEqual(build(), expected)
            cache = library / "Camera scenery"
            record, = cache.iterdir()
            with patch.object(scenery, "_bake", side_effect=AssertionError("unexpected rebuild")):
                self.assertEqual(build(), expected)

            record.write_bytes(b"incomplete")
            with ThreadPoolExecutor(3) as workers:
                self.assertEqual(list(workers.map(lambda _: build(), range(3))), [expected] * 3)
            self.assertEqual(record.read_bytes()[32:], expected)

            tree_input = root / scenery.TREE_INPUTS[0]
            tree_input.parent.mkdir(parents=True)
            tree_input.write_text('{"models":[]}', encoding="utf-8")
            self.assertEqual(build(), expected)
            self.assertEqual(len(list(cache.iterdir())), 2)
            with patch.dict(os.environ, {"GROUNDWORK_DISABLE_SCENERY_CACHE": "1"}):
                with patch.object(scenery, "bake", wraps=scenery.bake) as fallback:
                    self.assertEqual(build(), expected)
                    fallback.assert_called_once_with(source, root)


if __name__ == "__main__":
    unittest.main()
