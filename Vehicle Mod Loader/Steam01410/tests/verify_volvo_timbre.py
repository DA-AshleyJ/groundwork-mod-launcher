"""Render deterministic PCM from the pinned baseline and both isolated candidate identities."""
from ctypes import CDLL, POINTER, c_float, c_int, c_int16, c_size_t, c_uint
from hashlib import sha256
from math import sqrt
from pathlib import Path
import json
import sys

RATE = 48000

def renderer(path, machine=None):
    lib = CDLL(str(path.resolve()))
    if machine is not None:
        lib.ec950_audio_test_machine.argtypes = [c_uint]
        lib.ec950_audio_test_machine.restype = None
        lib.ec950_audio_test_machine(machine)
    lib.ec950_audio_test_levels.argtypes = [c_float,c_float,c_int]
    lib.ec950_audio_test_levels.restype = None
    lib.ec950_audio_render.argtypes = [POINTER(c_int16),c_size_t]
    lib.ec950_audio_render.restype = None
    def render(hydraulic, slew, active):
        buf = (c_int16 * (RATE * 2))()
        lib.ec950_audio_test_levels(hydraulic,slew,active)
        lib.ec950_audio_render(buf,len(buf))
        return bytes(buf), list(buf)
    return render

def rms_band(samples,low):
    # Same two-pole low-pass (~140 Hz) and separate high-pass (~510 Hz) on both outputs.
    a = b = total = 0.
    for x in samples:
        if low:
            a += .018 * (x-a)
            b += .018 * (a-b)
            y = b
        else:
            a += .065 * (x-a)
            h = x-a
            b += .065 * (h-b)
            y = h-b
        total += y*y
    return sqrt(total/len(samples))

root = Path(sys.argv[1])
original = renderer(root/"baseline_audio.dll")
ec950 = renderer(root/"current_audio.dll",950)
ec530 = renderer(root/"current_audio_530.dll",530)
levels = [(0.,0.,1),(0.,1.,1),(.4,.25,1),(1.,.7,1),(0.,0.,0)]
sha,metrics = sha256(),[]
for i,demand in enumerate(levels):
    base, a = original(*demand)
    same, _ = ec950(*demand)
    small, b = ec530(*demand)
    assert base == same, f"EC950 changed at stage {i}"
    sha.update(base)
    if i <= 1:
        assert base == small, f"Unloaded idle/slew changed at stage {i}"
    elif i in (2,3):
        assert base != small, f"EC530 load did not change at stage {i}"
        a,b = a[RATE:],b[RATE:]
        low = rms_band(b,True)/rms_band(a,True)
        high = rms_band(b,False)/rms_band(a,False)
        assert 0.83 < low < (0.985 if i == 3 else 0.998)
        assert 0.93 < high < 1.04 and high > low
        metrics.append({"hydraulics":demand[0],"slew":demand[1],
                        "low_rms_ratio":round(low,5),"high_rms_ratio":round(high,5)})
assert not any(b[-RATE//4:]), "EC530 did not fade out"
print(json.dumps({"unchanged_ec950_samples":len(levels)*RATE*2,
                  "original_and_ec950_pcm_sha256":sha.hexdigest(),
                  "ec530_idle_and_unloaded_slew_pcm_byte_identical":True,
                  "ec530_modified_load_band":metrics},indent=2))
