"""Build and validate the local MAN hooklift release for Groundwork 0.1.4.8."""

from argparse import ArgumentParser
from dataclasses import dataclass
from hashlib import file_digest, sha256
import json
from math import isfinite
from pathlib import Path
from struct import iter_unpack, unpack_from
import re
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile, ZipInfo

from package_protection import open_package


MAN = "man-hooklift"
ROLE = "man-hooklift"
STOCK_SHA256 = "c16d7b048c2492c731de1aa2f9dfa5c05ec05dbfb58a4da1aab1987f1b050d7c"
RELEASE_SHA256 = "7574312182d48be145ab15dfe3a1f8eb2bbcd8d8020b7b479700132d1efca12a"
PORTABLE_RELEASE_SHA256 = "c87ee8187c25f68a463e41f281cf6b49992fee38d925a6bc7ff25f63ee0a429b"
PORTABLE_LED_SHA256 = "07eb0f06273c93a31b4ee7cadf01924f1f91eaf727548f9c004bc17b4b84d359"
DRAWBAR_RELEASE_SHA256 = "0b8335a76b48715a619e380d04369ecc0e5ab46dd0fa0bbdfbec524dcbc4e606"
HOOK_RIG_RELEASE_SHA256 = "1fcfdb5785fc4a88c32a8b4adaf7b5cb83409f45b1c4cc7d420b7b3bcbe36ecb"
TARWICK_RELEASE_SHA256 = "a0302e7d77fc60e0b8ffbe5294e5e2221cc0f3de17835c9a6c0af104bfb84099"
MATCHED_RIG_RELEASE_SHA256 = "61d3c21632a77a9c922004246547c4642e73501006f5f5c51b8adb882cb0d6ce"
MAX_ARCHIVE = 140 * 1024**2
STARTER_MAP = "assets/maps/main-map.groundwork-simulator-map"
PATCHED_ASSETS = (
    "assets/cabin-cameras.ron", "assets/seated-workers.ron", "assets/trailer-lights.json",
    "assets/vehicle-lights.ron", "assets/rigs/low-loader.rig.ron",
)
SOURCE_ASSETS = (
    *PATCHED_ASSETS, "assets/man-carrier.pak", "assets/volvo-assets.pak", STARTER_MAP,
    "GroundworkHookliftPTO.dll", "Hooklift PTO.ini", "hooklift-hook-positions.bin",
    "hooklift-hydraulic.wav", "man-cargo-runtime.dll", "steam_appid.txt",
)
CHECKPOINT = "slot-10.groundwork-simulator"
MEMBERS = (*SOURCE_ASSETS, "patch.json", "patch-data.bin", "starter/" + CHECKPOINT,
           "starter/cargo.dat", "starter/slots.ron")
PORTABLE_MEMBERS = (*[name for name in SOURCE_ASSETS if name not in
                      (*PATCHED_ASSETS, STARTER_MAP, "GroundworkHookliftPTO.dll")],
                    "patch.json", "patch-data.bin")


def manifest():
    return {"format": "groundwork-mod", "version": 1, "mod_id": MAN,
            "name": "MAN TGS Hooklift", "category": "Vehicles", "runtime_role": ROLE, "requires": []}


DRAWBAR_MODEL = "drawbar/model.glb"
DRAWBAR_TRACK = "drawbar/motion.json"
DRAWBAR_ART = "drawbar/dealer.png"
DRAWBAR_PTO = "drawbar/GroundworkPTO.dll"
DRAWBAR_MEMBERS = (DRAWBAR_MODEL, DRAWBAR_TRACK, DRAWBAR_ART, DRAWBAR_PTO)
CARRIER_HOOK_MOTION = "carrier/hook-motion.bin"
HOOK_PART_COUNT = 10
HOOK_STEPS = 1024
HOOK_TRACK_BYTES = (HOOK_STEPS + 2) * 32
HOOK_MOTION_BYTES = (HOOK_PART_COUNT + 1) * HOOK_TRACK_BYTES


def validate_hook_motion(track):
    if len(track) != HOOK_MOTION_BYTES:
        raise ValueError("Expected ten calibrated Tarwick hooklift tracks and the body track")
    for row in iter_unpack("<8f", track):
        if (not all(isfinite(value) for value in row)
                or abs(sum(value * value for value in row[:4]) - 1) > .0001
                or any(abs(value) > 30 for value in row[4:7])):
            raise ValueError("Tarwick hooklift pose exceeds its calibrated range")


def carrier_hook_motion(payloads):
    """Return the package's active hook trajectory if supplied by this release."""
    track = payloads.get(CARRIER_HOOK_MOTION)
    if track is not None:
        validate_hook_motion(track)
    return track


