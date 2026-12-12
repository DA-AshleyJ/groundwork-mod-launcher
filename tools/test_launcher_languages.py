"""Check the embedded launcher catalogue without starting Windows or the game."""
import json
import re
import unittest
from pathlib import Path

NATIVE = Path(__file__).resolve().parents[1] / "Vehicle Mod Loader" / "NativeLauncher"
ROWS = json.loads((NATIVE / "Languages.json").read_text(encoding="utf-8"))
LANGUAGES = ("en-GB", "zh-CN", "ru-RU", "es-ES", "pt-BR", "de-DE", "fr-FR", "ja-JP", "pl-PL", "ko-KR")


class LauncherLanguages(unittest.TestCase):
    def test_catalogue(self):
        codes = (NATIVE / "Localisation.cs").read_text(encoding="utf-8").split("Codes = {", 1)[1].split("};", 1)[0]
        self.assertEqual(tuple(re.findall(r'"([^"]+)"', codes)), LANGUAGES)
        self.assertEqual(len({row[0] for row in ROWS}), len(ROWS))
        for row in ROWS:
            self.assertEqual(len(row), len(LANGUAGES), row[0])
            for code, text in zip(LANGUAGES, row):
                with self.subTest(code=code, source=row[0]):
                    self.assertTrue(text.strip())
                    self.assertNotIn("\ufffd", text)
                    self.assertEqual(sorted(re.findall(r"\{[^}]+\}", text)), sorted(re.findall(r"\{[^}]+\}", row[0])))
                    self.assertEqual(text.count("\n"), row[0].count("\n"))
                    if "|*" in row[0]:
                        self.assertEqual(text.split("|")[1::2], row[0].split("|")[1::2])

    def test_literal_coverage(self):
        keys = {row[0] for row in ROWS}
        for file in NATIVE.glob("*.cs"):
            for match in re.finditer(r'L\.T\(("(?:[^"\\]|\\.)*")\)', file.read_text(encoding="utf-8")):
                self.assertIn(json.loads(match[1]), keys, file.name)
        for key in ("Normal", "Easy", "Realistic", "Creative", "Use game setting", "All mods",
                    "Vehicles", "Maps", "Items", "Prefabs", "Production Facilities", "Scripts / Tools"):
            self.assertIn(key, keys)

    def test_russian(self):
        ru = {row[0]: row[LANGUAGES.index("ru-RU")] for row in ROWS}
        self.assertEqual(ru["Play"], "Играть")
        self.assertEqual(ru["Your saves"], "Сохранения")
        for key in ("Mod studio…", "Launcher settings", "Map editor", "Install", "Uninstall"):
            self.assertRegex(ru[key], "[А-Яа-я]")


if __name__ == "__main__":
    unittest.main()
