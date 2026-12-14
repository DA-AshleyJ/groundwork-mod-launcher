"""Assemble checked Steam 0.1.4.10 components in a disposable QA directory."""

from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from struct import pack_into
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import sys

import pefile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from runtime.control_dial import build_dial
from runtime.control_dial_01410 import patch_control_dial_01410
from dealer_catalogue_01410 import build as build_dealer
from uk_solver_01410 import apply_uk_solver


def reserve_pto_data(image, dada=False):
    pe = pefile.PE(data=image, fast_load=True)
    optional = pe.OPTIONAL_HEADER
    tail = pe.sections[-1]
    header = tail.get_file_offset() + 40
    if header + 40 > optional.SizeOfHeaders or any(image[header:header + 40]):
        raise ValueError("No room for the tipper state")
    raw = len(image)
    size = optional.SectionAlignment + (8192 if dada else 0)
    if raw != tail.PointerToRawData + tail.SizeOfRawData or raw % optional.FileAlignment:
        raise ValueError("Unexpected fleet image alignment")
    origin = optional.SizeOfImage
    pack_into("<8sIIIIIIHHI", image, header, b".ptodata", 0x414, origin,
              size, raw, 0, 0, 0, 0, 0xc0000040)
    pack_into("<H", image, pe.FILE_HEADER.get_field_absolute_offset("NumberOfSections"), len(pe.sections) + 1)
    pack_into("<I", image, optional.get_field_absolute_offset("SizeOfImage"), origin + size)
    pack_into("<I", image, optional.get_field_absolute_offset("SizeOfInitializedData"),
              optional.SizeOfInitializedData + size)
    image.extend(bytes(size))
    return origin


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--walk", action="store_true")
    parser.add_argument("--visual", action="store_true")
    parser.add_argument("--previews", action="store_true")
    parser.add_argument("--man-seat", action="store_true")
    parser.add_argument("--man-pto", action="store_true")
    parser.add_argument("--pto-imports", action="store_true")
    parser.add_argument("--pto", action="store_true")
    parser.add_argument("--drawbar", action="store_true")
    parser.add_argument("--legacy-drawbar", action="store_true")
    parser.add_argument("--truck-hook-motion", type=Path)
    parser.add_argument("--drawbar-pto-package", type=Path)
    parser.add_argument("--cargo-build", type=Path, required=True)
    args = parser.parse_args()
    if args.previews:
        from json import loads

        assets = loads(args.source.with_suffix(".json").read_text(encoding="utf-8"))["asset_routes"]
        cards = {f"ui/store-cards/gwm{index:02}.png" for index in range(3)}
        if not cards.issubset(assets):
            parser.error("The model build needs all three dealer previews")
    if (args.drawbar or args.legacy_drawbar or args.man_pto) and not args.pto:
        parser.error("MAN Equipment controls require --pto")
    if args.drawbar_pto_package and not (args.man_pto and (args.drawbar or args.legacy_drawbar)):
        parser.error("Drawbar PTO requires MAN PTO and a drawbar profile")
    if args.truck_hook_motion and not args.drawbar_pto_package:
        parser.error("Truck hooklift requires the shared MAN hydraulic update")
    drawbar_track = None
    if args.drawbar_pto_package:
        from json import loads
        with ZipFile(args.drawbar_pto_package) as archive:
            drawbar_track = loads(archive.read("drawbar/motion.json"))
    assemble(args.source, args.target, args.cargo_build, walk=args.walk, visual=args.visual,
             man_seat=args.man_seat, previews=args.previews, pto=args.pto,
             pto_imports=args.pto_imports, man_pto=args.man_pto, drawbar=args.drawbar,
             legacy_drawbar=args.legacy_drawbar, drawbar_track=drawbar_track,
             hook_track=args.truck_hook_motion.read_bytes() if args.truck_hook_motion else None)
    print(args.target)


