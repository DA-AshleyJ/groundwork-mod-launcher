"""Publish a complete Groundwork release using the signed-in Git credential."""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen


API = "https://api.github.com/repos/DA-AshleyJ/groundwork-mod-launcher"
LAUNCHER_ASSETS = {
    "Groundwork-Mod-Launcher-Fleet-Setup.exe",
    "Groundwork-Mod-Launcher-Fleet-Setup.exe.sha256",
    "Groundwork-Mod-Launcher-GitHub-Windows-x64.exe",
    "Groundwork-Mod-Launcher-GitHub-Windows-x64.exe.sha256",
    "Groundwork-Mod-Launcher-Uninstall.exe",
    "Groundwork-Mod-Launcher-Uninstall.exe.sha256",
}


def expected_release_assets(catalogue_path):
    catalogue = json.loads(catalogue_path.read_text(encoding="utf-8"))
    packages = catalogue.get("packages")
    if not isinstance(packages, list) or not packages:
        raise ValueError("The release catalogue has no packages")
    expected = set(LAUNCHER_ASSETS)
    for package in packages:
        name = package.get("file") if isinstance(package, dict) else None
        if not isinstance(name, str) or not re.fullmatch(
            r"[a-z0-9][a-z0-9-]*\.(?:gwsvehicle|gwsmod|groundwork-simulator-map)", name
        ) or name in expected:
            raise ValueError(f"Invalid or duplicate catalogue asset: {name}")
        expected.add(name)
    return expected


def verify_release_assets(files, expected):
    actual = {path.name for path in files}
    missing = sorted(expected - actual)
    extra = sorted(actual - expected)
    if missing or extra:
        raise ValueError(f"Release assets differ from catalogue (missing: {missing}; extra: {extra})")


def credential():
    result = subprocess.run(
        ["git", "credential", "fill"],
        input="protocol=https\nhost=github.com\nusername=DA-AshleyJ\n\n",
        text=True, capture_output=True, check=True,
    )
    values = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
    if not values.get("password"):
        raise RuntimeError("GitHub credential is unavailable")
    return values["password"]


def request(url, token, *, method="GET", payload=None, content_type="application/vnd.github+json"):
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "User-Agent": "Groundwork-Release-Publisher/1",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if payload is not None:
        headers["Content-Type"] = content_type
    try:
        with urlopen(Request(url, data=payload, headers=headers, method=method), timeout=180) as response:
            return json.load(response)
    except HTTPError as error:
        if error.code == 404:
            raise
        detail = error.read(2048).decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub returned HTTP {error.code}: {detail}") from error


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("tag")
    parser.add_argument("commit")
    parser.add_argument("notes", type=Path)
    parser.add_argument("assets", type=Path)
    parser.add_argument("--catalogue", type=Path, default=Path(__file__).resolve().parents[1] / "downloads" / "mod-catalogue.json")
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9a-f]{40}", args.commit):
        raise ValueError("Pass the full 40-character target commit SHA")
    source = (Path(__file__).resolve().parents[1] / "Vehicle Mod Loader" /
              "NativeLauncher" / "GitHubCatalogue.cs").read_text(encoding="utf-8")
    version = re.search(r"\binternal const int LauncherPreview = ([0-9]+);", source)
    if version is None or args.tag != f"launcher-preview-{version.group(1)}":
        raise ValueError("The release tag must match the launcher's compiled preview version")
    files = sorted(path for path in args.assets.iterdir() if path.is_file())
    verify_release_assets(files, expected_release_assets(args.catalogue))
    token = credential()
    url = f"{API}/releases/tags/{quote(args.tag)}"
    try:
        release = request(url, token)
        if not release["draft"]:
            raise ValueError("The release is already public; refusing to change its assets")
    except HTTPError as error:
        if error.code != 404:
            raise
        data = {
            "tag_name": args.tag,
            "target_commitish": args.commit,
            "name": args.tag.replace("launcher-preview-", "Launcher Preview "),
            "body": args.notes.read_text(encoding="utf-8"),
            "draft": True,
            "prerelease": False,
        }
        release = request(f"{API}/releases", token, method="POST", payload=json.dumps(data).encode())
        print(f"Created draft {args.tag}", flush=True)
    existing = {asset["name"]: asset for asset in release["assets"]}
    for path in files:
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if path.name in existing:
            asset = existing[path.name]
            if asset["size"] != len(data) or asset.get("digest", f"sha256:{digest}") != f"sha256:{digest}":
                raise ValueError(f"Conflicting uploaded asset: {path.name}")
            print(f"Verified existing {path.name}", flush=True)
            continue
        upload = f"https://uploads.github.com/repos/DA-AshleyJ/groundwork-mod-launcher/releases/{release['id']}/assets?name={quote(path.name)}"
        asset = request(upload, token, method="POST", payload=data, content_type="application/octet-stream")
        if asset["name"] != path.name or asset["size"] != len(data):
            raise ValueError(f"Upload verification failed: {path.name}")
        if asset.get("digest") and asset["digest"] != f"sha256:{digest}":
            raise ValueError(f"Upload checksum failed: {path.name}")
        print(f"Uploaded {path.name}", flush=True)
    published = request(
        f"{API}/releases/{release['id']}", token, method="PATCH",
        payload=json.dumps({"draft": False, "prerelease": False, "make_latest": "true"}).encode(),
    )
    print(published["html_url"], flush=True)


if __name__ == "__main__":
    main()
