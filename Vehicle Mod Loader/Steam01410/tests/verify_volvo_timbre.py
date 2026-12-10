"""The EC530 and EC950 share the same engine and hydraulic mix at equal demand."""
from ctypes import CDLL, POINTER, c_float, c_int, c_int16, c_size_t, c_uint, c_void_p, windll
from pathlib import Path
from shutil import copy2
from tempfile import TemporaryDirectory
import sys

RATE = 48000


def renderer(path, machine):
    lib = CDLL(str(path.resolve()))
    lib.ec950_audio_test_machine.argtypes = [c_uint]
    lib.ec950_audio_test_levels.argtypes = [c_float, c_float, c_int]
    lib.ec950_audio_render.argtypes = [POINTER(c_int16), c_size_t]
    lib.ec950_audio_test_machine(machine)

    def render(hydraulic, slew, active):
        buffer = (c_int16 * (RATE * 2))()
        lib.ec950_audio_test_levels(hydraulic, slew, active)
        lib.ec950_audio_render(buffer, len(buffer))
        return bytes(buffer)

    return lib, render


source = Path(sys.argv[1]) / "ec950_audio_test.dll"
with TemporaryDirectory() as directory:
    small = Path(directory) / "ec530_audio_test.dll"
    large = Path(directory) / "ec950_audio_test.dll"
    copy2(source, small)
    copy2(source, large)
    lib530, ec530 = renderer(small, 530)
    lib950, ec950 = renderer(large, 950)
    for stage in ((0., 0., 1), (0., 1., 1), (.4, .25, 1), (1., .7, 1), (0., 0., 0)):
        assert ec530(*stage) == ec950(*stage), f"Volvo mix differs at {stage}"
    windll.kernel32.FreeLibrary.argtypes = [c_void_p]
    assert windll.kernel32.FreeLibrary(lib530._handle)
    assert windll.kernel32.FreeLibrary(lib950._handle)

print("PASS EC530 and EC950 idle, slew, loaded hydraulics and fade share one mix.")