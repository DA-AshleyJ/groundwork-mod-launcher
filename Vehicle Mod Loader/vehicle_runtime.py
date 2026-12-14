"""Install a validated data pack into a private Groundwork playtest directory."""

from dataclasses import dataclass
from contextlib import contextmanager
import ctypes
from ctypes import wintypes
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import time_ns

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
REFERENCE_RUN = PROJECT / "Groundwork-drive-test"
DEFAULT_GAME = Path("C:/Program Files (x86)/Steam/steamapps/common/Groundwork Simulator")
LIBRARY = HERE / "Installed"
VOLVO_BUILDER_SHA = "3745709e22a7ec3af59df058f55c46a92ed5fa0854864500a82103dd253d3b3c"
VOLVO_RUNTIME = "Volvo Full Digital Dash.exe"
VOLVO_STEAM_0148 = "Volvo 0.1.4.8 Full Digital Dash.exe"
VOLVO_STEAM_0148_SHA = "e050a0e4ab57e761733cbc2ca1188c33645696a578ad8f0f0ef4d0d52e4b89e4"
WL19_RUNTIME = "Volvo Native Hydraulic Base.exe"
WL19_BUILDER_SHA = "767098f133f37e1158dceb4c734f9e3d8ae9d81e4c724680f9b2d8ea9b09229b"
TESTED_STOCK_PACK_SHA = "e4789f5b0a4bb112e0aaf56dbb5c5d6e8b3fdf5e0d1f7464d53ebe103548773b"
LAUNCH_EXE = "Groundwork Vehicle Mod.exe"

sys.path.insert(0, str(PROJECT))
from runtime import build_volvo_override as backend
from package_protection import package_digest
from vehicle_package import pack_vehicle, read_package
from vehicle_tipper import DIAL, SCENERY, PTO, TIPPER, build_seed, read_addon, seed_fingerprint, validate_cargo_pair
from runtime.pto_gameplay_gate import patch_pto_gameplay_gate
from vehicle_man import (
    MAN, STARTER_MAP, build_man, drawbar_assets, runtime_assets, save_profile as man_profile,
    seed_controls, seed_starter,
)

SOURCE_TO_DISK = {source: filename for filename, source in backend.LOADER_AUDIO.values()}
REQUIRED_FILES = (
    "default.ron", "dxcompiler.dll", "dxil.dll", "steam_api64.dll", "model-textures.packaged.json",
)
APPDATA_POLICY = "Groundwork uses its regular saves. This loader opens test slot 10."


@dataclass(frozen=True)
class Installation:
    folder: Path
    name: str
    mod_id: str
    runtime: str
    game_version: str = "0.1.4.7"


def digest(path):
    with path.open("rb") as file:
        return file_digest(file, "sha256").hexdigest()


def stock_files(game):
    root = game.resolve()
    for relative in ("game.exe", "assets/assets.pak", *REQUIRED_FILES):
        if not (root / relative).is_file():
            raise ValueError(f"Groundwork is missing {relative}. Choose the Steam installation folder.")
    return root


def copy_asset(source, destination):
    source = Path(source)
    destination = Path(destination)
    if source.name == "assets.pak":
        try:
            os.link(source, destination)
            return str(destination)
        except OSError:
            if shutil.disk_usage(destination.parent).free < source.stat().st_size + 512 * 1024**2:
                raise ValueError("The private runtime is on another volume and there is insufficient space to copy Groundwork.")
    return shutil.copy2(source, destination)


def stock_asset_ignore(path, names):
    ignored = {"volvo-audio", "volvo-assets.pak"}.intersection(names)
    if Path(path).name == "assets":
        ignored.update({"models"}.intersection(names))
    if Path(path).name == "maps":
        ignored.update(name for name in names if name.casefold().startswith("high_fell_quarries_v7"))
    return ignored


def shared_runtime_folder(library, inputs):
    """Keep the directory identity used by existing fleet and MAN receipts."""
    encoded = json.dumps(inputs, sort_keys=True).encode("utf-8")
    return library / sha256(encoded).hexdigest()[:24]


