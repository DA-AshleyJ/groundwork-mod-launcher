"""Build and exercise the complete Steam 0.1.4.10 fleet from a trusted setup EXE.

Windows x64, Python 3.11+, tools/requirements-dev.txt. Use a new output
directory each time. No setup entry point, live game or user profile is run.
The resulting JSON is offline evidence only. Never distribute the runtime.
"""
import argparse
from hashlib import file_digest, sha256
import json
import math
import os
from pathlib import Path
import secrets
from tempfile import TemporaryDirectory
import shutil
import struct
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
LOADER = ROOT / "Vehicle Mod Loader"
STEAM = LOADER / "Steam01410"
TESTS = STEAM / "tests"
sys.path[:0] = list(map(str, (ROOT, LOADER, STEAM)))
from package_protection import package_digest

STOCK = "42902de1416fbb225e088c0eee89552fab25c6661b263afd94cbc5ceaf68ed7f"
MAPS = {"beckdale", "blackridge-quarry", "high-fell-quarries-v7"}
DIAL = "groundwork-control-dial"
FW30 = "fellward-f30x"
FW46 = "fellward-f46x"
MODS = MAPS | {DIAL, FW46, FW30, "fell-woodland", "fell-stone", "fell-grass", "dada-low-loader", "groundwork-pto", "man-hooklift", "uk-aggregate-tipper",
               "liebherr-ltm1050", "scania-xt-6x4", "johndeere50g", "dunfell-q52",
               "volvo-ec530el", "volvo-ec950el", "volvo-l120h", "volvo-ewr130e"}
EXTRACT = r"""
$ErrorActionPreference = 'Stop'
$a = [Reflection.Assembly]::LoadFile($env:FLEET_SETUP)
foreach ($key in $a.GetManifestResourceNames()) {
    if ($key -eq 'VehicleRuntimeBuilder') { $name = 'builder.exe' }
    elseif ($key -match '^FleetPackage\.([-a-z0-9]+\.(gwsmod|gwsvehicle|groundwork-simulator-map))$') {
        $name = $Matches[1]
    } elseif ($key.StartsWith('FleetPackage.')) { throw "Unexpected package $key" }
    else { continue }
    $stream = $a.GetManifestResourceStream($key)
    $file = [IO.File]::Open((Join-Path $env:FLEET_RUN $name), [IO.FileMode]::CreateNew)
    try { $stream.CopyTo($file) } finally { $stream.Dispose(); $file.Dispose() }
}
"""


def digest(path):
    with path.open("rb") as f:
        return file_digest(f, "sha256").hexdigest()


def require(ok, why):
    if not ok:
        raise ValueError(why)


def check_map(path):
    with zipfile.ZipFile(path) as z:
        require(z.testzip() is None, "CRC mismatch")
        m = json.loads(z.read("manifest.json"))
        require(m["format"] == "groundwork-simulator-map" and m["slug"] == path.stem, "Wrong map")
        json.loads(z.read("project.json"))
        dim = m["dimensions"]
        count = (dim["cellsX"] + 1) * (dim["cellsZ"] + 1)
        require(count == dim["pointCount"] and count > 0, "Invalid map size")
        for layer in ("base", "runtime"):
            height = z.read(f"terrain/{layer}-height.f32")
            require(len(height) == 4 * count, "Bad height field size")
            require(all(math.isfinite(x) for x, in struct.iter_unpack("<f", height)), "Invalid height")
            for kind in ("surface", "grass"):
                require(z.getinfo(f"terrain/{layer}-{kind}.u8").file_size == count, "Bad terrain layer")
        return f"{count} points, base and runtime terrain"


