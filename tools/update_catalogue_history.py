"""Populate per-mod version, release notes and commit history in the catalogue.

Run from the repository root:  python3 tools/update_catalogue_history.py
History comes from git log over each package's source paths. Re-run before
each release so the launcher's GitHub mods view stays current.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOGUE = ROOT / "downloads" / "mod-catalogue.json"
LIMIT = 25

PATTERNS = {
    "volvo-ec530el": ["Vehicle Mod Loader/Steam01410/EC530EL/*", "*ec530*"],
    "volvo-ec950el": ["Vehicle Mod Loader/Steam01410/EC530EL/*", "*ec950*"],
    "volvo-l120h": ["*l120h*", "*L120H*", "*wl19*", "*WL19*", "*wl_19*"],
    "scania-xt-6x4": ["*scania*", "*Scania*"],
    "man-hooklift": ["*vehicle_man*", "*man_*", "*hooklift*"],
    "uk-aggregate-tipper": ["*vehicle_tipper*", "*tipper*", "*uk_tipper*"],
    "groundwork-pto": ["Vehicle Mod Loader/NativePTO/*", "Vehicle Mod Loader/PTO/*", "*pto_*"],
    "groundwork-control-dial": ["*control_dial*", "*control-dial*"],
    "blackridge-quarry": ["*blackridge*", "*Blackridge*"],
    "high-fell-quarries-v7": ["*high_fell*", "*high-fell*", "*HighFell*"],
    "liebherr-ltm1050": ["*crane_*", "*liebherr*", "*lcran*"],
}

NOTES = {
    "volvo-ec530el": "Volvo EC530EL excavator (FS25 donor port by FS Miner/CYSG) with Dig Assist, instrument panel and packaged audio.",
    "volvo-ec950el": "Volvo EC950EL excavator (FS25 donor port) with continuous engine and hydraulic audio and Dig Assist.",
    "volvo-l120h": "Volvo L120H articulated wheel loader built around the stock WL-19 rig.",
    "scania-xt-6x4": "Scania G500 XT 6x4 tractor unit on the stock TT-64 rig, with its own dealer entry.",
    "man-hooklift": "MAN TGS 8x4 hooklift with detachable tipper, flatbed and drawbar bodies.",
    "uk-aggregate-tipper": "UK aggregate tipper trailer with PTO unloading and retained cargo.",
    "groundwork-pto": "Groundwork PTO integration for unified tipper and hooklift hydraulic controls.",
    "groundwork-control-dial": "Restyled in-game Control Dial icons and selection highlights.",
    "blackridge-quarry": "Blackridge Quarry map.",
    "high-fell-quarries-v7": "High Fell Quarries map, version 7.",
    "liebherr-ltm1050": "Liebherr LTM 1050 mobile crane on the DR-64 rig with working slew, luff, telescope, hoist and outriggers.",
}


def history_for(package_id):
    paths = PATTERNS.get(package_id, [])
    if not paths:
        return []
    out = subprocess.run(
        ["git", "log", "--no-merges", f"--max-count={LIMIT}", "--date=short",
         "--format=%h%x09%ad%x09%s", "--"] + paths,
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout
    entries, seen = [], set()
    for line in out.splitlines():
        parts = line.split("\t", 2)
        if len(parts) != 3 or parts[0] in seen:
            continue
        seen.add(parts[0])
        entries.append({"date": parts[1], "commit": parts[0], "subject": parts[2]})
    return entries


def main():
    catalogue = json.loads(CATALOGUE.read_text(encoding="utf-8"))
    for package in catalogue["packages"]:
        match = re.fullmatch(r"launcher-preview-([0-9]+)", package.get("tag", ""))
        package["version"] = f"Preview {match.group(1)}" if match else package.get("tag", "")
        package["history"] = history_for(package["id"])
        package["notes"] = NOTES.get(package["id"]) or (
            package["history"][0]["subject"] if package["history"] else "")
        print(f"{package['id']}: {package['version']}, {len(package['history'])} history entries")
    CATALOGUE.write_text(json.dumps(catalogue, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
