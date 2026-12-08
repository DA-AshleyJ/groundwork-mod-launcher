"""Stage the exact published catalogue packages for a fleet installer."""

import argparse
import hashlib
import json
import re
from pathlib import Path
from urllib.request import Request, urlopen


def digest(path):
    result = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("catalogue", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    packages = json.loads(args.catalogue.read_text(encoding="utf-8"))["packages"]
    args.output.mkdir(parents=True, exist_ok=True)
    for package in packages:
        name, tag, expected = package["file"], package["tag"], package["sha256"]
        if (not re.fullmatch(r"[a-z0-9][a-z0-9-]*\.(?:gwsvehicle|gwsmod|groundwork-simulator-map)", name)
                or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", tag)
                or not re.fullmatch(r"[0-9a-f]{64}", expected)):
            raise ValueError(f"Invalid catalogue entry: {package['id']}")
        target = args.output / name
        if target.is_file() and digest(target) == expected:
            print(f"verified {name}")
            continue
        url = f"https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/download/{tag}/{name}"
        temporary = target.with_name(target.name + ".part")
        request = Request(url, headers={"User-Agent": "Groundwork-Release-Stager/1"})
        with urlopen(request, timeout=60) as source, temporary.open("wb") as output:
            for block in iter(lambda: source.read(1024 * 1024), b""):
                output.write(block)
        if digest(temporary) != expected:
            raise ValueError(f"Download checksum failed: {name}")
        temporary.replace(target)
        print(f"staged {name}")


if __name__ == "__main__":
    main()