def stage_stock_files(stock, stage):
    """Copy stock support files into an unpublished stage. Shaders are optional."""
    for name in REQUIRED_FILES:
        shutil.copy2(stock / name, stage / name)
    if (stock / "shaders").is_dir():
        shutil.copytree(stock / "shaders", stage / "shaders")
    shutil.copytree(stock / "assets", stage / "assets", copy_function=copy_asset,
                    ignore=stock_asset_ignore)


def add_sidecar(destination, payload):
    with destination.open("xb") as file:
        file.write(struct.pack("<8sII", backend.PACK_MAGIC, 16, len(payload)))
        file.write(payload)


def read_sidecar(source):
    data = source.read_bytes()
    if len(data) <= 16 or struct.unpack_from("<8sII", data) != (backend.PACK_MAGIC, 16, len(data)-16):
        raise ValueError(f"Invalid local override {source.name}")
    return data[16:]


def installed_mods(library=LIBRARY):
    if not library.is_dir():
        return []
    records = []
    for path in library.glob("*/*/installed.json"):
        folder = path.parent
        if not (folder / LAUNCH_EXE).is_file():
            continue
        try:
            info = json.loads(path.read_text(encoding="utf-8"))
            records.append(Installation(folder, info["name"], info["mod_id"], info["runtime"],
                                        info.get("game_version", "0.1.4.7")))
        except (OSError, ValueError, KeyError):
            continue
    return sorted(records, key=lambda item: (item.name.casefold(), -item.folder.stat().st_mtime))


def pack_stamp(path):
    state = path.stat()
    return [state.st_size, state.st_mtime_ns]


def choose_runtime(stock, profile):
    stock_sha = digest(stock / "game.exe")
    if stock_sha == backend.STEAM_0148:
        if profile == "wl19":
            return stock, None, "0.1.4.8"
        seed = REFERENCE_RUN / VOLVO_STEAM_0148
        if not seed.is_file() or digest(seed) != VOLVO_STEAM_0148_SHA:
            raise ValueError("The verified Dunfell runtime for Groundwork 0.1.4.8 is missing or has changed.")
        return stock, seed, "0.1.4.8"
    if profile == "wl19" and stock_sha == backend.EXPECTED:
        return stock, None, "0.1.4.7"
    if profile == "volvo-full-dash":
        executable, expected = VOLVO_RUNTIME, VOLVO_BUILDER_SHA
    else:
        executable, expected = WL19_RUNTIME, WL19_BUILDER_SHA
    seed = REFERENCE_RUN / executable
    if not seed.is_file() or digest(seed) != expected:
        raise ValueError("This profile requires the tested Groundwork 0.1.4.7 runtime.")
    if digest(REFERENCE_RUN / "assets/assets.pak") != TESTED_STOCK_PACK_SHA:
        raise ValueError("The tested runtime's stock asset pack has changed.")
    return REFERENCE_RUN, seed, "0.1.4.7"


def validate_installation(item):
    folder = item.folder
    try:
        metadata = json.loads((folder / "installed.json").read_text(encoding="utf-8"))
        if (metadata["mod_id"], metadata["runtime"]) != (item.mod_id, item.runtime):
            raise ValueError("The installed runtime record has changed.")
        for relative in (*REQUIRED_FILES, "assets/rigs/wl-19.rig.ron"):
            if not (folder / relative).is_file():
                raise ValueError(f"The installed runtime is missing {relative}.")
        for relative, expected in {
            LAUNCH_EXE: metadata["runtime_sha256"],
            "assets/volvo-assets.pak": metadata["model_sha256"],
            **{f"assets/volvo-audio/{name}": expected for name, expected in metadata["audio_sha256"].items()
               if name in SOURCE_TO_DISK.values()},
        }.items():
            if digest(folder / relative) != expected:
                raise ValueError(f"The installed runtime failed validation for {relative}.")
        if pack_stamp(folder / "assets/assets.pak") != metadata["stock_pack_stamp"]:
            raise ValueError("The private runtime's stock asset package has changed.")
    except (OSError, KeyError, json.JSONDecodeError) as error:
        raise ValueError("The installed runtime is incomplete. Install a fresh copy from the package.") from error


