"""Verify recorded idle and work for both clock rates at identical demand."""
from ctypes import CDLL, POINTER, c_double, c_float, c_int, c_int16, c_size_t, c_uint
from pathlib import Path
import sys

from verify_ec950_audio import RATE, check_source


def verify(path):
    lib = CDLL(str(path.resolve()))
    lib.ec950_audio_test_machine.argtypes = [c_uint]
    lib.ec950_audio_test_levels.argtypes = [c_float, c_float, c_int]
    lib.ec950_audio_render.argtypes = [POINTER(c_int16), c_size_t]
    lib.ec950_audio_test_frame.restype = c_double
    assert lib.ec950_audio_test_recording(), "Recorded engine takes missing"
    lib.ec950_audio_test_cab(1)

    block = (c_int16 * (RATE * 2))()
    for machine, rate in ((530, 1.075), (950, 1.0)):
        lib.ec950_audio_test_machine(machine)
        for hydraulic, slew, expected in ((0., 0., "idle"), (0., 1., "work"),
                                         (.4, .25, None), (1., .7, "work")):
            lib.ec950_audio_test_levels(hydraulic, slew, 1)
            start = lib.ec950_audio_test_frame()
            lib.ec950_audio_render(block, len(block))
            delta = (lib.ec950_audio_test_frame() - start) % (RATE * 24)
            # The mixer applies up to 0.4% clock drift to each machine.
            assert abs(delta / (rate * len(block)) - 1) < .0041, machine
            assert any(block[-RATE:]), (machine, hydraulic, slew)
            if expected:
                check_source(lib, lib.ec950_audio_render, expected)
        lib.ec950_audio_test_levels(0., 0., 0)
        lib.ec950_audio_render(block, len(block))
        assert any(block[:RATE // 10]) and not any(block[-RATE:]), machine
    print("PASS EC530 and EC950 recorded idle, slew, loaded hydraulics, clock rates and fade.")


if __name__ == "__main__":
    verify(Path(sys.argv[1]) / "ec950_audio_test.dll")
