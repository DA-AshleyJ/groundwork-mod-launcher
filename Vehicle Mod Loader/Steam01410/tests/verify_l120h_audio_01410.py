"""Execute exact prepared L120H native cue, index and decoder dispatch only.

Usage: verify_l120h_audio_01410.py CANDIDATE_FLEET_EXE RELEASE_L120H_PACKAGE
"""
from pathlib import Path
from struct import pack, unpack
import sys

from unicorn.x86_const import UC_X86_REG_R13 as R13

from build_playthrough_models import DECODE_NATIVE, DECODE_SITE, INDEX_NATIVE, INDEX_SITES, MEMCPY
from l120h_audio_01410 import NATIVE_LOOKUP, PRELOAD_LOOKUP, SLOTS, WORLD_LOOKUP, for_model
from vehicle_package import read_package
from verify_dealer_01410 import BASE, R8, R9, RAX, RBP, RCX, RDX, frame, identifier, image, order, run, returned, world


def decode_call_target(site):
    ins = image.get_data(site, 5)
    assert ins[0] == 0xE8
    return site + 5 + unpack("<i", ins[1:])[0]


def key_result(site, kind, cue, *, name=b"runtime-spawn-7-volvo-l120h",
               record_kind=None, index=1, count=2, world_ptr=world, array_ptr=order):
    state = [
        (frame + 0x5F8, pack("<Q", world_ptr)),
        (world + 0x2E50, pack("<QQ", array_ptr, count)),
        (order + 0x620 + 8, pack("<QQ", identifier, len(name))),
        (order + 0x620 + 0x616, bytes((kind if record_kind is None else record_kind,))),
        (identifier, name or b"\x00"),
    ]
    cpu, _ = run(site, [BASE + site + 5], {RBP: frame, R13: index, RCX: cue, RDX: kind}, state)
    return image.get_data(cpu.reg_read(RAX)-BASE, cpu.reg_read(RDX))


def native_mixer_handoff(cue, expected, *, model, kind=15):
    """Keep the engine loader call intact and pass the same ABI as stock."""
    request = [
        (frame + 0x5F8, pack("<Q", world)),
        (world + 0x2E50, pack("<QQ", order, 1)),
        (order + 8, pack("<QQ", identifier, len(model))),
        (order + 0x616, bytes((kind,))),
        (identifier, model),
    ]
    mixer = 0x2C3390
    cpu, _ = run(WORLD_LOOKUP, [BASE + mixer],
                 {RBP:frame, R13:0, RCX:cue, RDX:kind}, request)
    arg = image.get_data(cpu.reg_read(RDX) - BASE, cpu.reg_read(R8))
    assert arg == expected
    assert cpu.reg_read(RCX) == frame + 0x370
    assert cpu.mem_read(frame + 0x5E3, 1) == b"\x01"


def index_key(site, alias):
    cpu, _ = run(site, [BASE+INDEX_NATIVE], {RDX: identifier, R8: len(alias)}, [(identifier,alias)])
    return image.get_data(cpu.reg_read(RDX)-BASE, cpu.reg_read(R8))


def decode_clip(alias, clip, *, fail=False):
    image.parse_data_directories(directories=[1])
    imp = {entry.name: entry.address for module in image.DIRECTORY_ENTRY_IMPORT
           for entry in module.imports if entry.name}
    heap_func, alloc_func, dest = frame+0xe00,frame+0xe01,0x3500000000

    def allocate(cpu):
        assert cpu.reg_read(RCX) == 1 and cpu.reg_read(R8) == len(clip)
        if not fail:
            cpu.mem_map(dest, (len(clip) + 0xfff) & ~0xfff)
        cpu.reg_write(RAX, 0 if fail else dest)

    def copy(cpu):
        arg, where, size = cpu.reg_read(RCX),cpu.reg_read(RDX),cpu.reg_read(R8)
        assert arg == dest and size == len(clip)
        cpu.mem_write(dest, image.get_data(where-BASE, size))
        cpu.reg_write(RAX, dest)

    stop = BASE + (DECODE_NATIVE if fail else DECODE_SITE+5)
    cpu,_ = run(DECODE_SITE,[stop],{RCX:order,RDX:1,R8:identifier,R9:len(alias)},[
        (identifier,alias),
        (imp[b"GetProcessHeap"],pack("<Q",heap_func)),
        (imp[b"HeapAlloc"],pack("<Q",alloc_func)),
    ],{
        heap_func:lambda obj:obj.reg_write(RAX,1),
        alloc_func:allocate, BASE+MEMCPY:copy,
    })
    if fail:
        assert (cpu.reg_read(RCX), cpu.reg_read(RDX), cpu.reg_read(R8), cpu.reg_read(R9)) == (order,1,identifier,len(alias))
    else:
        assert unpack("<QQQ", bytes(cpu.mem_read(order,24))) == (len(clip),dest,len(clip))
        assert bytes(cpu.mem_read(dest,len(clip))) == clip


if __name__ == "__main__":
    package = read_package(Path(sys.argv[2]))
    clips = for_model(package)
    assert len(clips) == 4
    assert decode_call_target(PRELOAD_LOOKUP) == NATIVE_LOOKUP
    assert decode_call_target(WORLD_LOOKUP) != NATIVE_LOOKUP
    for cue, (alias, stock, clip) in clips.items():
        for kind in (15,28):
            assert key_result(WORLD_LOOKUP,kind,cue) == alias
            assert key_result(PRELOAD_LOOKUP,kind,cue) == stock
            for variant in (
                {"name":b"wl-19"},
                {"name":b"runtime-spawn-0-volvo-ec950el"},
                {"name":b"runtime-spawn-x-volvo-l120h"},
                {"name":b"runtime-spawn-7-volvo-l120h-suffix"},
                {"record_kind":9},
                {"index":2},
                {"count":0},
                {"world_ptr":0},
                {"array_ptr":0},
            ):
                assert key_result(WORLD_LOOKUP,kind,cue,**variant) == stock
        native_mixer_handoff(cue, alias, model=b"runtime-spawn-7-volvo-l120h")
        native_mixer_handoff(cue, stock, model=b"wl-19")
        for site in INDEX_SITES:
            assert index_key(site,alias) == stock
        decode_clip(alias,clip)
        decode_clip(alias,clip,fail=True)
    untouched = b"audio/excavator/track-loop.wav"
    assert key_result(WORLD_LOOKUP,15,4) == untouched
    assert for_model(None) == {}
    print("Four L120H-only packaged cues reach the exact native selector; stock, preload and stale/malformed identities retained.")
    print("Verified custom and stock cue paths enter the same stock game asset loader with the same ABI.")
    print("Private keys resolve stock index compatibility. Decoder returns authored payload verbatim; allocation failure invokes native.")