def check_dial(exe):
    import pefile
    from runtime.control_dial_01410 import CONTROLLER_HOOK, WALK_ANGLE, MANUAL_PIXEL
    with pefile.PE(str(exe), fast_load=True) as pe:
        base = pe.OPTIONAL_HEADER.ImageBase
        for hook in (CONTROLLER_HOOK, WALK_ANGLE, MANUAL_PIXEL):
            site = hook - base
            op, distance = struct.unpack("<Bi", pe.get_data(site, 5))
            target = pe.get_section_by_rva(site + 5 + distance)
            require(op == 0xe9 and target and target.Characteristics & 0x20000000,
                    f"Missing dial handler at {hook:#x}")
        for site, wanted in ((0x492b179, .32), (0x4cd8dce, 173.), (0x4cd8dd7, 268.)):
            end = site + (8 if site == 0x492b179 else 9)
            distance, = struct.unpack("<i", pe.get_data(end - 4, 4))
            require(pe.get_data(end + distance, 4) == struct.pack("<f", wanted), "Wrong dial constants")
    return "Controller, pedestrian and vehicle hooks, dead zone and ring radii"


def prepare(args, report):
    out, game = args.output, args.game
    require(shutil.disk_usage(out).free >= 15 * 1024**3, "Less than 15 GiB free")
    require(digest(game / "game.exe") == STOCK, "Requires stock Steam 0.1.4.10")
    report["setup_sha256"] = digest(args.setup)
    subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", EXTRACT],
                   cwd=out, check=True, env=dict(os.environ, FLEET_SETUP=str(args.setup), FLEET_RUN=str(out)))
    files = [p for p in out.iterdir() if p.suffix in (".gwsvehicle", ".gwsmod", ".groundwork-simulator-map")]
    packages = {p.stem: p for p in files}
    require(len(files) == len(MODS) and packages.keys() == MODS, f"Unexpected fleet {packages.keys() ^ MODS}")
    report["packages"] = {p.name: digest(p) for p in files}
    if args.packages:
        for p in files:
            require(digest(args.packages / p.name) == report["packages"][p.name], f"Wrong bytes for {p.name}")
    library = out / "runtime"
    if args.local_runtime:
        # Network output is useful for installer evidence. Keep the private game
        # next to Steam so its large asset pack can be hardlinked, never uploaded.
        library = args.local_runtime
        require(not library.exists() and library.parent.is_dir(), "Choose a new local runtime directory")
        require(library.parent.stat().st_dev == game.stat().st_dev, "Use the Steam volume for --local-runtime")
        # Two temporary fleet images and the unpacked builder need about 2 GiB.
        # Leave another 5 GB for Windows. The 15 GiB output check still applies.
        require(shutil.disk_usage(library.parent).free >= 5_000_000_000 + 2 * 1024**3,
                "Insufficient Steam volume space for the private fleet build")
    profile = "gws-map-" + secrets.token_hex(6)
    builder = out / "builder.exe"
    vehicles = [packages[k] for k in sorted(MODS - MAPS - {DIAL})]
    command = [builder, "--project", ROOT, "--game", game, "--library", library,
               "--profile", profile, "--dial-package", packages[DIAL], "--", *vehicles]
    if args.local_runtime:
        # Some file shares disallow running programs directly. Only execute a
        # byte-identical private copy of the trusted setup's embedded builder.
        with TemporaryDirectory(dir=library.parent) as temp:
            local = Path(temp) / "builder.exe"
            shutil.copyfile(builder, local)
            require(digest(local) == digest(builder), "Builder transfer failed")
            result = subprocess.run([local, *command[1:]], cwd=temp, text=True, stdout=subprocess.PIPE, check=True)
    else:
        result = subprocess.run(command, cwd=out, text=True, stdout=subprocess.PIPE, check=True)
    folder = Path(result.stdout.splitlines()[-1]).resolve(strict=True)
    require(folder.is_relative_to(library), "Unexpected runtime location")
    receipt = json.loads((folder / "shared.json").read_text())
    report["receipt"] = receipt
    require(receipt["stock_exe_sha256"] == STOCK and receipt["save_profile"] == profile, "Wrong game/profile")
    require(receipt["builder_sha256"] == digest(builder), "Wrong builder")
    expected = {k: package_digest(p) for k, p in packages.items() if k not in MAPS}
    require(receipt["package_sha256"] == expected, "Runtime omitted or substituted a package")
    require(receipt["control_dial_sha256"] == expected[DIAL], "Wrong control dial")
    exe = folder / "Groundwork Shared Vehicle Mods.exe"
    for mod_id in ("fell-woodland", "fell-stone", "fell-grass"):
        with zipfile.ZipFile(packages[mod_id]) as archive:
            visuals = {name: sha256(archive.read(name)).hexdigest()
                       for name in archive.namelist() if name != "manifest.json"}
            require(bool(visuals) and visuals == receipt.get("scenery_assets", {}).get(mod_id),
                    "Runtime does not list the exact assets for " + mod_id)
    report["exe_sha256"] = digest(exe)
    (out / "runtime.txt").write_text(str(exe), encoding="utf-8")
    require(report["exe_sha256"] == receipt["runtime_sha256"], "Mixed runtime digest changed")
    for name in ("v0950", "fw30x", "fw46x"):
        path = f"assets/rigs/{name}.rig.ron"
        require(digest(folder / path) == receipt["sidecar_sha256"][path], "Mixed fleet rig " + name)
    for mod_id, variant in ((FW30, "fw30x"), (FW46, "fw46x")):
        solo_profile = "gws-map-" + secrets.token_hex(6)
        with TemporaryDirectory(dir=library.parent) as work:
            local = Path(work) / "builder.exe"
            shutil.copyfile(builder, local)
            require(digest(local) == digest(builder), "Fellward builder transfer failed")
            solo = subprocess.run([local, "--project", ROOT, "--game", game, "--library", library,
                                   "--profile", solo_profile, "--", packages[mod_id]],
                                  cwd=work, text=True, stdout=subprocess.PIPE, check=True)
        solo_folder = Path(solo.stdout.splitlines()[-1]).resolve(strict=True)
        require(solo_folder.is_relative_to(library), "Wrong Fellward runtime location")
        dedicated = json.loads((solo_folder / "shared.json").read_text())
        require(dedicated["save_profile"] == solo_profile and dedicated["builder_sha256"] == digest(builder)
                and dedicated["stock_exe_sha256"] == STOCK, "Wrong Fellward builder or profile")
        require(dedicated["package_sha256"] == {mod_id: package_digest(packages[mod_id])}, "Wrong Fellward selection")
        require((solo_folder / f"assets/rigs/{variant}.rig.ron").is_file(), "Missing Fellward rig")
        for filename, wanted in dedicated["native_sha256"].items():
            require(digest(solo_folder / filename) == wanted, "Incorrect Fellward native file")
        solo_exe = solo_folder / exe.name
        require(digest(solo_exe) == dedicated["runtime_sha256"], "Incorrect Fellward runtime")
        report[variant] = dedicated
        (out / f"{variant}.txt").write_text(str(solo_exe), encoding="utf-8")
    return packages, exe