def install(package, game=DEFAULT_GAME, library=LIBRARY):
    checked = read_package(package)
    if set(checked.audio) - SOURCE_TO_DISK.keys():
        raise ValueError("The package refers to an unsupported audio cue.")
    src = stock_files(game)
    supporting, prepared_exe, game_version = choose_runtime(src, checked.runtime)
    archive_hash = sha256()
    archive_hash.update(json.dumps([checked.mod_id, checked.name, checked.runtime]).encode())
    archive_hash.update(sha256(checked.model).digest())
    for name, clip in sorted(checked.audio.items()):
        archive_hash.update(name.encode())
        archive_hash.update(sha256(clip).digest())
    if game_version != "0.1.4.7":
        archive_hash.update(game_version.encode())
    family = library / checked.mod_id
    destination = family / archive_hash.hexdigest()[:16]
    family.mkdir(parents=True, exist_ok=True)
    record = Installation(destination, checked.name, checked.mod_id, checked.runtime, game_version)
    if (destination / "installed.json").is_file() and (destination / LAUNCH_EXE).is_file():
        validate_installation(record)
        return record
    with TemporaryDirectory(dir=family, prefix=".install-") as temp:
        stage = Path(temp) / "runtime"
        stage.mkdir()
        for file in REQUIRED_FILES:
            shutil.copy2(supporting / file, stage / file)
        shaders = supporting / "shaders"
        if not shaders.is_dir():
            shaders = src / "shaders"
        if shaders.is_dir():
            shutil.copytree(shaders, stage / "shaders")
        shutil.copytree(supporting / "assets", stage / "assets", copy_function=copy_asset, ignore=stock_asset_ignore)
        if prepared_exe is not None:
            shutil.copy2(prepared_exe, stage / LAUNCH_EXE)
        else:
            backend.build(src / "game.exe", stage / LAUNCH_EXE, render_only=True, audio=True)
        add_sidecar(stage / "assets" / "volvo-assets.pak", checked.model)
        audio = stage / "assets" / "volvo-audio"
        audio.mkdir()
        for name, clip in checked.audio.items():
            add_sidecar(audio / SOURCE_TO_DISK[name], clip)
        (stage / "installed.json").write_text(json.dumps({
            "name": checked.name, "mod_id": checked.mod_id, "runtime": checked.runtime,
            "game_version": game_version,
            "runtime_sha256": digest(stage / LAUNCH_EXE),
            "model_sha256": digest(stage / "assets" / "volvo-assets.pak"),
            "stock_pack_stamp": pack_stamp(stage / "assets" / "assets.pak"),
            "audio_sha256": {path.name: digest(path) for path in audio.iterdir()},
        }, indent=2) + "\n", encoding="utf-8")
        validate_installation(Installation(stage, checked.name, checked.mod_id, checked.runtime))
        try:
            stage.rename(destination)
        except FileExistsError:
            if not (destination / "installed.json").is_file() or not (destination / LAUNCH_EXE).is_file():
                raise
    return record


def install_packages(packages, game=DEFAULT_GAME, library=LIBRARY):
    installed, failed = [], []
    for package in packages:
        try:
            installed.append(install(package, game, library))
        except (OSError, ValueError) as error:
            failed.append((package, str(error)))
    return installed, failed


def export_current_volvo(output):
    model = REFERENCE_RUN / "Volvo Full Digital Dash.glb"
    with TemporaryDirectory(prefix="groundwork-mod-audio-") as temp:
        audio = Path(temp)
        for name, disk_name in SOURCE_TO_DISK.items():
            source = REFERENCE_RUN / "assets" / "volvo-audio" / disk_name
            if source.is_file():
                (audio / name).write_bytes(read_sidecar(source))
        return pack_vehicle(output, "Volvo L120H", model, mod_id="volvo-l120h",
                            runtime="volvo-full-dash", audio_dir=audio)


def powershell():
    return Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"


