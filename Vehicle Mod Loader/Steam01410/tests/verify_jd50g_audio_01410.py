from pathlib import Path
import sys
from verify_l120h_audio_01410 import (key_result, index_key, decode_clip, decode_call_target,
    native_mixer_handoff, INDEX_SITES, PRELOAD_LOOKUP, WORLD_LOOKUP, NATIVE_LOOKUP)
from l120h_audio_01410 import for_model,JD_SLOTS
from vehicle_package import read_package

deere = read_package(Path(sys.argv[2]))
clips = for_model(deere)
assert clips.keys() == JD_SLOTS.keys()
assert decode_call_target(PRELOAD_LOOKUP) == NATIVE_LOOKUP
assert decode_call_target(WORLD_LOOKUP) != NATIVE_LOOKUP
spawn = b"runtime-spawn-8001-johndeere50g"
for cue,(alias,stock,clip) in clips.items():
    assert key_result(WORLD_LOOKUP,13,cue,name=spawn) == alias
    assert key_result(PRELOAD_LOOKUP,13,cue,name=spawn) == stock
    for name in (b"ex-20c",b"runtime-spawn-2-ex-20c",b"runtime-spawn-2-volvo-l120h",
                 b"runtime-spawn-x-johndeere50g",spawn+b"x",b""):
        assert key_result(WORLD_LOOKUP,13,cue,name=name) == stock
    for variant in ({"record_kind":25},{"index":2},{"world_ptr":0},{"array_ptr":0}):
        assert key_result(WORLD_LOOKUP,13,cue,name=spawn,**variant) == stock
    native_mixer_handoff(cue,alias,model=spawn,kind=13)
    native_mixer_handoff(cue,stock,model=b"ex-20c",kind=13)
    for site in INDEX_SITES:
        assert index_key(site,alias)==stock
    decode_clip(alias,clip)
    decode_clip(alias,clip,fail=True)
    print("Verified 50G",cue,alias,len(clip))
print("All six 50G mixer handoffs, stock paths, identity guards, payloads and fallback passed.")
