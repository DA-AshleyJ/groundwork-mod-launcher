"""Run against the two released, unsealed vehicle archives in a supplied directory."""

from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from vehicle_package import read_package


def verify(source, temporary):
    vehicle = read_package(source)
    assert vehicle.mod_id == source.stem and vehicle.rig
    with ZipFile(source) as archive:
        original = {name: archive.read(name) for name in archive.namelist()}
    rig_path = "excavator.rig.json"

    def sample(name, *, omit=False, extra=None, rig=None, update_hash=True, valid=False):
        files = original.copy()
        manifest = json.loads(files["manifest.json"])
        if omit:
            del files[rig_path], manifest["rig"]
        if extra:
            files[extra] = b"unexpected"
        if rig is not None:
            files[rig_path] = rig
            manifest["rig"]["size"] = len(rig)
            if update_hash:
                manifest["rig"]["sha256"] = sha256(rig).hexdigest()
        files["manifest.json"] = json.dumps(manifest).encode()
        target = temporary / (name + ".gwsvehicle")
        with ZipFile(target, "w") as archive:
            for path, payload in files.items():
                archive.writestr(path, payload)
        try:
            result = read_package(target)
        except ValueError:
            if valid:
                raise
        else:
            assert valid and result.mod_id == vehicle.mod_id, name

    sample("declared", valid=True)
    sample("undeclared", extra="extra.json")
    sample("wrong-directory", extra="metadata/excavator.rig.json")
    sample("digest-mismatch", rig=vehicle.rig + b" ", update_hash=False)
    sample("invalid-schema", rig=b"{}")
    sample("missing-rig", omit=True, valid=vehicle.mod_id == "volvo-ec530el")


if __name__ == "__main__":
    with TemporaryDirectory() as temp:
        for identifier in ("volvo-ec530el", "volvo-ec950el"):
            verify(Path(sys.argv[1]) / (identifier + ".gwsvehicle"), Path(temp))
            print(identifier, "validated; archive, digest, rig schema and legacy cases passed")
