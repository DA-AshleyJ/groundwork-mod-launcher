"""Offline public audio test for Windows x64, Python 3.11+, tools/requirements-dev.txt.

Pass --stage pointing to the two public launcher EXEs, --game pointing at
Steam Groundwork 0.1.4.10, --vcvars pointing to vcvars64.bat and --output
pointing to a new scratch directory. No game or installer is launched.
Only audio-report.json is intended for sharing. Keep the runtime local.
"""
import argparse
import ctypes
from hashlib import file_digest, sha256
from io import BytesIO
import json
import os
from pathlib import Path
from struct import pack, unpack
import shutil
import subprocess
import sys
import wave

import pefile

ROOT = Path(__file__).resolve().parents[1]
LOADER = ROOT / "Vehicle Mod Loader"
STEAM = LOADER / "Steam01410"
TESTS = STEAM / "tests"
TOOLS = [ROOT, LOADER, STEAM, TESTS]
sys.path[:0] = list(map(str, TOOLS))
from package_protection import package_digest
from l120h_audio_01410 import for_model
from vehicle_package import read_package


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def run(*args, cwd, env=None):
    proc = subprocess.run(args, cwd=cwd, env=env, capture_output=True, text=True)
    if proc.returncode:
        raise RuntimeError(f"{args[0]} failed ({proc.returncode})\n{proc.stdout}\n{proc.stderr}")
    print(proc.stdout.strip(), flush=True)
    return proc.stdout.strip()


# Extract the managed resources directly. Never invoke the setup entry point.
EXTRACT = r"""
$ErrorActionPreference = "Stop"
function Copy-FleetResource($Assembly, $ResourceName, $FileName) {
    $stream = $Assembly.GetManifestResourceStream($ResourceName)
    if (!$stream) { throw "Missing resource $ResourceName" }
    $file = [IO.File]::Open((Join-Path $env:AUDIO_OUT $FileName), [IO.FileMode]::CreateNew)
    try { $stream.CopyTo($file) } finally { $stream.Dispose(); $file.Dispose() }
}
$fleet = [Reflection.Assembly]::LoadFile($env:AUDIO_FLEET)
$portable = [Reflection.Assembly]::LoadFile($env:AUDIO_PORTABLE)
Copy-FleetResource $fleet VehicleRuntimeBuilder builder.exe
Copy-FleetResource $portable VehicleRuntimeBuilder portable-builder.exe
foreach ($id in "volvo-l120h","volvo-ec530el","volvo-ec950el") {
    Copy-FleetResource $fleet "FleetPackage.$id.gwsvehicle" "$id.gwsvehicle"
}
"""


def prepare(args, report):
    out = args.output
    setup = args.stage / "Groundwork-Mod-Launcher-Fleet-Setup.exe"
    portable = args.stage / "Groundwork-Mod-Launcher-GitHub-Windows-x64.exe"
    env = dict(os.environ, AUDIO_FLEET=str(setup), AUDIO_PORTABLE=str(portable), AUDIO_OUT=str(out))
    run("powershell.exe", "-NoProfile", "-NonInteractive", "-Command", EXTRACT, cwd=out, env=env)
    builder = out / "builder.exe"
    versions = report["sha256"]
    for path in [setup, portable, builder, out / "portable-builder.exe", args.game / "game.exe"]:
        versions[path.name] = digest(path)
    assert versions["builder.exe"] == versions["portable-builder.exe"], "Launcher builders differ"
    packages = sorted(out.glob("*.gwsvehicle"))
    for path in packages:
        versions[path.name] = digest(path)
    result = run(builder, "--project", ROOT, "--game", args.game, "--library", out / "runtime",
                 "--", *packages, cwd=out)
    runtime = Path(result.splitlines()[-1]).resolve(strict=True)
    assert runtime.is_relative_to(out / "runtime"), runtime
    receipt = json.loads((runtime / "shared.json").read_text())
    assert receipt["game_version"] == "0.1.4.10"
    assert receipt["builder_sha256"] == versions["builder.exe"]
    assert receipt["stock_exe_sha256"] == versions["game.exe"]
    for package in packages:
        assert receipt["package_sha256"][package.stem] == package_digest(package), package.name
    exe = runtime / "Groundwork Shared Vehicle Mods.exe"
    dll = runtime / "ec530_levelling.dll"
    versions[exe.name] = digest(exe)
    versions[dll.name] = digest(dll)
    assert versions[exe.name] == receipt["runtime_sha256"]
    assert versions[dll.name] == receipt["sidecar_sha256"][dll.name] == receipt["native_sha256"][dll.name]
    return exe, dll, receipt