def suite(args, report):
    packages, exe = prepare(args, report)
    run_checks(args, report, packages, exe)


def run_checks(args, report, packages, exe):
    out = args.output
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, (ROOT, LOADER, STEAM, TESTS))),
               PYTHONOPTIMIZE="0", PYTHONDONTWRITEBYTECODE="1")

    def check(name, action):
        try:
            result = {"pass": True, "detail": action()}
        except Exception as exc:
            result = {"pass": False, "detail": str(exc)}
        report["checks"][name] = result
        print("PASS" if result["pass"] else "FAIL", name, flush=True)

    def test(name, *params, label=None):
        def run():
            script = STEAM / "test_volvo_audio_cues.py" if name == "audio_cue_routes" else TESTS / f"verify_{name}.py"
            command = [sys.executable, script, *params]
            proc = subprocess.run(command, cwd=out, env=env, text=True, errors="replace",
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=180)
            require(proc.returncode == 0, f"Exit {proc.returncode}\n{proc.stdout[-1800:]}")
            return proc.stdout.strip()[-600:]
        check(label or name, run)

    check(DIAL, lambda: check_dial(exe))
    for slug in sorted(MAPS):
        check(slug, lambda: check_map(packages[slug]))
    test("cab_camera_01410", exe)
    test("dealer_01410", exe, "--previews")
    test("interaction_names_01410", exe)
    test("dealer_01410", exe, "--fellward-fleet", label="dealer/fellwards")
    test("fleet_buckets", exe)
    test("fleet_cards_01410", exe, out)
    test("mixed_crawlers", exe, out)
    test("crawler_rigs", exe, out)
    test("dealer_01410", exe, "--q52", label="dealer/q52")
    test("dealer_01410", Path((out / "fw30x.txt").read_text(encoding="utf-8")),
         "--fw30x-only", label="fw30x_dealer")
    test("dealer_01410", Path((out / "fw46x.txt").read_text(encoding="utf-8")),
         "--fw46x-only", label="fw46x_dealer")
    for option in ("--both-excavators", "--trailers-only", "--crane-labels", "--owned-fleet"):
        test("dealer_01410", exe, option, args.game / "game.exe", label="dealer" + option)
    for name in ("jd50g", "crane_equipment", "crane_lift_input", "crane_luff", "crane_rigging_runtime",
                 "crane_operator_cab", "crane_render", "crane_pto", "scania_cab", "scania_solid_tyres",
                 "scania_wheelbase", "man_pto", "man_equipment_dual", "man_drawbar_pto",
                 "man_drawbar_range", "man_hook_radial", "truck_hooklift",
                 "drawbar_hitch_input", "flatbed_contacts", "pto_runtime", "pto_ui_rpm", "tipper_steering"):
        is_source_test = name.startswith("crane_") or name in ("scania_cab", "scania_wheelbase")
        test(name + "_01410", args.game / "game.exe" if is_source_test else exe,
             label=("source/" if is_source_test else "runtime/") + name)
    test("dada_steering_01410", exe, "--man")
    test("dada_motion_01410", exe)
    test("dada_cargo_01410", exe)
    test("ewr_dealer_01410", exe)
    test("ewr_drive", exe.parent / "EwrWheels.dll")
    test("ewr_01410", exe, packages["volvo-ewr130e"])
    test("ewr_audio_01410", exe, packages["volvo-ewr130e"])
    test("dealer_01410", exe, "--trailers-only", args.game / "game.exe", "--dada", label="dealer/dada")
    test("uk_cargo_01410", exe)
    test("uk_hoist_01410", exe)
    test("uk_bed_continuity", exe)
    test("scania_model_fit", packages["scania-xt-6x4"], exe)
    test("scania_geometry_01410", exe)
    test("scania_hitch_01410", exe)
    test("scania_plate_01410", exe)
    test("audio_cue_routes", label="source/audio_cue_routes")
    test("scania_audio_01410", exe, packages["scania-xt-6x4"])
    test("scania_exhaust_01410", exe, packages["scania-xt-6x4"])
    test("scania_lighting_display", packages["scania-xt-6x4"], exe)
    test("uk_load_geometry", exe, "candidate")
    test("l120h_audio_01410", exe, packages["volvo-l120h"])
    test("q52_01410", exe, packages["dunfell-q52"])
    test("l120h_local", exe, packages["volvo-l120h"])
    test("jd50g_audio_01410", exe, packages["johndeere50g"])
    test("excavator_packages", out)
    for name in ("ec950_ram", "ec950_tooth_route"):
        test(name, exe, packages["volvo-ec950el"])
    test("ec950_mirrors", packages["volvo-ec950el"])
    test("ec950_display_routes", packages["volvo-ec950el"], exe)
    test("ec950_tooth", exe.parent / "ec530_levelling.dll", packages["volvo-ec950el"])
    for name in ("ec950_bucket_frame", "ec950_heap"):
        test(name, exe)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("setup", "game", "output", "packages"):
        parser.add_argument("--" + flag, type=lambda s: Path(s).resolve(), required=flag != "packages")
    parser.add_argument("--local-runtime", type=lambda s: Path(s).resolve(),
                        help="Fresh private runtime directory on the Steam volume for network QA output")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    report = {"offline_only": True, "passed": False, "checks": {}}
    try:
        suite(args, report)
        report["passed"] = bool(report["checks"]) and all(c["pass"] for c in report["checks"].values())
    except Exception as exc:
        report["error"] = str(exc)
        raise
    finally:
        (args.output / "fleet-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
