"""Run with CANDIDATE_FLEET_EXE RELEASE_SCANIA_PACKAGE to check native cues and both V8 perspectives."""
from array import array
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from struct import unpack
import sys
import wave

from verify_l120h_audio_01410 import (
    INDEX_SITES, NATIVE_LOOKUP, PRELOAD_LOOKUP, WORLD_LOOKUP, decode_call_target,
    decode_clip, index_key, key_result, native_mixer_handoff,
)
from l120h_audio_01410 import SCANIA_SLOTS, for_model, scania_recordings
from vehicle_package import read_package


package = read_package(Path(sys.argv[2]))
clips = for_model(package)
assert package.mod_id == "scania-xt-6x4" and clips.keys() == SCANIA_SLOTS.keys()
assert len({sha256(clip).digest() for _, _, clip in clips.values()}) == 3
# Verify the sidecar independently of the packer. Order and frame counts are
# consumed directly by the cab/exterior mixer at 48 kHz.
sidecar = Path(sys.argv[1]).parent / "scania-v8.pcm"
payload = sidecar.read_bytes()
assert payload == scania_recordings(package)
assert payload[:8] == b"GWSV8PCM"
lengths = unpack("<6I", payload[8:32])
offset = 32
hashes = set()
for i_view, view in enumerate(("exterior", "interior")):
    for i_cue, cue in enumerate(("low", "load", "accel")):
        name = f"Engine_{cue}_{view}.wav"
        with wave.open(BytesIO(package.audio[name])) as wav:
            assert (wav.getsampwidth(), wav.getnchannels(), wav.getframerate()) == (2, 1, 48000)
            frames = wav.getnframes()
            assert frames >= (7 if cue == "low" else 10) * 48000
            assert frames == lengths[3*i_view + i_cue]
            pcm = wav.readframes(frames)
        assert payload[offset:offset + frames * 2] == pcm
        offset += frames * 2
        samples = array("h", pcm)
        assert 16000 < max(map(abs, samples)) < 32000
        assert abs(samples[0] - samples[-1]) < 2000
        blocks = [sum(v * v for v in samples[i:i+12000]) / 12000
                  for i in range(0, frames-11999, 12000)]
        assert .14 * 32768 < min(blocks)**.5 and max(blocks)**.5 < .19 * 32768
        assert max(blocks)/min(blocks) < 10**.1  # 1 dB across 250 ms windows
        hashes.add(sha256(pcm).digest())
        print("Verified V8", name, frames)
assert len(hashes) == 6 and offset == len(payload)
print("Verified Scania V8 sidecar", sha256(payload).hexdigest())
assert decode_call_target(PRELOAD_LOOKUP) == NATIVE_LOOKUP
assert decode_call_target(WORLD_LOOKUP) != NATIVE_LOOKUP
spawn = b"runtime-spawn-8001-scania-xt-6x4"
for cue, (alias, stock, clip) in clips.items():
    assert key_result(WORLD_LOOKUP, 18, cue, name=spawn) == alias
    assert key_result(PRELOAD_LOOKUP, 18, cue, name=spawn) == stock
    for name in (b"tt-64", b"runtime-spawn-2-tt-64", b"runtime-spawn-2-volvo-l120h",
                 b"runtime-spawn-x-scania-xt-6x4", spawn+b"x", b""):
        assert key_result(WORLD_LOOKUP, 18, cue, name=name) == stock
    for variant in ({"record_kind": 13}, {"index": 2}, {"world_ptr": 0}, {"array_ptr": 0}):
        assert key_result(WORLD_LOOKUP, 18, cue, name=spawn, **variant) == stock
    native_mixer_handoff(cue, alias, model=spawn, kind=18)
    native_mixer_handoff(cue, stock, model=b"tt-64", kind=18)
    for site in INDEX_SITES:
        assert index_key(site, alias) == stock
    decode_clip(alias, clip)
    decode_clip(alias, clip, fail=True)
    print("Verified Scania diesel", cue, alias, sha256(clip).hexdigest())
for cue in (2, 10):
    assert key_result(WORLD_LOOKUP, 18, cue, name=spawn) == key_result(PRELOAD_LOOKUP, 18, cue)
print("Scania engine mixer, original TT-64, reverse, hydraulics and decoder fallback passed.")
