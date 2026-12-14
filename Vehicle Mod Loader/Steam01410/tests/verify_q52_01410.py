"""Verify the installer-built Dunfell model, texture IDs, lights and native sidecars."""
import mmap
from pathlib import Path
import sys

import pefile

from q52_runtime_01410 import fixture_records, q52_recordings, tag_q52_mirrors
from vehicle_package import read_package


def verify(executable, package):
    model = tag_q52_mirrors(package.model)
    assert b"!GWS_DFQ52_CAB!!" in model
    assert tag_q52_mirrors(model) == model
    with executable.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as image:
        for data in (model, package.thumbnail, fixture_records(), b"models/dunq520.glb",
                     b"Q52BindVisuals", b"Q52RenderVisuals"):
            assert image.find(data) >= 0, (len(data), data[:28])
    folder = executable.parent
    # Keep the native kinds, W14 and the EX-76 transform pass used by either Fellward.
    with pefile.PE(str(executable), fast_load=True) as pe:
        ewr = (folder / "EwrWheels.dll").exists()
        assert pe.get_data(0x3C07D1B, 3) == bytes.fromhex("83f91d")
        fellward = any((folder / "assets/rigs" / f"{name}.rig.ron").is_file() for name in ("fw30x", "fw46x"))
        expected = 0x20121000 | int(ewr) | (int(fellward) << 25)
        assert pe.get_data(0x3C07D24, 5) == b"\xb8" + expected.to_bytes(4, "little")
    assert (folder / "q52.pcm").read_bytes() == q52_recordings(package)
    assert (folder / "ec530_scenery.bin").stat().st_size > 0
    with pefile.PE(str(folder / "ec530_levelling.dll")) as dll:
        exports = {symbol.name for symbol in dll.DIRECTORY_ENTRY_EXPORT.symbols}
        assert {b"Q52BindVisuals", b"Q52RenderVisuals", b"Q52LightSample", b"Q52Page"} <= exports
    print("Q52 model, mirrors, preview, lamp fixtures, six recordings, scenery and cab controller passed")


if __name__ == "__main__":
    verify(Path(sys.argv[1]), read_package(Path(sys.argv[2])))
