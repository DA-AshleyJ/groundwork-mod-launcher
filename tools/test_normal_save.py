"""Private, synthetic checkpoint fixtures. Requires Windows build Python 3.14."""
from compression import zstd
from hashlib import sha256
import json
from pathlib import Path
from struct import pack
import sys
from tempfile import TemporaryDirectory
import unittest

import msgpack

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Vehicle Mod Loader"))
import normal_save as normal


def checkpoint(machine="dr-64", content=normal.CONTENT):
    data = bytearray(msgpack.packb({"magic": list(b"GRNDW001"), "format_version": 2, "baseline": normal.BASELINE}))

    def chunk(raw):
        compressed = zstd.compress(raw)
        offset = len(data)
        data.extend(compressed)
        return dict(offset=offset, length=len(compressed), decoded=len(raw), encoded=len(raw),
                    compressed_hash=sha256(compressed).digest(), raw_hash=sha256(raw).digest(), base=None)

    body = chunk(msgpack.packb(dict(
        seed=10, baseline=normal.BASELINE, session_difficulty={"level": "Easy"},
        authored_map=dict(map_id=normal.MAIN, content_hash=content), authored_fleet=dict(records=[]),
        machines=[dict(id=machine, authored_spawn_id="runtime-spawn-14-liebherr-ltm1050")],
    )))
    tile = chunk(bytes(90000))
    campaign = json.dumps(dict(map_id=normal.MAIN, version=3)).encode()
    directory = msgpack.packb(dict(version=2, baseline=normal.BASELINE, extensions={normal.CAMPAIGN: campaign},
                                   body=[body], fine=dict(tiles=[[0,0,0,tile]]), metadata=dict(saved_unix_millis=42)))
    footer = b"GWCOMMIT" + pack("<QQQ", len(data),len(directory),1) + sha256(directory).digest()
    return data + directory + footer + sha256(footer).digest(), tile["offset"]


class NormalSave(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "slot-02.groundwork-simulator"

    def test_preserve_native_identity(self):
        image, _ = checkpoint()
        self.path.write_bytes(image)
        self.assertEqual(normal.verify(self.path,"Easy")["hash"], sha256(image).hexdigest())
        self.assertEqual(self.path.read_bytes(),image)

    def test_damaged_checkpoint(self):
        image, offset = checkpoint()
        for pos in (offset, -1):
            bad = image.copy()
            bad[pos] ^= 1
            self.path.write_bytes(bad)
            with self.assertRaises(ValueError):
                normal.verify(self.path,"Easy")

    def test_incompatible(self):
        for options in ({"machine": "custom"}, {"content": "changed"}):
            self.path.write_bytes(checkpoint(**options)[0])
            with self.assertRaises(ValueError):
                normal.verify(self.path,"Easy")

    def test_cargo_and_difficulty(self):
        image, _ = checkpoint()
        self.path.write_bytes(image)
        with self.assertRaises(ValueError):
            normal.verify(self.path,"Creative")
        Path(str(self.path)+".tipper-cargo-"+sha256(image).hexdigest()+".dat").touch()
        with self.assertRaises(ValueError):
            normal.verify(self.path,"Easy")


if __name__ == "__main__":
    unittest.main()