def check_runtime_hooks(exe):
    """Exercise the actual staged jumps, including the DLL readiness callback."""
    from unicorn.x86_const import UC_X86_REG_R13, UC_X86_REG_R15, UC_X86_REG_XMM3
    from volvo_audio_cues_01410 import SITE, RESUME, GAIN_SITE, GAIN_RESUME
    # The existing dealer emulator reads its candidate from argv at import.
    saved = sys.argv
    try:
        sys.argv = [saved[0], str(exe)]
        import verify_dealer_01410 as em
    finally:
        sys.argv = saved
    checks = 0
    slots = set()
    for site, resume in ((SITE, RESUME), (GAIN_SITE, GAIN_RESUME)):
        jump = em.image.get_data(site, 5)
        assert jump[0] == 0xe9, f"No packaged hook at {site:#x}"
        target = site+5+unpack("<i", jump[1:])[0]
        block = em.image.get_data(target, 384)
        offset = block.index(bytes.fromhex("4c8d1d"))
        slot = em.BASE+target+offset+7+unpack("<i", block[offset+3:offset+7])[0]
        slots.add(slot)
        callback = em.frame+0xe00
        for slug, volvo in ((b"runtime-spawn-4-volvo-ec530el", True),
                            (b"runtime-spawn-51-volvo-ec950el", True),
                            (b"runtime-spawn-x-volvo-ec950el", False), (b"stock-ex-76", False)):
            for ready in (None, 0, 1):
                registers = {em.RBP: em.frame, em.RAX: em.fleet, em.RCX: 6, em.R14: 25,
                             UC_X86_REG_R13: 0, UC_X86_REG_R15: 0, UC_X86_REG_XMM3: 0x3f000000}
                state = [(em.frame+0x5f8, pack("<Q", em.world)),
                         (em.world+0x2e50, pack("<QQ", em.order, 1)),
                         (em.order+8, pack("<QQ", em.identifier, len(slug))),
                         (em.identifier, slug), (em.frame+0x8d0, b"\x19"),
                         (em.frame+0x8e0, pack("<Q", em.order)),
                         (em.frame+0x7a0, pack("<Q", em.fleet)),
                         (em.fleet+4, b"\x19"), (slot, pack("<Q", callback if ready is not None else 0))]
                cpu, _ = em.run(site, [em.BASE+resume], registers, state,
                                {callback: lambda uc: uc.reg_write(em.RAX, ready)})
                muted = volvo and ready
                if site == SITE:
                    assert cpu.reg_read(em.RCX) == em.fleet+(0 if muted else 6)
                else:
                    assert cpu.reg_read(UC_X86_REG_XMM3) == (0 if muted else 0x3f000000)
                checks += 1
    assert len(slots) == 1, "Active and shared mixers use different readiness slots"
    return checks


def public_audio(dll, assets, versions):
    """Refuse private optional layers even if the local source tree contains them."""
    with pefile.PE(str(dll), fast_load=True) as pe:
        pe.parse_data_directories(directories=[0, 2])
        names = {entry.name for entry in pe.DIRECTORY_ENTRY_EXPORT.symbols}
        assert {b"ec950_audio_ready", b"ec530_input_with_cameras"} <= names
        assert not any((name or b"").startswith(b"ec950_audio_test") for name in names)
        table = next(t for t in pe.DIRECTORY_ENTRY_RESOURCE.entries if t.id == 10)
        ids = sorted(entry.id for entry in table.directory.entries)
        assert ids == [101, 102], f"Expected only public audio resources 101/102, got {ids}"
        for entry in table.directory.entries:
            language, = entry.directory.entries
            data = language.data.struct
            clip = pe.get_data(data.OffsetToData, data.Size)
            assert len(clip) == 24*48000*2 and any(clip), entry.id
            name = {101: "ec950_idle.pcm", 102: "ec950_work.pcm"}[entry.id]
            versions[name] = sha256(clip).hexdigest()
            if (STEAM/"EC530EL/audio_assets"/name).is_file():
                assert versions[name] == digest(STEAM/"EC530EL/audio_assets"/name), name
            (assets/name).write_bytes(clip)
        assert versions["ec950_idle.pcm"] != versions["ec950_work.pcm"]
    live = ctypes.WinDLL(str(dll))
    assert live.ec950_audio_ready() == 0, "Production DLL claims audio before any vehicle is selected"