@dataclass(frozen=True)
class DrawbarAssets:
    model: bytes
    track: dict
    art: bytes
    pto: bytes


def drawbar_assets(payloads):
    if not any(name in payloads for name in DRAWBAR_MEMBERS):
        return None
    if not all(name in payloads for name in DRAWBAR_MEMBERS):
        raise ValueError("The Tarwick drawbar package is incomplete.")
    model, track, art, pto = (payloads[name] for name in DRAWBAR_MEMBERS)
    if len(model) < 28 or unpack_from("<4sII", model) != (b"glTF", 2, len(model)):
        raise ValueError("Invalid Tarwick drawbar model.")
    if not art.startswith(b"\x89PNG\r\n\x1a\n") or not pto.startswith(b"MZ"):
        raise ValueError("Invalid Tarwick drawbar dealer image or PTO library.")
    motion = json.loads(track)
    if not isinstance(motion, dict):
        raise ValueError("Invalid Tarwick drawbar motion.")
    return DrawbarAssets(model, motion, art, pto)


@dataclass(frozen=True)
class ManAddon:
    metadata: dict
    payloads: dict


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def save_profile(map_profile=None, loader_ids=(), *, tipper=False):
    selection = (MAN, map_profile, sorted(loader_ids))
    if tipper:
        selection += ("uk-aggregate-tipper",)
    identity = json.dumps(selection, separators=(",", ":"))
    return "gws-map-" + sha256(identity.encode("ascii")).hexdigest()[:12]


def seed_starter(root, addon, profile, runtime):
    import os

    folder = root / profile / profile / "data/saves/slots"
    folder.mkdir(parents=True, exist_ok=True)
    save = folder / CHECKPOINT
    if save.exists():
        return
    data = addon.payloads["starter/" + CHECKPOINT]
    cargo = folder / (CHECKPOINT + ".tipper-cargo-" + sha256(data).hexdigest() + ".dat")
    launch_map = runtime / "assets/maps/main-map.groundwork-simulator-map"
    index, count = re.subn(r'(?m)^(\s*map_package: )".*?",$', lambda match: match[1] +
                           json.dumps(str(launch_map)) + ",",
                           addon.payloads["starter/slots.ron"].decode("utf-8"))
    if count != 1:
        raise ValueError("Unexpected Tarwick starter map entry.")
    with TemporaryDirectory(dir=folder, prefix=".man-starter-") as temporary:
        pending = Path(temporary) / "write"
        for dest, contents in ((cargo, addon.payloads["starter/cargo.dat"]),
                               (folder / "slots.ron", index.encode("utf-8")), (save, data)):
            if dest.exists():
                continue
            pending.write_bytes(contents)
            try:
                os.rename(pending, dest)
            except FileExistsError:
                continue


def seed_controls(root, profile):
    source = root / "groundwork-simulator/groundwork-simulator/config/settings.ron"
    target = root / profile / profile / "config/settings.ron"
    if target.exists() or not source.is_file():
        return
    text = source.read_text(encoding="utf-8")
    for block, bindings in (
        ("keyboard_mouse", {"low-loader-hitch-toggle": "Key(KeyG)",
                            "low-loader-loading-toggle": "Key(KeyJ)",
                            "low-loader-sideboards-toggle": "Key(KeyY)"}),
        ("xbox_controller", {"low-loader-sideboards-toggle": "Button(RightThumb)"}),
    ):
        def replace(match):
            rows = match["rows"].rstrip()
            for action, binding in bindings.items():
                label = "r#" + action + ": "
                line = re.compile(r"(?m)^([ \t]*)" + re.escape(label) + r"[^\r\n]+$")
                if line.search(rows):
                    rows = line.sub(lambda existing: existing[1] + label + binding + ",", rows, count=1)
                else:
                    rows += "\n" + match["indent"] + "    " + label + binding + ","
            return match["indent"] + block + ": {" + rows + "\n" + match["indent"] + "},"

        text, count = re.subn(r"(?m)^(?P<indent>[ \t]*)" + block + r": \{(?P<rows>[^{}]*)\},$",
                              replace, text)
        if count != 1:
            raise ValueError("The Tarwick controls could not be copied from Groundwork settings.")
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        with target.open("x", encoding="utf-8") as output:
            output.write(text)
    except FileExistsError:
        pass


def read_man(path):
    with open_package(path, MAX_ARCHIVE) as stream:
        return read_man_archive(stream)


