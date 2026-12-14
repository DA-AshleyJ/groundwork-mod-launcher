"""Prepare the checked Steam fleet from packages accepted by the launcher."""
import fw30x

from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

from assemble_qa import assemble
from cab_camera_runtime_01410 import DLL as CAB_CAMERA_DLL
from stock_rigs import STOCK
from build_playthrough_models import build, check_glb, fleet_payloads, unpack_model
from crane_panel_runtime_01410 import DLL as CRANE_PANEL_DLL
from drawbar_motion_01410 import checked_track
from runtime.steam_01410_layout import GAME_SHA256, GAME_VERSION, fleet_save_profile
from volvo_dash_01410 import ART
from EC530EL.runtime_live import DLL as EXCAVATOR_DLL
from vehicle_man import MAN, carrier_hook_motion, drawbar_assets
from vehicle_package import JD50G_ID, EWR_ID, Q52_ID, CRANE_ID, EC530EL_ID, EC950EL_ID
from vehicle_tipper import DIAL, PTO, TIPPER, TIPPER_RIG_MEMBER, validate_cargo_pair

UK_TIPPER_FILES = ("tipper_bed.dll", "tipper_visual.dll", "tipper_walk.dll")
MAN_FILES = ("man_tipper_visual.dll", "man_drag_actuator.dll")


def scania_cab_placements(stock, cab_rig):
    """Add model-specific placements without altering a stock tractor's entries."""
    number = rb"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"
    vector = rb"\(\s*" + number + rb"\s*,\s*" + number + rb"\s*,\s*" + number + rb"\s*\)"
    result = {}
    for name in ("cabin-cameras.ron", "seated-workers.ron"):
        path = "assets/" + name
        original = (stock / path).read_bytes()
        native = re.search(rb'"tt-64"\s*:\s*(' + vector + rb')', original)
        if native is None or not original.rstrip().endswith(b"}"):
            raise ValueError(f"Unsupported TT-64 placement table in {name}.")
        # Seated-worker entries are offsets from the game's seated pose,
        # unlike cabin-camera entries, which are absolute vehicle coordinates.
        value = str(cab_rig.eye if name == "cabin-cameras.ron" else cab_rig.seat_trim).encode("ascii")
        closing = original.rindex(b"}")
        entries = b"".join(b'    "' + key + b'": ' + value + b",\n"
                           for key in (b"sg500", b"scania-xt-6x4")
                           if b'"' + key + b'"' not in original)
        result[path] = original[:closing] + entries + original[closing:]
    return result


def prepare(stock, library, vehicles, addons, package_hashes, profile, resources, artwork, builder):
    with fw30x.session(vehicles):
        if fw30x.active():
            resources = resources / fw30x.variant().upper()
        return _prepare(stock, library, vehicles, addons, package_hashes, profile, resources, artwork, builder)


