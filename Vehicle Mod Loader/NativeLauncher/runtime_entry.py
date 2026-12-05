"""Entry point for the bundled shared-vehicle build helper."""

import argparse
import json
from pathlib import Path
import sys

import vehicle_runtime
from vehicle_man import save_profile as man_save_profile
from vehicle_tipper import read_addon
from control_dial import build_dial, read_manifest as read_dial


def main():
    if sys.argv[1:2] == ["--author"]:
        from modkit import main as author

        sys.exit(author(sys.argv[2:]))
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--game", type=Path)
    parser.add_argument("--library", type=Path)
    parser.add_argument("--validate", type=Path)
    parser.add_argument("--control-dial", type=Path, nargs=3, metavar=("PACKAGE", "SOURCE", "OUTPUT"))
    parser.add_argument("--profile")
    parser.add_argument("--save-profile-only", action="store_true")
    parser.add_argument("--has-tipper", action="store_true")
    parser.add_argument("--has-man", action="store_true")
    parser.add_argument("packages", type=Path, nargs="*")
    args = parser.parse_args()
    if args.control_dial:
        package, source, output = args.control_dial
        read_dial(package)
        build_dial(source, output)
        return
    if args.validate:
        if args.validate.suffix.casefold() == ".gwsmod":
            metadata = read_addon(args.validate).metadata
        else:
            package = vehicle_runtime.read_package(args.validate)
            metadata = {"name": package.name, "mod_id": package.mod_id}
        print(json.dumps(metadata, ensure_ascii=True))
        return
    if args.save_profile_only:
        if args.has_man:
            print(man_save_profile(args.profile, (str(item) for item in args.packages), tipper=args.has_tipper))
            return
        from vehicle_dealer_ids import loader_offers, runtime_save_profile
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
                                         builder_fingerprint=fingerprint, profile_name=args.profile))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