def assemble(source, target, base, *, walk=False, visual=False, man_seat=False,
             previews=False, pto=False, pto_imports=False, man_pto=False, drawbar=False,
             legacy_drawbar=False, drawbar_track=None, hook_track=None, custom_dial=True,
             man=True, volvo=True, uk_tipper=True, tipper_rig=None, scania=False,
             ec530el=False, ec950el=False, fw30=False, fw46=False, crane=False, jd50g=False, ewr=False, q52=False, consume_source=False, listings=None, dada=False, cab_camera=False):
    from tipper_rig import configure_tipper_component, encode_tipper_rig
    from man_hook_body_motion_01410 import supported_body_exchange

    geometry = encode_tipper_rig(tipper_rig) if tipper_rig is not None else None

    def tipper_component(name):
        return configure_tipper_component((base / name).read_bytes(), geometry)

    with TemporaryDirectory(dir=target.resolve().parent) as stage_path:
        stage = Path(stage_path)
        prepared = stage / "models.exe"
        image = bytearray(source.read_bytes())
        dealer_options = {"listings": listings, "cab_camera": cab_camera, "fw30": fw30, "fw46": fw46}
        if pto_imports or pto or dada:
            from runtime.pto_import_01410 import install_pto_imports

            phase_data = reserve_pto_data(image,dada)
            imports, gameplay_view = install_pto_imports(
                image, hooklift=pto_imports or man_pto, tipper=pto_imports or uk_tipper,
            ) if pto or pto_imports else ({},phase_data+0x3e0)
            if dada:
                from dada_runtime import reserve
                reserve(image,phase_data,not (pto or pto_imports))
                dealer_options["dada"]=True
            if pto or dada:
                dealer_options["pto_runtime"] = {
                    "phase_data": phase_data,
                    "gameplay_view": gameplay_view,
                    "imports": imports,
                    "drawbar": drawbar or legacy_drawbar,
                    "allow_legacy_drawbar": legacy_drawbar,
                    "man_pto": man_pto,
                    "man_drawbar_pto": drawbar_track is not None,
                    "truck_hook_track": hook_track,
                    "uk_tipper": uk_tipper,
                }
        if uk_tipper:
            downstream,_ = apply_uk_solver(image, tipper_component("tipper_bed.dll"))
        if dada:
            from uk_solver_01410 import NATIVE_SOLVER
            dada_component=(base/"dada.dll").read_bytes()
            apply_uk_solver(image,dada_component,downstream=downstream if uk_tipper else NATIVE_SOLVER,dada=True)
        if walk:
            from uk_walk_01410 import apply_uk_walk

            apply_uk_walk(image, tipper_component("tipper_walk.dll"))
        if visual:
            from uk_visual_01410 import apply_uk_visual

            apply_uk_visual(image, tipper_component("tipper_visual.dll"))
        if man_seat:
            from man_seat_lock_01410 import apply_man_seat

            apply_man_seat(image)
        volume_refs = [] if drawbar_track is not None and supported_body_exchange(hook_track) else None
        if man_pto or uk_tipper:
            from man_tipper_visual_01410 import apply_man_tipper_visual

            apply_man_tipper_visual(image, tipper_component("man_tipper_visual.dll"), hook_track,
                                    man=man_pto,uk_tipper=uk_tipper,volume_refs=volume_refs)
        if dada:
            from uk_visual_01410 import apply_uk_visual
            apply_uk_visual(image,dada_component,dada=True,man=man_pto,tipper=uk_tipper)
        prepared.write_bytes(image)
        expected_sha = sha256(image).hexdigest()
        del image
        if consume_source:
            source.unlink()

        intermediate = stage / "dealer.exe"
        build_dealer(prepared, intermediate, expected_sha=expected_sha,
                     equipment=dada or crane or pto or pto_imports or (man and uk_tipper),
                     uk_tipper=uk_tipper, previews=previews, man=man, volvo=volvo, scania=scania,
                     ec530el=ec530el, ec950el=ec950el, crane=crane, jd50g=jd50g, ewr=ewr, q52=q52, man_drawbar=bool(drawbar_track), **dealer_options)
        prepared.unlink()
        dial_target = intermediate
        if custom_dial:
            dial_target = stage / "dial.exe" if drawbar_track is not None else target
            build_dial(intermediate, dial_target, patch=patch_control_dial_01410)
            intermediate.unlink()
        if drawbar_track is not None:
            from man_drag_actuator_01410 import apply_man_drag_actuator

            image = bytearray(dial_target.read_bytes())
            dial_target.unlink()
            apply_man_drag_actuator(image, (base / "man_drag_actuator.dll").read_bytes(),
                                    drawbar_track, hook_track=hook_track if supported_body_exchange(hook_track) else None,
                                    volume_refs=volume_refs)
            with target.open("xb") as output:
                output.write(image)
        elif not custom_dial:
            intermediate.rename(target)


if __name__ == "__main__":
    main()