def verify(args, report, exe, dll, receipt):
    out = args.output
    versions = report["sha256"]
    harness = out/"tests"
    assets = out/"EC530EL/audio_assets"
    assets.mkdir(parents=True)
    harness.mkdir()
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, TOOLS)), PYTHONDONTWRITEBYTECODE="1")
    public_audio(dll, assets, versions)
    report["public_resources"] = [101, 102]
    report["packaged_excavator_routes"] = check_runtime_hooks(exe)
    report["guards"] = run(sys.executable, STEAM/"test_volvo_audio_cues.py", cwd=out, env=env)
    l120h = out/"volvo-l120h.gwsvehicle"
    clips = for_model(read_package(l120h))
    hashes = {}
    for alias, _, data in clips.values():
        with wave.open(BytesIO(data)) as wav:
            frames = wav.readframes(wav.getnframes())
            assert frames and any(frames), alias
        hashes[alias.decode()] = sha256(data).hexdigest()
    assert len(set(hashes.values())) == 4 and hashes == receipt["l120h_audio_sha256"]
    versions.update(hashes)
    report["loader"] = run(sys.executable, TESTS/"verify_l120h_audio_01410.py",
                           exe, l120h, cwd=out, env=env)
    # Rebuild the offline mixer using only the two public takes extracted
    # above. The production DLL intentionally exposes no rendering test API.
    for name in ("ec950_audio.c", "ec950_audio.h", "audio_assets/ec950_audio.rc"):
        shutil.copyfile(STEAM/"EC530EL"/name, out/"EC530EL"/name)
    for name in ("build_ec950_audio_test.cmd", "verify_ec950_audio.py"):
        shutil.copyfile(TESTS/name, harness/name)
    batch = out/"fixtures.cmd"
    batch.write_text(r"""@echo off
call "%AUDIO_VCVARS%" >nul || exit /b 1
for %%I in (route mute) do (
    cl.exe /nologo /MT /O2 /std:c17 "%AUDIO_TESTS%\verify_excavator_audio_%%I.c" /Fe:verify_%%I.exe /link kernel32.lib winmm.lib user32.lib
    if errorlevel 1 exit /b 1
    "%CD%\verify_%%I.exe"
    if errorlevel 1 exit /b 1
)
""")
    env.update(AUDIO_VCVARS=str(args.vcvars), AUDIO_TESTS=str(TESTS))
    report["controller"] = run(batch, cwd=out, env=env)
    run(harness/"build_ec950_audio_test.cmd", out, args.vcvars, cwd=out, env=env)
    rendered = out/"rendered.wav"
    test_dll = out/"ec950_audio_test.dll"
    probe = ctypes.WinDLL(str(test_dll))
    assert probe.ec950_audio_test_recording() == 1
    assert probe.ec950_audio_test_cab(0) == 0 and probe.ec950_audio_test_track(ctypes.c_float(1)) == 0
    report["render"] = run(sys.executable, harness/"verify_ec950_audio.py",
                           test_dll, rendered, cwd=out, env=env).replace(str(rendered), rendered.name)
    for path in (test_dll, rendered, out/"verify_route.exe", out/"verify_mute.exe"):
        versions[path.name] = digest(path)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("stage", "game", "vcvars", "output"):
        parser.add_argument("--"+key, required=True, type=lambda value: Path(value).resolve())
    args = parser.parse_args()
    if not __debug__ or os.name != "nt" or ctypes.sizeof(ctypes.c_void_p) != 8:
        parser.error("Use 64-bit Windows Python with assertions enabled")
    args.output.mkdir(parents=True, exist_ok=False)
    report = {"sha256": {}, "result": "failed"}
    try:
        exe, dll, receipt = prepare(args, report)
        verify(args, report, exe, dll, receipt)
        report["result"] = "passed"
    except Exception as exc:
        report["failure"] = repr(exc)
        raise
    finally:
        path = args.output / "audio-report.json"
        path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(path)


if __name__ == "__main__":
    main()
