"""Render three minutes of original EC950 sound and check continuous buffer seams."""

import ctypes as C
from math import sqrt
from pathlib import Path
import sys
import wave
from struct import unpack


RATE = 48000
BLOCK = 4096


def run(library, destination):
    dll = C.WinDLL(str(Path(library).resolve()))
    levels = dll.ec950_audio_test_levels
    levels.argtypes = (C.c_float, C.c_float, C.c_int)
    render = dll.ec950_audio_render
    render.argtypes = (C.POINTER(C.c_int16), C.c_size_t)
    samples = (C.c_int16 * BLOCK)()
    total = 0
    seam_max = 0
    ordinary_max = 0
    previous = 0
    seen = False
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        for seconds, hydraulic, slew in ((60, 0, 0), (60, .72, 0),
                                         (30, .95, .8), (30, 0, 0)):
            levels(hydraulic, slew, 1)
            target = seconds * RATE
            completed = 0
            while completed < target:
                count = min(BLOCK, target - completed)
                render(samples, count)
                if seen:
                    seam_max = max(seam_max, abs(samples[0] - previous))
                ordinary_max = max(ordinary_max,
                                   max(abs(samples[i] - samples[i-1]) for i in range(1, count)))
                previous = samples[count-1]
                seen = True
                out.writeframesraw(C.string_at(samples, count*2))
                completed += count
                total += count
        out.writeframes(b"")
    assert total == 180 * RATE
    assert seam_max <= ordinary_max, (seam_max, ordinary_max)
    with wave.open(str(path), "rb") as sound:
        windows = []
        for second in (10, 20, 40, 75, 95, 130, 145):
            sound.setpos(second*RATE)
            windows.append(unpack("<48000h", sound.readframes(RATE))[::16])
    correlations = []
    for first, second in ((0, 1), (0, 2), (3, 4), (5, 6)):
        x, y = windows[first], windows[second]
        numerator = sum(a*b for a, b in zip(x, y))
        denominator = sqrt(sum(a*a for a in x) * sum(b*b for b in y))
        correlations.append(numerator/denominator)
    assert max(map(abs, correlations)) < .75, correlations
    print(f"180 s rendered; worst buffer boundary {seam_max} PCM units, "
          f"worst ordinary step {ordinary_max}; correlations "
          f"{[round(value, 3) for value in correlations]}; {path}")


if __name__ == "__main__":
    run(sys.argv[1], sys.argv[2])