def running_game(game):
    env = os.environ.copy()
    env["GWS_LOADER_STOCK_EXE"] = str((game / "game.exe").resolve())
    env["GWS_LOADER_TEST_A"] = str(REFERENCE_RUN.resolve()) + "\\"
    env["GWS_LOADER_TEST_B"] = str((PROJECT / "Groundwork-test").resolve()) + "\\"
    check = r"""
    $match = Get-Process -ErrorAction SilentlyContinue | Where-Object {
      $_.MainWindowTitle -eq 'Groundwork Simulator' -or
      $_.ProcessName -eq 'Groundwork Vehicle Mod' -or
      $_.ProcessName -like 'Volvo *Test*' -or
      $_.ProcessName -like 'Volvo Slot 10*' -or
      $_.ProcessName -eq 'Volvo Full Digital Dash' -or
      ($_.Path -and ($_.Path -eq $env:GWS_LOADER_STOCK_EXE -or
        $_.Path.StartsWith($env:GWS_LOADER_TEST_A,[StringComparison]::OrdinalIgnoreCase) -or
        $_.Path.StartsWith($env:GWS_LOADER_TEST_B,[StringComparison]::OrdinalIgnoreCase)))
    } | Select-Object -First 1
    if($match){ $match.Id }
    """
    result = subprocess.run([str(powershell()), "-NoProfile", "-Command", check], env=env, check=True,
                            capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
    return result.stdout.strip()


@contextmanager
def launch_lock():
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    api.CreateMutexW.argtypes = (wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR)
    api.CreateMutexW.restype = wintypes.HANDLE
    api.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    api.WaitForSingleObject.restype = wintypes.DWORD
    api.ReleaseMutex.argtypes = api.CloseHandle.argtypes = (wintypes.HANDLE,)
    handle = api.CreateMutexW(None, False, "Local\\GroundworkVehicleModSlot10")
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    acquired = False
    try:
        acquired = api.WaitForSingleObject(handle, 0) in (0, 0x80)
        if not acquired:
            raise ValueError("Another Vehicle Mod Loader is starting Groundwork.")
        yield
    finally:
        if acquired:
            api.ReleaseMutex(handle)
        api.CloseHandle(handle)


def launch(mod, game=DEFAULT_GAME):
    exe = mod.folder / LAUNCH_EXE
    with launch_lock():
        if running_game(game):
            raise ValueError("Groundwork is already running. Close it before using the test slot.")
        validate_installation(mod)
        env = os.environ.copy()
        env.pop("BEVY_ASSET_ROOT", None)
        logs = mod.folder / "logs"
        logs.mkdir(exist_ok=True)
        with (logs / f"slot10-{time_ns()}.log").open("xb") as log:
            child = subprocess.Popen([str(exe), "--no-menu", "--slot", "10", "--difficulty", "creative",
                                      "--safe-mode", "--window-size", "1024x700"], cwd=mod.folder,
                                     env=env, stdout=log, stderr=subprocess.STDOUT,
                                     creationflags=subprocess.CREATE_NO_WINDOW)
        return child.pid


SHARED_LIBRARY = HERE / "Shared Runtimes"
SHARED_EXE = "Groundwork Shared Vehicle Mods.exe"
SHARED_SEED = PROJECT / "rea-backends" / "Per-machine-playtest" / "Volvo Additive Live Displays.exe"


def enabled_dealer_vehicles(packages, artwork):
    from runtime.build_shared_vehicle_dealer import EnabledVehicle

    enabled = []
    for package, _ in packages:
        thumbnail = package.thumbnail
        if thumbnail is None and package.mod_id == "volvo-l120h":
            thumbnail = (artwork / "volvo-l120h-dealer.png").read_bytes()
        enabled.append(EnabledVehicle(package.mod_id, package.name, package.model, thumbnail))
    return enabled


def prepare_man_session(addon, stock, library, vehicles, *, tipper=None, pto=None,
                        profile_name=None, builder_fingerprint=None):
    from runtime.build_shared_vehicle_dealer import build
    from runtime.vehicle_dealer_ids import MAN_DRAWBAR_DEALER_ID, MAN_BODY_DEALER_IDS, MAN_DEALER_ID, TIPPER_DEALER_ID, loader_offers

    ordered = sorted(vehicles, key=lambda entry: entry[0].mod_id)
    offers = loader_offers((package.mod_id for package, _ in ordered), man=True)
    profile = man_profile(profile_name, offers, tipper=tipper is not None)
    files = runtime_assets(addon, stock)
    drawbar = drawbar_assets(addon.payloads)
    if drawbar:
        from runtime.man_drag_runtime import CONTROL_STATE_RVA

        ini = files["Hooklift PTO.ini"]
        marker = b"[Vehicle]"
        assert ini.count(marker) == 1
        newline = b"\r\n" if b"\r\n" in ini else b"\n"
        fields = (f"TrailerControlStateRva=0x{CONTROL_STATE_RVA:08X}", "TrailerHookControls=1",
                  "TrailerCargoControls=1", "TrailerSteeringControls=1", "TrailerRadialControls=1")
        files["Hooklift PTO.ini"] = ini.replace(
            marker, newline.join((marker, *(key.encode("ascii") for key in fields))), 1)
    man_lights = None
    if json.loads(addon.payloads["patch.json"]).get("man_lights") is True:
        from runtime.man_light_routing import private_lamp_records

        man_lights = private_lamp_records(files["assets/vehicle-lights.ron"])
    files["save-profile.txt"] = profile.encode("ascii")
    art_folder = Path(getattr(sys, "_MEIPASS", PROJECT / "docs/mod-screenshots"))
    enabled = enabled_dealer_vehicles(ordered, art_folder)
    man_art = (art_folder / "man-hooklift-dealer.png").read_bytes()
    body_art = {key: (art_folder / (key.removesuffix("-body") + "-dealer.png")).read_bytes()
                for key in MAN_BODY_DEALER_IDS}
    pto_folder = Path(getattr(sys, "_MEIPASS", HERE / "NativePTO"))
    files["GroundworkPTO.dll"] = drawbar.pto if drawbar else (pto_folder / "GroundworkPTO.dll").read_bytes()
    files.pop("GroundworkHookliftPTO.dll", None)
    addons = {MAN: addon}
    if tipper:
        from runtime.compose_man_tipper import compose

        validate_cargo_pair(tipper, pto)
        addons.update({TIPPER: tipper, PTO: pto})
        files.update({
            "assets/tipper-preview.pak": tipper.payloads["tipper-preview.pak"],
            "Tipper PTO.ini": pto.payloads["Tipper PTO.ini"],
        })
    starter_map = STARTER_MAP in files and profile_name is None and not ordered and tipper is None
    if not starter_map:
        files.pop(STARTER_MAP, None)
    inputs = {
        "game_version": "0.1.4.8",
        "save_profile": profile,
        "map_profile": profile_name,
        "stock_exe_sha256": backend.STEAM_0148,
        "stock_pack_stamp": list(pack_stamp(stock / "assets" / "assets.pak")),
        "builder_sha256": builder_fingerprint or digest(Path(__file__)),
        "addon_sha256": {mod_id: {name: sha256(data).hexdigest() for name, data in package.payloads.items()}
                         for mod_id, package in addons.items()},
        "pto_sha256": sha256(files["GroundworkPTO.dll"]).hexdigest(),
        "mods": [{"id": MAN, "name": addon.metadata["name"]}] + [
            {"id": package.mod_id, "name": package.name, "package_sha256": checksum}
            for package, checksum in ordered],
        "dealer_ids": (offers | {MAN: MAN_DEALER_ID} | MAN_BODY_DEALER_IDS
                       | ({TIPPER: TIPPER_DEALER_ID} if tipper else {})
                       | ({"man-hooklift-drag": MAN_DRAWBAR_DEALER_ID} if drawbar else {})),
        "man_thumbnail_sha256": sha256(man_art).hexdigest(),
        "body_thumbnail_sha256": {key: sha256(image).hexdigest() for key, image in body_art.items()},
        "thumbnail_sha256": {mod.mod_id: sha256(mod.thumbnail).hexdigest()
                             for mod in enabled if mod.thumbnail is not None},
        "requires_menu": True,
        "starter_map": starter_map,
    }
    target = shared_runtime_folder(library, inputs)
    if not target.exists():
        library.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=library, prefix=".man-staging-") as temporary:
            stage = Path(temporary) / "shared"
            stage.mkdir()
            for file in REQUIRED_FILES:
                shutil.copy2(stock / file, stage / file)
            shutil.copytree(stock / "shaders", stage / "shaders", copy_function=copy_asset)
            shutil.copytree(stock / "assets", stage / "assets", copy_function=copy_asset,
                            ignore=stock_asset_ignore)
            for name, data in files.items():
                destination = stage / name
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(data)
            seed = Path(temporary) / "man.exe"
            build_man(stock / "game.exe", addon, seed, profile.encode("ascii"), unified_pto=tipper is None)
            if tipper:
                uk_seed = Path(temporary) / "tipper.exe"
                combined = Path(temporary) / "combined.exe"
                build_seed(stock / "game.exe", tipper, uk_seed)
                compose(stock / "game.exe", seed, uk_seed, combined)
                seed = combined
            build(seed, stage / SHARED_EXE, enabled, tipper=tipper is not None,
                  man_seed=digest(seed), man_art=man_art, body_art=body_art, man_lights=man_lights,
                  man_drawbar=drawbar is not None, drawbar_art=drawbar.art if drawbar else None,
                  drawbar_assets=drawbar)
            if drawbar is None:
                patch_pto_gameplay_gate(stage / SHARED_EXE, man=True)
            receipt = inputs | {"runtime_sha256": digest(stage / SHARED_EXE)}
            (stage / "shared.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
            try:
                stage.rename(target)
            except FileExistsError:
                if not target.is_dir():
                    raise
    receipt = json.loads((target / "shared.json").read_text(encoding="utf-8"))
    if (any(receipt.get(key) != value for key, value in inputs.items())
            or receipt["runtime_sha256"] != digest(target / SHARED_EXE)
            or any(digest(target / name) != sha256(data).hexdigest()
                   for name, data in files.items() if name not in ("Hooklift PTO.ini", "Tipper PTO.ini"))):
        raise ValueError("The prepared Tarwick runtime changed on disk.")
    saves = Path(os.environ["APPDATA"])
    seed_controls(saves, profile)
    if starter_map:
        seed_starter(saves, addon, profile, target)
    return target


def prepare_shared(packages, game=DEFAULT_GAME, library=SHARED_LIBRARY, *,
                   builder_fingerprint=None, profile_name=None, dial_package=None):
    """Stage a checked Steam runtime with this selection of packages."""
    from runtime import build_shared_vehicle_dealer as dealer
    from runtime.steam_01410_layout import GAME_SHA256
    from runtime.vehicle_dealer_ids import TIPPER_DEALER_ID, runtime_save_profile, loader_offers

    profile = dealer.map_profile(profile_name) if profile_name is not None else None
    packages = tuple(packages)
    from runtime.vehicle_dealer_ids import STEAM_01410_LOADER_IDS
    # Include the Redmere trailer, three equipment packages and scenery.
    # The dial is passed separately. Older builds still validate their own offer slots.
    capacity = max(len(dealer.OFFER_SLOTS), len(STEAM_01410_LOADER_IDS) + 1)
    if not packages or len(packages) > capacity + 3 + len(SCENERY):
        raise ValueError("Choose supported vehicle packages and their dependencies.")
    stock = stock_files(game)
    game_hash = digest(stock / "game.exe")
    if game_hash not in {backend.STEAM_0148, GAME_SHA256}:
        raise ValueError("Shared vehicles require the checked Steam 0.1.4.8 or 0.1.4.10 build.")
    addons = {}
    vehicles = []
    package_hashes = {}
    for path in packages:
        if path.suffix.casefold() == ".gwsmod":
            addon = read_addon(path)
            mod_id = addon.metadata["mod_id"]
            if mod_id == DIAL:
                raise ValueError("Apply the Control Dial after preparing the game runtime.")
            if mod_id in addons:
                raise ValueError(f"Duplicate add-on: {mod_id}")
            addons[mod_id] = addon
        else:
            vehicle = read_package(path)
            mod_id = vehicle.mod_id
        if mod_id in package_hashes:
            raise ValueError(f"Select only one package for mod ID {mod_id}.")
        package_hashes[mod_id] = checksum = package_digest(path)
        if path.suffix.casefold() != ".gwsmod":
            vehicles.append((vehicle, checksum))
    if game_hash == GAME_SHA256:
        if dial_package is not None:
            dial = read_addon(dial_package)
            if dial.metadata["mod_id"] != DIAL:
                raise ValueError("Choose the Groundwork Control Dial package.")
            addons[DIAL] = dial
            package_hashes[DIAL] = package_digest(dial_package)
        sys.path.insert(0, str(HERE / "Steam01410"))
        from fleet_runtime_01410 import prepare

        frozen = getattr(sys, "_MEIPASS", None)
        resources = Path(frozen) / "Steam01410" if frozen else HERE / "Steam01410" / "build"
        artwork = Path(frozen) if frozen else PROJECT / "docs/mod-screenshots"
        builder = builder_fingerprint or sha256(b"".join(
            path.read_bytes() for path in sorted((HERE / "Steam01410").rglob("*.py"))
        )).hexdigest()
        return prepare(stock, library, vehicles, addons, package_hashes, profile_name,
                       resources, artwork, builder)
    if addons.keys() & SCENERY.keys():
        raise ValueError("Scenery replacements require Groundwork Steam 0.1.4.10.")
    if any(v.runtime.startswith("stock-") for v, _ in vehicles):
        raise ValueError("Stock model replacements require Steam 0.1.4.10.")
    if any(v.runtime in {"tt64-tractor", "ex76-excavator"} for v, _ in vehicles):
        raise ValueError("The selected tractor or excavator requires Groundwork Steam 0.1.4.10.")
    if dial_package is not None:
        raise ValueError("Apply the Control Dial after preparing the Steam 0.1.4.8 runtime.")
    tipper = addons.get(TIPPER)
    pto = addons.get(PTO)
    man = addons.get(MAN)
    if tipper and not pto:
        raise ValueError("Enable Groundwork PTO. It is required by the UK Aggregate Tipper.")
    if man:
        return prepare_man_session(man, stock, library, vehicles, tipper=tipper, pto=pto,
                                   profile_name=profile_name, builder_fingerprint=builder_fingerprint)
    if pto and not tipper:
        raise ValueError("Groundwork PTO is a dependency of the UK Aggregate Tipper.")
    if len(vehicles) > len(dealer.OFFER_SLOTS) or (not vehicles and not tipper):
        raise ValueError(f"Choose a trailer or between 1 and {len(dealer.OFFER_SLOTS)} loader packages.")
    verified = sorted(vehicles, key=lambda entry: entry[0].mod_id)
    identifiers = [package.mod_id for package, _ in verified] + list(addons)
    if len(set(identifiers)) != len(identifiers):
        raise ValueError("Select only one package for each distinct mod ID.")
    stock_executable = stock / "game.exe"
    use_live_display = (not tipper and any(package.runtime == "volvo-full-dash" for package, _ in verified)
                        and SHARED_SEED.is_file() and digest(SHARED_SEED) == dealer.INPUT_SHA256)
    source_executable = SHARED_SEED if use_live_display else stock_executable
    addon_files = {"steam_appid.txt": b"5306540\r\n"} if not use_live_display else {}
    if tipper:
        validate_cargo_pair(tipper, pto)
        addon_files.update({"assets/tipper-preview.pak": tipper.payloads["tipper-preview.pak"], **pto.payloads})
        pto_folder = Path(getattr(sys, "_MEIPASS", HERE / "NativePTO"))
        addon_files["GroundworkTipperPTO.dll"] = (pto_folder / "GroundworkPTO.dll").read_bytes()

    artwork = Path(getattr(sys, "_MEIPASS", PROJECT / "docs/mod-screenshots"))
    enabled = enabled_dealer_vehicles(verified, artwork)
    offers = loader_offers(mod.mod_id for mod in enabled)
    save_profile = runtime_save_profile(profile_name, offers, tipper)
    inputs = {
        "game_version": "0.1.4.8",
        "save_profile": save_profile,
        "dealer_ids": offers | ({TIPPER: TIPPER_DEALER_ID} if tipper else {}),
        "map_profile": profile_name,
        "thumbnail_sha256": {mod.mod_id: sha256(mod.thumbnail).hexdigest()
                             for mod in enabled if mod.thumbnail is not None},
        "stock_exe_sha256": backend.STEAM_0148,
        "stock_pack_stamp": list(pack_stamp(stock / "assets" / "assets.pak")),
        "template_sha256": seed_fingerprint(tipper) if tipper else dealer.INPUT_SHA256 if use_live_display else backend.STEAM_0148,
        "addon_sha256": {mod_id: {name: sha256(data).hexdigest() for name, data in addon.payloads.items()}
                         for mod_id, addon in addons.items()},
        "pto_sha256": sha256(addon_files["GroundworkTipperPTO.dll"]).hexdigest() if tipper else None,
        "builder_sha256": builder_fingerprint or digest(Path(dealer.__file__)),
        "mods": [{"id": package.mod_id, "name": package.name, "package_sha256": checksum}
                 for package, checksum in verified],
    }
    target = shared_runtime_folder(library, inputs)

    def verify_prepared():
        record = json.loads((target / "shared.json").read_text(encoding="utf-8"))
        if (any(record.get(key) != value for key, value in inputs.items())
                or record.get("runtime_sha256") != digest(target / SHARED_EXE)
                or list(pack_stamp(target / "assets" / "assets.pak")) != inputs["stock_pack_stamp"]
                or any(not (target / name).is_file() or digest(target / name) != sha256(data).hexdigest()
                       for name, data in addon_files.items() if name != "Tipper PTO.ini")):
            raise ValueError(f"The prepared shared runtime changed on disk: {target}")
        if pto and not (target / "Tipper PTO.ini").exists():
            try:
                with (target / "Tipper PTO.ini").open("xb") as config:
                    config.write(pto.payloads["Tipper PTO.ini"])
            except FileExistsError:
                pass
        return target

    if target.is_dir():
        return verify_prepared()
    library.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=library, prefix=".staging-") as temporary:
        stage = Path(temporary) / "shared"
        stage.mkdir()
        stage_stock_files(stock, stage)
        executable = stage / SHARED_EXE
        if tipper:
            if enabled:
                seed = Path(temporary) / "tipper.exe"
                build_seed(stock_executable, tipper, seed)
                dealer.build(seed, executable, enabled, tipper=True, profile_name=profile_name)
            else:
                build_seed(stock_executable, tipper, executable, profile=profile)
            patch_pto_gameplay_gate(executable)
        else:
            dealer.build(source_executable, executable, enabled, profile_name=profile_name)
        for name, data in addon_files.items():
            (stage / name).write_bytes(data)
        receipt = inputs | {"runtime_sha256": digest(stage / SHARED_EXE)}
        (stage / "shared.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        try:
            stage.rename(target)
        except FileExistsError:
            return verify_prepared()
    return target


def launch_shared(packages, game=DEFAULT_GAME, library=SHARED_LIBRARY, *,
                  slot=10, window_size="1024x700", safe_mode=True):
    if type(slot) is not int or not 1 <= slot <= 10:
        raise ValueError("Choose a save slot from 1 to 10.")
    width, separator, height = window_size.partition("x")
    if not separator or not (width.isdecimal() and height.isdecimal()
                            and 800 <= int(width) <= 3840 and 600 <= int(height) <= 2160):
        raise ValueError("Choose a valid window size.")
    flags = ["--no-menu", "--slot", str(slot), "--difficulty", "creative",
             "--window-size", window_size]
    if safe_mode:
        flags.append("--safe-mode")
    with launch_lock():
        if running_game(game):
            raise ValueError("Groundwork is already running. Close it before starting the shared test.")
        folder = prepare_shared(packages, game, library)
        env = os.environ.copy()
        env.pop("BEVY_ASSET_ROOT", None)
        with (folder / f"slot{slot}-{time_ns()}.log").open("xb") as log:
            child = subprocess.Popen(
                [str(folder / SHARED_EXE), *flags],
                cwd=folder, env=env, stdout=log, stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        return child.pid
