"""Entry point for the bundled shared-vehicle build helper."""

import argparse
import json
from pathlib import Path
import sys

import vehicle_runtime
from vehicle_man import save_profile as man_save_profile
from vehicle_tipper import read_addon
from runtime.control_dial import MOD_ID as DIAL, build_dial
from package_protection import generate_key, package_digest, seal_package


def main():
    if sys.argv[1:2] == ["--author"]:
        from modkit import main as author

        sys.exit(author(sys.argv[2:]))
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--game", type=Path)
    parser.add_argument("--library", type=Path)
    parser.add_argument("--validate", type=Path)
    parser.add_argument("--generate-package-key", action="store_true")
    parser.add_argument("--seal-package", type=Path, nargs=2, metavar=("SOURCE", "OUTPUT"))
    parser.add_argument("--key-file", type=Path)
    parser.add_argument("--control-dial", type=Path, nargs=3, metavar=("PACKAGE", "SOURCE", "OUTPUT"))
    parser.add_argument("--isolate-map", type=Path, nargs=2, metavar=("SOURCE", "OUTPUT"))
    parser.add_argument("--check-normal-save", nargs=2, metavar=("SAVE", "DIFFICULTY"))
    parser.add_argument("--copy-without-vehicle-mod", nargs=3, metavar=("SOURCE", "COPY", "MOD_ID"))
    parser.add_argument("--copy-high-fell-update", nargs=3, metavar=("SOURCE", "COPY", "MAP"))
    parser.add_argument("--prepare-worksite-resources", type=Path, metavar="RUNTIME")
    parser.add_argument("--quarry-placement-runtime", type=Path, nargs=4,
                        metavar=("SOURCE", "OUTPUT", "MAP", "JSON"))
    parser.add_argument("--profile")
    parser.add_argument("--dial-package", type=Path)
    parser.add_argument("--save-profile-only", action="store_true")
    parser.add_argument("--steam-01410-fleet-profile", action="store_true")
    parser.add_argument("--has-tipper", action="store_true")
    parser.add_argument("--has-man", action="store_true")
    parser.add_argument("packages", type=Path, nargs="*")
    args = parser.parse_args()
    if args.generate_package_key:
        print(generate_key())
        return
    if args.seal_package:
        if not args.key_file:
            parser.error("--seal-package requires --key-file")
        source, output = args.seal_package
        validate(source)
        seal_package(source, output, args.key_file)
        return
    if args.isolate_map:
        from runtime.steam_01410_layout import isolate_profile

        if args.profile is None:
            parser.error("--isolate-map requires --profile")
        isolate_profile(*args.isolate_map, args.profile)
        return
    if args.check_normal_save:
        from normal_save import verify

        try:
            print(json.dumps(verify(*args.check_normal_save)))
        except (ValueError, OSError):
            raise
        except Exception as error:
            raise ValueError("The Groundwork checkpoint could not be verified.") from error
        return
    if args.copy_without_vehicle_mod:
        from remove_save_vehicle import copy_without_vehicle

        try:
            copy_without_vehicle(*args.copy_without_vehicle_mod)
        except ValueError as error:
            parser.exit(1, str(error) + "\n")
        return
    if args.copy_high_fell_update:
        from upgrade_high_fell_save import upgrade

        upgrade(*args.copy_high_fell_update)
        return
    if args.prepare_worksite_resources:
        from EC530EL.runtime_live import DLL
        from camera_scenery_01410 import SCENERY_FILE, atomic_write, worksite_scenery

        runtime = args.prepare_worksite_resources
        if (runtime / DLL).is_file():
            assets = runtime / "assets"
            game_assets = args.game / "assets" if args.game else assets
            payload = worksite_scenery(assets / "maps/main-map.groundwork-simulator-map", game_assets, args.library)
            atomic_write(runtime / SCENERY_FILE, payload)
        return
    if args.quarry_placement_runtime:
        from quarry_placements_01410 import install

        install(*args.quarry_placement_runtime, args.profile or "")
        return
    if args.control_dial:
        package, source, output = args.control_dial
        if read_addon(package).metadata["mod_id"] != DIAL:
            raise ValueError("Choose the Groundwork Control Dial package.")
        build_dial(source, output)
        return
    if args.validate:
        metadata = validate(args.validate)
        print(json.dumps(metadata, ensure_ascii=True))
        return
    if args.save_profile_only:
        if args.steam_01410_fleet_profile:
            from runtime.steam_01410_layout import fleet_save_profile

            print(fleet_save_profile(map(str, args.packages)))
            return
        if args.has_man:
            print(man_save_profile(args.profile, (str(item) for item in args.packages), tipper=args.has_tipper))
            return
        from runtime.vehicle_dealer_ids import loader_offers, runtime_save_profile
        print(runtime_save_profile(args.profile, loader_offers(str(item) for item in args.packages), args.has_tipper))
        return
    if not args.game or not args.library or not args.packages:
        parser.error("A game folder, runtime library and vehicle package are required.")
    vehicle_runtime.PROJECT = args.project
    vehicle_runtime.SHARED_SEED = (
        args.project / "rea-backends" / "Per-machine-playtest" / "Volvo Additive Live Displays.exe"
    )
    fingerprint = vehicle_runtime.digest(Path(sys.executable)) if getattr(sys, "frozen", False) else None
    print(vehicle_runtime.prepare_shared(args.packages, args.game, args.library,
                                         builder_fingerprint=fingerprint, profile_name=args.profile,
                                         dial_package=args.dial_package))


def validate(path):
    if path.suffix.casefold() == ".gwsmod":
        metadata = read_addon(path).metadata
    elif path.suffix.casefold() == ".gwsvehicle":
        package = vehicle_runtime.read_package(path)
        from stock_rigs import STOCK
        from vehicle_package import EWR_ID, JD50G_ID, Q52_ID

        replacement = package.runtime in STOCK and package.mod_id not in (JD50G_ID, Q52_ID, EWR_ID, "dada-low-loader")
        metadata = {"name": package.name, "mod_id": package.mod_id,
                    "stock_target": package.runtime[6:].upper() if replacement else ""}
    else:
        raise ValueError("Choose a Groundwork vehicle or runtime add-on package.")
    return {**metadata, "content_sha256": package_digest(path)}


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        if isinstance(error, OSError):
            import traceback
            frame = traceback.extract_tb(error.__traceback__)[-1]
            print(f"{Path(frame.filename).name}:{frame.lineno} ({frame.name})", file=sys.stderr)
        print(str(error), file=sys.stderr)
        sys.exit(1)
