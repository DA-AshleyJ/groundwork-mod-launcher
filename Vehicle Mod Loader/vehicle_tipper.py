"""Read and validate the shared vehicle add-on packages."""

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile, ZipInfo
from vehicle_man import MAN, read_man_archive
from runtime.control_dial import MOD_ID as DIAL, read_manifest_archive as read_dial
from package_protection import open_package
from tipper_rig import encode_tipper_rig

SCENERY = {
    "fell-woodland": "e703498a743086bfe10340b6715f3c2b44f2ea586fcf92fd2c8546e6cdd3d443",
    "fell-stone": "10a62bc8066004cf57b9312c0fd105d1c9c6d7072c6c12a21a5abe395a1d6c2d",
    "fell-grass": "02439c256e8266ac138c6280c82d12b7785933d545e32c1c679ef8f157161c4f",
}
TIPPER = "uk-aggregate-tipper"
PTO = "groundwork-pto"
ROLE_TIPPER = "aggregate-tipper"
ROLE_PTO = "aggregate-tipper-pto"
TIPPER_EXE_SHA = "ea1458a1a26ba8dec6fe7e349ba8feb8e7b901c305b643d9467ada5ab1c86680"
TIPPER_RIG_MEMBER = "tipper.rig.json"
TIPPER_RIG_RELEASE = {TIPPER_RIG_MEMBER: (2947, "3f5cbe6602ad1330a56660b216033c431943aa1f3bfd40c9336007a99f85c2aa")}

RELEASE = {
    TIPPER: {
        "patch.json": (4297, "2eeb2350945a8227580b5fd76c20e5ee188c868d991f19de345d02ec764a2501"),
        "patch-data.bin": (5113299, "0e58ea40a097b0d722b8ef76fa474c87387371478cf552e7cdd88394d83ae571"),
        "tipper-preview.pak": (1580004, "3734fd84a286a13e02eae9b734926b6987dc0839b01ed85cf701a97ad175621a"),
    },
    PTO: {
        "GroundworkTipperPTO.dll": (184320, "bdfd3c9f37c22160b883b074ade9c8c233581a83a9c23c1833995513714f1333"),
        "Tipper PTO.ini": (576, "0a87180ed158fb9852386dea215bcee5099074c69c7ce87e2bd9c84b7681da4f"),
    },
}
CONFIGURABLE_PTO = {
    "GroundworkTipperPTO.dll": (181760, "7e20baa5224cb1f79eed40df212e50ff328e4f5ec86f92f9f1e5b3570567e219"),
    "Tipper PTO.ini": (621, "0a8e9f214bbe917b4d50c82001390e2cabd8f1c01e5abdaa60181bca52de0554"),
}

PTO_PANEL_RELEASE = {
    **RELEASE[PTO],
    "GroundworkTipperPTO.dll": (185344, "29a28dd838ff19069566b2a7007ff9f4dcff86e90f4900d5e2b36a9082a92901"),
}
CARGO_EXE_SHA = "2b086fe5da426c56d588926fdcdcf91b17e2b38ac8b53d33286cfcd33306401d"
CARGO_TIPPER = {
    "patch.json": (4609, "a1de03a89c453f00f3661c050f42217f892cdb1821693cf346223c87e9489a48"),
    "patch-data.bin": (5152299, "1d5111fc72d2b09e7d23d568c8abac146000e05c89c79f918aa5f609cc6d3bfc"),
    "tipper-preview.pak": (1618400, "25c7d5f2b9e7fe8da918955e6959d6917ae0ed3632e8a6090ee71499ef1c16dd"),
}
CARGO_PTO = {
    "GroundworkTipperPTO.dll": CONFIGURABLE_PTO["GroundworkTipperPTO.dll"],
    "Tipper PTO.ini": (620, "fa7078ad2f1f1de15b2bb3c574f96bf928f82f1fb2ffa372d751d94f13819a0f"),
}
APPROVED_RELEASES = {
    TIPPER: (RELEASE[TIPPER], CARGO_TIPPER, RELEASE[TIPPER] | TIPPER_RIG_RELEASE, CARGO_TIPPER | TIPPER_RIG_RELEASE),
    PTO: (RELEASE[PTO], PTO_PANEL_RELEASE, CONFIGURABLE_PTO, CARGO_PTO),
}


def fingerprint(data):
    return len(data), sha256(data).hexdigest()


def seed_fingerprint(trailer):
    if fingerprint(trailer.payloads["patch.json"]) == CARGO_TIPPER["patch.json"]:
        return CARGO_EXE_SHA
    return TIPPER_EXE_SHA


def validate_cargo_pair(trailer, pto):
    if pto is None:
        raise ValueError("Enable Groundwork PTO. It is required by the UK Aggregate Tipper.")
    if seed_fingerprint(trailer) == CARGO_EXE_SHA:
        if fingerprint(pto.payloads["GroundworkTipperPTO.dll"]) != CARGO_PTO["GroundworkTipperPTO.dll"]:
            raise ValueError("The cargo trailer requires the updated Groundwork PTO package")


def manifest(mod_id):
    trailer = mod_id == TIPPER
    return {
        "format": "groundwork-mod", "version": 1, "mod_id": mod_id,
        "name": "UK Aggregate Tipper" if trailer else "Groundwork PTO",
        "category": "Vehicles" if trailer else "Scripts / Tools",
        "runtime_role": ROLE_TIPPER if trailer else ROLE_PTO,
        "requires": [PTO] if trailer else [],
    }


@dataclass(frozen=True)
class Addon:
    metadata: dict
    payloads: dict


