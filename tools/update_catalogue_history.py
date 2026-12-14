"""Populate per-mod version, release notes and commit history in the catalogue.

Run from the repository root:  python3 tools/update_catalogue_history.py

Each mod carries its own version (0.1.0, 0.2.0, ...), independent of the
launcher preview numbering. The minor version bumps once for each release
in which that mod itself changed; releases where the mod was untouched do
not bump it. Launcher preview tags in git history are used only as the
release boundaries for grouping each mod's commits. The newest commit of
each version group is labelled with that mod's version in its history.
Re-run before each release so the launcher's GitHub mods view stays current.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOGUE = ROOT / "downloads" / "mod-catalogue.json"
LIMIT = 40

PATTERNS = {
    "beckdale": ["*beckdale*"],
    "dunfell-q52": ["*q52*"],
    "johndeere50g": ["*jd50g*", "*johndeere50g*"],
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
    "beckdale": "Haul paydirt to a lakeside wash plant, then work a terraced quarry, clay pit and sand bank. Includes ten vehicles and six diesel points across three stations.",
    "dunfell-q52": "Quarry loader with working mirrors, load data and a rear camera. Requires Launcher Preview 46 or later.",
    "johndeere50g": "John Deere 50G excavator with its own Machine Dealer entry, independent slew, single boom ram and fitted bucket. Requires Launcher Preview 31 or later.",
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


def run(args):
    return subprocess.run(args, cwd=ROOT, capture_output=True, text=True, check=True).stdout


def preview_tags():
    tags = []
    for line in run(["git", "tag", "--list", "launcher-preview-*"]).splitlines():
        match = re.fullmatch(r"launcher-preview-([0-9]+)", line.strip())
        if match:
            tags.append((int(match.group(1)), line.strip()))
    return [name for _, name in sorted(tags)]


def window_of(commit, tags):
    """First (oldest) preview tag containing the commit, else the next release."""
    contained = set(run(["git", "tag", "--contains", commit]).split())
    for index, tag in enumerate(tags):
        if tag in contained:
            return index
    return len(tags)


def history_for(package_id, tags):
    paths = PATTERNS.get(package_id, [])
    if not paths:
        return [], "0.1.0"
    out = run(["git", "log", "--no-merges", f"--max-count={LIMIT}", "--date=short",
               "--format=%H%x09%ad%x09%s", "--"] + paths)
    commits = []
    seen = set()
    for line in out.splitlines():
        parts = line.split("\t", 2)
        if len(parts) == 3 and parts[0] not in seen:
            seen.add(parts[0])
            commits.append(parts)  # newest first
    windows = [window_of(c[0], tags) for c in commits]
    versions = {}
    minor = 0
    for window in sorted(set(windows)):
        minor += 1
        versions[window] = f"0.{minor}.0"
    entries = []
    labelled = set()
    for (full, date, subject), window in zip(commits, windows):
        entry = {"date": date, "commit": full[:7], "subject": subject}
        if window not in labelled:
            entry["version"] = versions[window]
            labelled.add(window)
        entries.append(entry)
    current = versions[max(versions)] if versions else "0.1.0"
    return entries, current


def main():
    tags = preview_tags()
    catalogue = json.loads(CATALOGUE.read_text(encoding="utf-8"))
    for package in catalogue["packages"]:
        history, version = history_for(package["id"], tags)
        package["version"] = version
        package["history"] = history
        package["notes"] = NOTES.get(package["id"]) or (history[0]["subject"] if history else "")
        print(f"{package['id']}: mod version {version}, {len(history)} history entries")
    CATALOGUE.write_text(json.dumps(catalogue, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
