"""Render three minutes of recorded EC950 sound and check continuous buffer seams."""

import ctypes as C
from math import log10, sqrt
from pathlib import Path
import sys
import wave
from struct import unpack


RATE = 48000
BLOCK = 4096


def correlation(x, y):
    dot = sum(a*b for a, b in zip(x, y))
    return dot / sqrt(sum(a*a for a in x) * sum(b*b for b in y))


def check_source(dll, render, name):
    # Reconstruct a short section of the actual take using the playback
    # cursor. Any audible additive oscillator or missing resource fails.
    pcm = Path(__file__).resolve().parents[1] / f"EC530EL/audio_assets/ec950_{name}.pcm"
    source = memoryview(pcm.read_bytes()).cast("h")
    assert len(source) == 24*RATE
    block = (C.c_int16 * 960)()
    start = dll.ec950_audio_test_frame()
    render(block, len(block))
    stop = dll.ec950_audio_test_frame()
    step = ((stop-start) % len(source))/len(block)
    expected = []
    for i in range(len(block)):
        position = (start+i*step) % len(source)
        frame = int(position)
        value = source[frame]+(position-frame)*(source[(frame+1) % len(source)]-source[frame])
        expected.append(value*.43)
    assert correlation(block, expected) > .995, name
    assert sum((a-b)**2 for a, b in zip(block, expected)) < .01*sum(a*a for a in block), name


def check_idle(samples, machine):
    # Ignore the initial fade or the transition from a loaded engine.
    data = samples[2*RATE:]
    width = RATE // 5
    levels = [sqrt(sum(x*x for x in data[i:i+width])/width)
              for i in range(0, len(data)-width+1, width)]
    assert min(levels) > 500, "Idle missing or too quiet"
    swing = 20*log10(max(levels)/min(levels))
    assert swing < 2, (machine, swing)
    period = round(24*RATE/(1.075 if machine == 530 else 1))
    repeat = correlation(data[:-period:16], data[period::16])
    assert abs(repeat) < .45, (machine, repeat)
    print(f"EC{machine} idle level range {swing:.2f} dB over 200 ms windows, "
          f"recording period correlation {repeat:.3f}")


def run(library, destination):
    dll = C.WinDLL(str(Path(library).resolve()))
    assert dll.ec950_audio_test_recording() == 1, "Missing idle or load recording"
    dll.ec950_audio_test_frame.restype = C.c_double
    dll.ec950_audio_test_cab(1)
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
        sound.rewind()
        idle = unpack("<2880000h", sound.readframes(60*RATE))
    check_source(dll, render, "idle")
    levels(1, 0, 1)
    for _ in range(48):
        render(samples, BLOCK)
    check_source(dll, render, "work")
    levels(0, 0, 1)
    check_idle(idle, 950)
    # The smaller machine uses a faster clock and shares the idle processing.
    dll.ec950_audio_test_machine(530)
    small = (C.c_int16 * (30*RATE))()
    render(small, len(small))
    check_idle(small, 530)
    correlations = []
    for first, second in ((0, 1), (0, 2), (3, 4), (5, 6)):
        x, y = windows[first], windows[second]
        correlations.append(correlation(x, y))
    assert max(map(abs, correlations)) < .75, correlations
    print(f"180 s rendered; worst buffer boundary {seam_max} PCM units, "
          f"worst ordinary step {ordinary_max}; correlations "
          f"{[round(value, 3) for value in correlations]}; {path}")


if __name__ == "__main__":
    run(sys.argv[1], sys.argv[2])