def read_member(archive, name, limit, expected=None):
    info = archive.getinfo(name)
    if info.is_dir() or not 0 < info.file_size <= limit or (expected and info.file_size != expected[0]):
        raise ValueError(f"Invalid size for {name}")
    data = archive.read(info)
    if expected and sha256(data).hexdigest() != expected[1]:
        raise ValueError(f"{name} does not match the released tipper build")
    return data


def read_addon(path):
    try:
        with open_package(path) as stream, ZipFile(stream) as archive:
            metadata = json.loads(read_member(archive, "manifest.json", 4096))
            if not isinstance(metadata, dict):
                raise ValueError("Invalid add-on manifest")
            mod_id = metadata.get("mod_id")
            if path.suffix.casefold() == ".gwsmod":
                if isinstance(mod_id, str) and mod_id in SCENERY:
                    # Only the exact reviewed, scenery archive may supply stock paths.
                    if stream.seek(0, 2) > (144 if mod_id == "fell-stone" else 64) * 1024 * 1024:
                        raise ValueError("Scenery package exceeds its archive limit.")
                    stream.seek(0)
                    if sha256(stream.read()).hexdigest() != SCENERY[mod_id]:
                        raise ValueError("Scenery package needs the matching launcher release.")
                    return Addon(metadata, {key: archive.read(key) for key in archive.namelist()
                                            if key != "manifest.json"})
                if mod_id == MAN:
                    return read_man_archive(stream)
                if mod_id == DIAL:
                    return Addon(read_dial(stream), {})
            if stream.seek(0, 2) > 8 * 1024 * 1024:
                raise ValueError("The tipper add-on exceeds the archive size limit")
            if not isinstance(mod_id, str) or mod_id not in RELEASE or metadata != manifest(mod_id):
                raise ValueError("Unknown or incompatible shared vehicle add-on")
            members = sorted(archive.namelist())
            approved = [version for version in APPROVED_RELEASES[mod_id]
                        if members == sorted(["manifest.json", *version])]
            if not approved:
                raise ValueError("The add-on files do not match its manifest")
            payloads = {name: read_member(archive, name, max(version[name][0] for version in approved))
                        for name in approved[0]}
            if {name: fingerprint(data) for name, data in payloads.items()} not in approved:
                raise ValueError("The add-on files do not match an approved release")
            if TIPPER_RIG_MEMBER in payloads:
                encode_tipper_rig(payloads[TIPPER_RIG_MEMBER])
            return Addon(metadata, payloads)
    except (BadZipFile, KeyError, NotImplementedError, RuntimeError) as error:
        raise ValueError("Invalid tipper add-on archive") from error


def build_seed(stock, trailer, output, *, profile=None):
    """Reproduce the tested tipper executable from the user’s local Steam copy."""
    data = trailer.payloads["patch-data.bin"]
    patch = json.loads(trailer.payloads["patch.json"])
    stock_bytes = stock.read_bytes()
    image = bytearray(stock_bytes)
    for kind, start, size in patch["append"]:
        block = stock_bytes if kind == "game" else data
        image.extend(block[start:start + size])
    for offset, start, size in patch["replace"]:
        image[offset:offset + size] = data[start:start + size]
    if sha256(image).hexdigest() != seed_fingerprint(trailer):
        raise ValueError("The tipper seed does not match the known 0.1.4.8 build")
    if profile is not None:
        original = b"groundwork-tipper-v1"
        if len(profile) != len(original) or image.count(original) != 1:
            raise ValueError("Unexpected tipper save profile")
        offset = image.index(original)
        image[offset:offset + len(original)] = profile
    output.write_bytes(image)


def split_release(source, output):
    """Package the released trailer and native PTO as independent downloads."""
    output.mkdir(parents=True, exist_ok=True)
    with ZipFile(source) as original:
        for mod_id, expected in RELEASE.items():
            destination = output / (mod_id + ".gwsmod")
            assets = {name: read_member(original, name, details[0], details) for name, details in expected.items()}
            with ZipFile(destination, "x", ZIP_DEFLATED) as archive:
                archive.writestr("manifest.json", json.dumps(manifest(mod_id), indent=2) + "\n")
                for name, data in assets.items():
                    archive.writestr(name, data)
            read_addon(destination)


def package_tipper_rig(source, output, *, rig):
    base = read_addon(source)
    if base.metadata.get("mod_id") != TIPPER or TIPPER_RIG_MEMBER in base.payloads:
        raise ValueError("Build the rig package from a checked UK Tipper release without a packaged rig")
    encode_tipper_rig(rig)
    manifest_data = (json.dumps(base.metadata, indent=2) + "\n").encode("utf8")
    payloads = base.payloads | {TIPPER_RIG_MEMBER: rig}
    with ZipFile(output, "x") as archive:
        for name, data in (("manifest.json", manifest_data), *sorted(payloads.items())):
            archive.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)


if __name__ == "__main__":
    import argparse
    import sys

    if sys.argv[1:2] == ["pack-rig"]:
        parser = argparse.ArgumentParser(description="Add the calibrated UK Tipper rig to an existing release.")
        for name in ("source", "rig", "output"):
            parser.add_argument(name, type=Path)
        args = parser.parse_args(sys.argv[2:])
        package_tipper_rig(args.source, args.output, rig=args.rig.read_bytes())
        sys.exit(0)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("released_zip", type=Path)
    parser.add_argument("output_folder", type=Path)
    arguments = parser.parse_args()
    split_release(arguments.released_zip, arguments.output_folder)