def _prepare(stock, library, vehicles, addons, package_hashes, profile, resources, artwork, builder):
    from vehicle_runtime import (
        SHARED_EXE, digest, pack_stamp, shared_runtime_folder, stage_stock_files,
    )

    from vehicle_tipper import SCENERY
    scenery = {k: addons[k] for k in SCENERY if k in addons}
    replacements = {}
    dada = None
    by_id = {}
    for vehicle, _ in vehicles:
        if vehicle.mod_id == "dada-low-loader":
            if (vehicle.runtime != "stock-platform-trailer" or not vehicle.thumbnail
                or sha256(vehicle.model).hexdigest() not in ("6e16f9b8a8bd58c57cc4e518f70dccd3cc1c79bbc7cf689f8c85e35650f3e582",
                    "da7bd733fc41cb49461dbb0dc9e09c0f466d2f5eeef4ce4888fdcc14b8f98c59")):
                raise ValueError("This launcher needs the matching Redmere telescopic trailer model.")
            dada = vehicle
        elif vehicle.runtime in STOCK and vehicle.mod_id not in (JD50G_ID, EWR_ID, Q52_ID):
            asset = STOCK[vehicle.runtime][0]
            if asset in replacements:
                raise ValueError("Select only one replacement for " + vehicle.runtime[6:])
            replacements[asset] = check_glb(vehicle.model)
        else:
            by_id[vehicle.mod_id] = vehicle
    from runtime.vehicle_dealer_ids import studio_loader
    local = studio_loader(by_id)
    local_ids = {local.mod_id} if local else set()
    if len(by_id) + len(replacements) + int(dada is not None) != len(vehicles) or by_id.keys() - local_ids - {"volvo-l120h", "scania-xt-6x4", EC530EL_ID, EC950EL_ID, fw30x.ID, fw30x.LARGE, CRANE_ID, JD50G_ID, EWR_ID, Q52_ID}:
        raise ValueError("Select one package per supported Steam 0.1.4.10 vehicle.")
    from q52_runtime_01410 import q52_recordings
    q52 = by_id.get(Q52_ID)
    q52_pcm = q52_recordings(q52)
    volvo = local or by_id.get("volvo-l120h")
    from l120h_audio_01410 import for_model as audio_routes

    l120h_audio = audio_routes(volvo)
    scania = by_id.get("scania-xt-6x4")
    from l120h_audio_01410 import loader_recordings, scania_recordings
    loader_pcm = loader_recordings(volvo)
    truck_pcm = scania_recordings(scania)
    scania_audio = audio_routes(scania)
    ec530el = by_id.get(EC530EL_ID)
    ec950el = by_id.get(fw30x.selected() if fw30x.active() else EC950EL_ID)
    crane = by_id.get(CRANE_ID)
    ewr = by_id.get(EWR_ID)
    jd50g = by_id.get(JD50G_ID)
    jd50g_audio = audio_routes(jd50g)
    man, tipper, pto = (addons.get(mod_id) for mod_id in (MAN, TIPPER, PTO))
    if not (man or tipper or vehicles or scenery):
        raise ValueError("Choose a vehicle or trailer that uses Groundwork PTO.")
    if tipper:
        validate_cargo_pair(tipper, pto)
    elif pto:
        raise ValueError("Select the UK Aggregate Tipper to use its PTO package.")
    drawbar = drawbar_assets(man.payloads) if man else None
    live_dash = bool((volvo and volvo.runtime == "volvo-full-dash") or scania)
    if man and drawbar is None:
        raise ValueError("The Tarwick package needs the drawbar assets for Steam 0.1.4.10.")
    ec530_rig = ec950_rig = None
    if ec950el:
        from excavator_rig import read_rig

        ec950_rig = read_rig(ec950el.rig, ec950el.mod_id)
    excavator_display = ec530el or (ec950_rig and ec950_rig.get("cabin_display"))
    native_files = (
        (CAB_CAMERA_DLL,)
        + (("GroundworkPTO.dll",) if man or tipper else ())
        + (MAN_FILES if man else (("man_tipper_visual.dll",) if tipper else ()))
        + (("dada.dll",) if dada else ())
        + (UK_TIPPER_FILES if tipper else ())
        + ((EXCAVATOR_DLL,) if excavator_display or truck_pcm or loader_pcm or q52_pcm else ())
        + ((CRANE_PANEL_DLL,) if crane else ())
        + (("EwrWheels.dll",) if ewr else ())
    )
    if any(not (resources / name).is_file() for name in native_files):
        raise ValueError("The launcher needs its Steam 0.1.4.10 native runtime files.")
    man_lights = hook_track = None
    if man:
        man_assets = resources if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
        man_lights = (man_assets / "man-vehicle-lights.ron").read_bytes()
        hook_track = carrier_hook_motion(man.payloads)
        if hook_track is None:
            hook_track = (man_assets / "truck-hook-motion.bin").read_bytes()

    if profile is None:
        profile = fleet_save_profile(set(package_hashes) - {DIAL} - scenery.keys())
    sidecars = {
        CAB_CAMERA_DLL: (resources / CAB_CAMERA_DLL).read_bytes(),
        "steam_appid.txt": b"5306540\r\n",
        "save-profile.txt": profile.encode("ascii"),
    }
    if ec950el:
        from ec950_rig_01410 import rig_ron

        sidecars[f"assets/rigs/{fw30x.variant()}.rig.ron" if fw30x.active() else "assets/rigs/v0950.rig.ron"] = rig_ron(ec950_rig)
    if ec530el and ec530el.rig is not None:
        from ec530_rig import read_ec530_rig

        ec530_rig = read_ec530_rig(ec530el.rig)
    if loader_pcm:
        sidecars["l120h.pcm"] = loader_pcm
        sidecars[EXCAVATOR_DLL] = (resources / EXCAVATOR_DLL).read_bytes()
    if truck_pcm:
        sidecars["scania-v8.pcm"] = truck_pcm
        sidecars[EXCAVATOR_DLL] = (resources / EXCAVATOR_DLL).read_bytes()
    if q52_pcm:
        sidecars["q52.pcm"] = q52_pcm
    if excavator_display or q52:
        from camera_scenery_01410 import SCENERY_FILE, bake

        sidecars[EXCAVATOR_DLL] = (resources / EXCAVATOR_DLL).read_bytes()
        sidecars[SCENERY_FILE] = bake(stock / "assets/maps/main-map.groundwork-simulator-map", stock / "assets")
    scania_cab_rig = None
    if scania:
        from scania_cab_binding_01410 import read_cab_rig

        if not scania.rig:
            raise ValueError("The Rookden R48 package requires its articulated tractor rig.")
        sidecars["assets/rigs/scania-xt-6x4.rig.ron"] = scania.rig
        scania_cab_rig = read_cab_rig(scania.rig)
        sidecars.update(scania_cab_placements(stock, scania_cab_rig))
    if crane:
        if not crane.rig:
            raise ValueError("The Cragmere C54 package requires its crane rig.")
        from crane_rig_01410 import RIG_ASSET, rig_ron

        crane_rig = rig_ron(json.loads(crane.rig))
        sidecars[CRANE_PANEL_DLL] = (resources / CRANE_PANEL_DLL).read_bytes()
        sidecars[RIG_ASSET] = crane_rig
        sidecars["assets/rigs/dr-64.rig.ron"] = crane_rig
    if man or tipper:
        sidecars["GroundworkPTO.dll"] = (resources / "GroundworkPTO.dll").read_bytes()
    if tipper:
        sidecars["Tipper PTO.ini"] = pto.payloads["Tipper PTO.ini"]
    if man:
        for name in ("Hooklift PTO.ini", "hooklift-hydraulic.wav"):
            sidecars[name] = man.payloads[name]
        # The stock save loader restores dealer trucks by the runtime-spawn-
        # prefix. Keep the packaged PTO panel bound to that same identity.
        from dealer_catalogue_01410 import MAN_ID
        sidecars["Hooklift PTO.ini"] = sidecars["Hooklift PTO.ini"].replace(
            b"SpawnId=hooklift-probe-truck", b"SpawnId=" + MAN_ID)
    if ewr:
        sidecars["EwrWheels.dll"] = (resources / "EwrWheels.dll").read_bytes()
    inputs = {
        "game_version": GAME_VERSION,
        "save_profile": profile,
        "stock_exe_sha256": GAME_SHA256,
        "stock_pack_stamp": list(pack_stamp(stock / "assets" / "assets.pak")),
        "builder_sha256": builder,
        "volvo_dash_art_sha256": digest(ART) if live_dash else None,
        "control_dial_sha256": package_hashes.get(DIAL),
        "package_sha256": package_hashes,
        "native_sha256": {name: digest(resources / name) for name in native_files},
        "man_lights_sha256": sha256(man_lights).hexdigest() if man_lights else None,
        "man_hook_motion_sha256": sha256(hook_track).hexdigest() if hook_track else None,
        "sidecar_sha256": {name: sha256(data).hexdigest() for name, data in sidecars.items()},
    }
    if scenery:
        inputs["scenery_assets"] = {name: {k: sha256(v).hexdigest() for k, v in addon.payloads.items()}
                                     for name, addon in scenery.items()}
    if l120h_audio:
        inputs["l120h_audio_sha256"] = {key.decode("ascii"): sha256(clip).hexdigest()
                                        for key, _, clip in l120h_audio.values()}
    if scania_audio:
        inputs["scania_audio_sha256"] = {key.decode("ascii"): sha256(clip).hexdigest()
                                         for key, _, clip in scania_audio.values()}
    if jd50g_audio:
        inputs["jd50g_audio_sha256"] = {key.decode("ascii"): sha256(clip).hexdigest()
                                       for key, _, clip in jd50g_audio.values()}
    target = shared_runtime_folder(library, inputs)

    def verify():
        record = json.loads((target / "shared.json").read_text(encoding="utf-8"))
        if (any(record.get(name) != value for name, value in inputs.items())
                or record.get("runtime_sha256") != digest(target / SHARED_EXE)
                or list(pack_stamp(target / "assets" / "assets.pak")) != inputs["stock_pack_stamp"]
                or any(digest(target / name) != checksum
                       for name, checksum in inputs["sidecar_sha256"].items())):
            raise ValueError(f"The prepared Steam 0.1.4.10 runtime changed on disk: {target}")
        return target

    if target.exists():
        return verify()

    payloads = fleet_payloads(
        unpack_model(man.payloads["assets/man-carrier.pak"]) if man else None,
        check_glb(drawbar.model) if drawbar else None,
        unpack_model(man.payloads["assets/volvo-assets.pak"]) if man else None,
        check_glb(volvo.model) if volvo else None,
        unpack_model(tipper.payloads["tipper-preview.pak"]) if tipper else None,
        artwork, rigged_man=True, scania=scania, ec530el=ec530el, ec950el=ec950el, crane=crane, jd50g=jd50g, ewr=ewr, q52=q52,
        drawbar_art=drawbar.art if drawbar else None, loader_art=volvo.thumbnail if volvo else None,
    )
    # Stock asset keys already exist in the native index. The existing decoder
    # serves the GLB, retaining the stock constructor, controls, rig and dealer ID.
    payloads.update(replacements)
    for addon in scenery.values():
        for key, data in addon.payloads.items():
            asset = key.encode("ascii")
            if asset in payloads:
                raise ValueError("Multiple replacements for " + key)
            payloads[asset] = check_glb(data) if key.endswith(".glb") else data
    if dada:
        from build_playthrough_models import DADA_KEY, DADA_CARD
        payloads.update({DADA_KEY:check_glb(dada.model), DADA_CARD:dada.thumbnail})
    library.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=library) as temporary:
        folder = Path(temporary)
        stage = folder / "runtime"
        stage.mkdir()
        model_exe = folder / "models.exe"
        build(stock / "game.exe", model_exe, profile, payloads,
              preserve_hitches=bool(man), preserve_restraints=bool(man),
              man_lights=man_lights, volvo_lights=bool(volvo and not local), volvo_dash=live_dash,
              drawbar_track=checked_track(drawbar.track, drawbar.model) if drawbar else None,
              ec530_rig=ec530_rig, ec950_rig=ec950_rig, scania_cab_rig=scania_cab_rig,
              l120h_audio=l120h_audio, jd50g_audio=jd50g_audio, scania_audio=scania_audio, truck_mixer=bool(truck_pcm or loader_pcm or q52_pcm),
              ewr_tyre=ewr.audio["Bucket_empty_travel.wav"] if ewr else None)
        executable = stage / SHARED_EXE
        if not (by_id or (addons.keys() - scenery.keys()) or dada):
            # Pure replacement sets have no dealer rows or optional equipment.
            from dealer_catalogue_01410 import build as build_dealer
            build_dealer(model_exe, executable, expected_sha=digest(model_exe),
                         man=False, volvo=False, cab_camera=True)
        else:
            assemble(model_exe, executable, resources, dada=bool(dada), cab_camera=True,
                 listings={(b"volvo-l120h" if item is local else key.encode()): item.listing
                           for key, item in by_id.items() if item.listing},
                 walk=bool(tipper), visual=bool(tipper),
                     man_seat=bool(man), previews=True, pto=bool(man or tipper), man_pto=bool(man),
                     legacy_drawbar=bool(drawbar), drawbar_track=drawbar.track if drawbar else None,
                     hook_track=hook_track,
                     custom_dial=DIAL in addons, man=bool(man), volvo=bool(volvo), scania=bool(scania),
                     ec530el=bool(ec530el), ec950el=bool(ec950el), crane=bool(crane), jd50g=bool(jd50g), ewr=bool(ewr), q52=bool(q52), uk_tipper=bool(tipper),
                     tipper_rig=tipper.payloads.get(TIPPER_RIG_MEMBER) if tipper else None,
                     consume_source=True)
        stage_stock_files(stock, stage)
        for name, data in sidecars.items():
            destination = stage / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            # Stock loose assets may be hardlinked. Replace the directory
            # entry instead of writing through to the player's Steam install.
            private_copy = folder / "sidecar.tmp"
            private_copy.write_bytes(data)
            private_copy.replace(destination)
        receipt = inputs | {"runtime_sha256": digest(executable)}
        (stage / "shared.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
        try:
            stage.rename(target)
        except FileExistsError:
            return verify()
    return target