def read_man_archive(stream):
    if stream.seek(0, 2) > MAX_ARCHIVE:
        raise ValueError("The Tarwick archive exceeds its size limit.")
    stream.seek(0)
    checksum = file_digest(stream, "sha256").hexdigest()
    stream.seek(0)
    if checksum == RELEASE_SHA256:
        members = MEMBERS
    elif checksum in (PORTABLE_RELEASE_SHA256, PORTABLE_LED_SHA256):
        members = PORTABLE_MEMBERS
    elif checksum == DRAWBAR_RELEASE_SHA256:
        members = (*PORTABLE_MEMBERS, *DRAWBAR_MEMBERS)
    elif checksum in (HOOK_RIG_RELEASE_SHA256, MATCHED_RIG_RELEASE_SHA256, TARWICK_RELEASE_SHA256):
        members = (*PORTABLE_MEMBERS, *DRAWBAR_MEMBERS, CARRIER_HOOK_MOTION)
    else:
        raise ValueError("The Tarwick archive does not match a verified release.")
    try:
        with ZipFile(stream) as archive:
            if sorted(archive.namelist()) != sorted(("manifest.json", *members)):
                raise ValueError("Unexpected files in the Tarwick package.")
            expected = manifest()
            if checksum == TARWICK_RELEASE_SHA256:
                expected["name"] = "Tarwick Hooklift"
            if archive.getinfo("manifest.json").file_size > 4096 or json.loads(archive.read("manifest.json")) != expected:
                raise ValueError("Invalid Tarwick manifest.")
            if any(not 0 < archive.getinfo(member).file_size <= 64 * 1024**2 for member in members):
                raise ValueError("Invalid Tarwick package member size.")
            payloads = {member: archive.read(member) for member in members}
            carrier_hook_motion(payloads)
            return ManAddon(expected, payloads)
    except (BadZipFile, KeyError, RuntimeError) as error:
        raise ValueError("Invalid Tarwick archive.") from error


def package_drawbar(source, output, *, model, motion, art, pto, carrier):
    base = read_man(source)
    if set(base.payloads) != set(PORTABLE_MEMBERS):
        raise ValueError("Build the drawbar package from the checked portable Tarwick release.")
    replacements = {
        "assets/man-carrier.pak": carrier,
        DRAWBAR_MODEL: model,
        DRAWBAR_TRACK: motion,
        DRAWBAR_ART: art,
        DRAWBAR_PTO: pto,
    }
    payloads = base.payloads | replacements
    drawbar_assets(payloads)
    return write_portable_archive(output, base.metadata, payloads)


def package_hooklift_rig(source, output, *, motion):
    base = read_man(source)
    if set(base.payloads) != set((*PORTABLE_MEMBERS, *DRAWBAR_MEMBERS)):
        raise ValueError("Build the carrier rig package from the checked Tarwick drawbar release.")
    validate_hook_motion(motion)
    return write_portable_archive(output, base.metadata, base.payloads | {CARRIER_HOOK_MOTION: motion})


def write_portable_archive(output, metadata, payloads):
    with ZipFile(output, "x") as archive:
        manifest_data = (json.dumps(metadata, indent=2) + "\n").encode("utf-8")
        for name, data in (("manifest.json", manifest_data), *sorted(payloads.items())):
            info = ZipInfo(name)
            archive.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=6)
    return digest(output)


def make_patch(stock, modified, source_profile):
    if len(modified) <= len(stock):
        raise ValueError("The Tarwick build must extend its checked base.")
    if len(source_profile) != 20 or modified.count(source_profile) != 2:
        raise ValueError("Expected the two isolated Tarwick save profile references.")
    records = []
    patch = bytearray()
    for start in range(0, len(stock), 4096):
        old = stock[start:start + 4096]
        new = modified[start:start + len(old)]
        if new == old:
            continue
        first = next(i for i, (a, b) in enumerate(zip(old, new)) if a != b)
        last = len(old) - next(i for i, (a, b) in enumerate(zip(reversed(old), reversed(new))) if a != b)
        records.append((start + first, len(patch), last - first))
        patch.extend(new[first:last])
    append_at = len(patch)
    patch.extend(modified[len(stock):])
    recipe = {"stock_sha256": STOCK_SHA256, "target_sha256": sha256(modified).hexdigest(),
              "profile": source_profile.decode("ascii"), "replace": records, "append_at": append_at}
    return recipe, patch


def restore_segments(base, literals, segments):
    parts = {"base": memoryview(base), "data": memoryview(literals)}
    return b"".join(parts[kind][start:start + size] for kind, start, size in segments)


def asset_base(data, transform):
    if transform == "json":
        data = (json.dumps(json.loads(data), indent=2) + "\n").encode("utf-8")
    if transform in ("json", "crlf"):
        data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    return data


