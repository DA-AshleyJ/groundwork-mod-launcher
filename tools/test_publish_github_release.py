"""Local release asset validation; no GitHub calls."""

import json
import tempfile
import unittest
from pathlib import Path

from publish_github_release import LAUNCHER_ASSETS, expected_release_assets, verify_release_assets


class ReleaseAssetsTest(unittest.TestCase):
    def catalogue(self, directory, count):
        path = directory / "catalogue.json"
        path.write_text(json.dumps({"packages": [
            {"file": f"example-{index}.gwsvehicle"} for index in range(count)
        ]}), encoding="utf-8")
        return path

    def test_eleven_package_fleet_requires_seventeen_assets(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            expected = expected_release_assets(self.catalogue(root, 11))
            self.assertEqual(len(expected), 17)
            verify_release_assets([root / name for name in expected], expected)
            self.assertTrue(LAUNCHER_ASSETS <= expected)

    def test_missing_and_unexpected_assets_are_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            expected = expected_release_assets(self.catalogue(root, 2))
            with self.assertRaisesRegex(ValueError, "missing"):
                verify_release_assets([root / name for name in expected if name != "example-1.gwsvehicle"], expected)
            with self.assertRaisesRegex(ValueError, "extra"):
                verify_release_assets([root / name for name in expected] + [root / "unexpected.exe"], expected)

    def test_duplicate_package_filename_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / "catalogue.json"
            path.write_text(json.dumps({"packages": [{"file": "same.gwsmod"}, {"file": "same.gwsmod"}]}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate"):
                expected_release_assets(path)


if __name__ == "__main__":
    unittest.main()
