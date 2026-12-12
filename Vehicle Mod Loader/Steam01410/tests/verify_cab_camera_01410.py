"""Check the shared runtime and camera against disposable, synthetic seats."""

import ctypes as c
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory

import pefile


def check_hooks(exe):
    """Check both call sites, their unwind frames and the exact resume points."""
    with pefile.PE(str(exe), fast_load=True) as image:
        ex = image.OPTIONAL_HEADER.DATA_DIRECTORY[3]
        frames = {a: (b, u) for a, b, u in struct.iter_unpack(
            "<III", image.get_data(ex.VirtualAddress, ex.Size))}
        for site in (0x448476A, 0x4484FAB):
            op, delta = struct.unpack("<Bi", image.get_data(site, 5))
            assert op == 0xe9, f"Missing camera route at {site:#x}"
            thunk = site + 5 + delta
            end, unwind = frames[thunk]
            assert image.get_data(unwind, 3) == b"\x21\x07\x02"
            assert struct.unpack("<I", image.get_data(unwind + 8, 4))[0] == 0x4480000
            # Dealer code retains its reference literals after the final jump.
            block = image.get_data(thunk, end - thunk)
            assert any(block[i] == 0xe9 and
                       thunk + i + 5 + struct.unpack_from("<i", block, i + 1)[0] == site + 8
                       for i in range(len(block) - 4)), f"Incorrect resume at {site:#x}"


def check_profiles(folder, scratch):
    settings = scratch / "Groundwork Cab Camera" / "Profiles.ini"
    settings.parent.mkdir()
    initial = (b"[Cab]\r\nmod-volvo-ec530el=-1 -5 5 76\r\nmod-volvo-ec950el=5 1 -1 82\r\n"
               b"mod-liebherr-ltm1050=0 3 -2 79\r\nmod-liebherr-ltm1050-operator=2 4 0 83\r\n"
               b"mod-scania-xt-6x4=999 0 0 80\r\nstock-18=-7 0 0 81\r\n")
    settings.write_bytes(initial)
    module = c.WinDLL(str(folder / "GroundworkCabCamera.dll"))
    panel = c.WinDLL(str(folder / "GroundworkCranePanel.dll"))
    camera = module.CabCamera
    camera.argtypes = [c.c_void_p, c.c_void_p, c.POINTER(c.c_float), c.c_uint]
    camera.restype = None
    cycle = panel.GroundworkCraneCycleOperatorCab
    cycle.argtypes = [c.c_void_p, c.c_void_p, c.c_uint]
    cycle.restype = c.c_int
    world = c.create_string_buffer(0x3300)
    entries = [(25, "runtime-spawn-1-volvo-ec530el"), (25, "runtime-spawn-4-volvo-ec950el"),
               (25, "runtime-spawn-6-volvo-ec530el"), (20, "runtime-spawn-3-liebherr-ltm1050"),
               (18, "runtime-spawn-0-scania-xt-6x4"), (18, "tt-64")]
    fleet = c.create_string_buffer(0x620 * len(entries))
    struct.pack_into("<QQ", world, 0x2e50, c.addressof(fleet), len(entries))
    names = [c.create_string_buffer(name.encode()) for _, name in entries]
    for n, (kind, _) in enumerate(entries):
        struct.pack_into("<QQ", fleet, 0x620*n + 8, c.addressof(names[n]), len(names[n].value))
        fleet[0x620*n + 0x616] = kind

    native = (1, 2, 3, 80)

    def verify(n, expected, mode=2, foot=False):
        world[0x31b3] = mode
        world[0x100c] = int(foot)
        vehicle = c.addressof(fleet) + 0x620*n
        eye = (c.c_float*3)(1, 2, 3)
        fov = c.c_float(math.radians(80))
        camera(world, vehicle, eye, 0)
        camera(world, vehicle, c.byref(fov), 1)
        actual = tuple(round(x, 3) for x in [*eye, math.degrees(fov.value)])
        assert actual == expected, (n, actual, expected)
        return vehicle

    verify(0, (1.01, 1.95, 3.05, 76))
    verify(1, (.95, 2.01, 2.99, 82))
    verify(2, (1.01, 1.95, 3.05, 76))
    verify(2, native, mode=1)
    verify(2, native, foot=True)
    verify(4, native)  # Invalid setting falls back to the native view.
    verify(5, (1.07, 2, 3, 81))
    verify(len(entries), native)
    driver = (1, 2.03, 2.98, 79)
    crane = verify(3, driver)
    assert cycle(world, crane, 2) == 1
    verify(3, (.98, 2.04, 3, 83))
    verify(3, (.98, 2.04, 3, 83))
    assert cycle(world, crane, 2) == 0
    verify(3, driver)
    assert settings.read_bytes() == initial


def run(exe):
    folder = exe.parent
    info = json.loads((folder / "shared.json").read_bytes())
    assert (folder / "save-profile.txt").read_text() == info["save_profile"]
    for name in ("GroundworkCabCamera.dll", "GroundworkCranePanel.dll"):
        digest = sha256((folder / name).read_bytes()).hexdigest()
        assert digest == info["native_sha256"][name] == info["sidecar_sha256"][name]
    check_hooks(exe)
    old = os.environ.get("LOCALAPPDATA")
    with TemporaryDirectory() as scratch:
        try:
            os.environ["LOCALAPPDATA"] = scratch
            check_profiles(folder, Path(scratch))
        finally:
            if old is None:
                del os.environ["LOCALAPPDATA"]
            else:
                os.environ["LOCALAPPDATA"] = old
    print("PASS shared cab camera routes, independent crane seats, offsets, FOV and native fallback")


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve())