def runtime_assets(addon, stock):
    assets = {name: addon.payloads[name] for name in SOURCE_ASSETS if name in addon.payloads}
    recipe = json.loads(addon.payloads["patch.json"])
    for name, patch in recipe.get("assets", {}).items():
        if name not in PATCHED_ASSETS:
            raise ValueError("Unexpected Tarwick asset patch.")
        base = (stock / name).read_bytes()
        if sha256(base).hexdigest() != patch["stock_sha256"]:
            raise ValueError(f"The local {name} has changed. Verify the compatible Groundwork folder.")
        data = restore_segments(asset_base(base, patch["transform"]), addon.payloads["patch-data.bin"], patch["parts"])
        if sha256(data).hexdigest() != patch["target_sha256"]:
            raise ValueError(f"The reconstructed MAN {name} did not pass verification.")
        assets[name] = data
    return assets


def build_man(stock, addon, target, profile, *, unified_pto=False):
    recipe = json.loads(addon.payloads["patch.json"])
    data = addon.payloads["patch-data.bin"]
    original = stock.read_bytes()
    if recipe["stock_sha256"] != STOCK_SHA256 or sha256(original).hexdigest() != STOCK_SHA256:
        raise ValueError("Tarwick Hooklift requires the verified Groundwork 0.1.4.8 executable.")
    image = bytearray(original)
    for start, index, size in recipe["replace"]:
        image[start:start + size] = data[index:index + size]
    if "append" in recipe:
        image.extend(restore_segments(original, data, recipe["append"]))
    else:
        image.extend(data[recipe["append_at"]:])
    if sha256(image).hexdigest() != recipe["target_sha256"]:
        raise ValueError("The reconstructed Tarwick runtime failed verification.")
    previous = recipe["profile"].encode("ascii")
    if len(profile) != len(previous) or image.count(previous) != 2:
        raise ValueError("Unexpected Tarwick save profile.")
    if unified_pto:
        old_name = b"GroundworkHookliftPTO.dll\0"
        if image.count(old_name) != 1:
            raise ValueError("Unexpected Tarwick PTO import.")
        image = image.replace(old_name, b"GroundworkPTO.dll".ljust(len(old_name), b"\0"))
    with target.open("xb") as output:
        output.write(image.replace(previous, profile))


def package(stock, runtime, slots, output):
    original = stock.read_bytes()
    if sha256(original).hexdigest() != STOCK_SHA256:
        raise ValueError("Select the checked Groundwork 0.1.4.8 base.")
    executable = (runtime / "game.exe").read_bytes()
    profile = (runtime / "save-profile.txt").read_bytes().strip()
    receipt = json.loads((runtime / "man-cargo-lifecycle.json").read_text(encoding="ascii"))
    if (receipt["exe_sha256"] != sha256(executable).hexdigest()
            or receipt["dll_sha256"] != digest(runtime / "man-cargo-runtime.dll")
            or receipt["fill_pack_sha256"] != digest(runtime / "assets/volvo-assets.pak")
            or receipt["carrier_pack_sha256"] != digest(runtime / "assets/man-carrier.pak")
            or receipt["cargo_fill_texture"] != "Aggregate Dirt.png"):
        raise ValueError("Expected the checked textured-fill Tarwick runtime.")
    recipe, patch = make_patch(original, executable, profile)
    checkpoint = (slots / CHECKPOINT).read_bytes()
    sidecar = slots / (CHECKPOINT + ".tipper-cargo-" + sha256(checkpoint).hexdigest() + ".dat")
    with ZipFile(output, "x", ZIP_DEFLATED, compresslevel=4) as archive:
        archive.writestr("manifest.json", json.dumps(manifest(), indent=2) + "\n")
        archive.writestr("patch.json", json.dumps(recipe, separators=(",", ":")))
        archive.writestr("patch-data.bin", patch)
        for member in SOURCE_ASSETS:
            archive.write(runtime / member, member)
        archive.writestr("starter/" + CHECKPOINT, checkpoint)
        archive.write(sidecar, "starter/cargo.dat")
        archive.write(slots / "slots.ron", "starter/slots.ron")
    print(digest(output))


if __name__ == "__main__":
    import sys

    if sys.argv[1:2] == ["pack-hook-rig"]:
        parser = ArgumentParser(description="Add the active Steam carrier trajectory to a MAN drawbar package.")
        for name in ("source", "motion", "output"):
            parser.add_argument(name, type=Path)
        args = parser.parse_args(sys.argv[2:])
        print(package_hooklift_rig(args.source, args.output, motion=args.motion.read_bytes()))
        sys.exit(0)
    parser = ArgumentParser(description=__doc__)
    for name in ("stock", "runtime", "slots", "output"):
        parser.add_argument(name, type=Path)
    package(**vars(parser.parse_args()))
