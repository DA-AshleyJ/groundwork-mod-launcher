import argparse
from pathlib import Path, PurePosixPath
import re

import pefile
from PyInstaller.archive.readers import CArchiveReader


CRANE_MODULES = {
    "crane_controls_01410",
    "crane_hud_runtime_01410",
    "crane_input_runtime_01410",
    "crane_lift_admission_01410",
    "crane_luff_runtime_01410",
    "crane_operator_cab_runtime_01410",
    "crane_orbit_runtime_01410",
    "crane_panel_runtime_01410",
    "crane_render_runtime_01410",
    "crane_rig_01410",
    "crane_rigging_runtime_01410",
    "fleet_runtime_01410",
    "steam_01410_layout",
}
DLL = "Steam01410/GroundworkCranePanel.dll"


def verify(builder: Path) -> None:
    archive = CArchiveReader(str(builder))
    entries = {name.replace("\\", "/"): name for name in archive.toc}
    forbidden = {
        name for name in entries
        if PurePosixPath(name).suffix.lower() in {".gwsvehicle", ".gwsmod", ".groundwork-simulator-map"}
        or PurePosixPath(name).name.lower() in {"game.exe", "assets.pak"}
    }
    if forbidden:
        raise SystemExit(f"Unexpected game or mod payloads: {', '.join(sorted(forbidden))}")

    modules = archive.open_embedded_archive("PYZ.pyz").toc
    missing = CRANE_MODULES - modules.keys()
    if missing:
        raise SystemExit(f"Missing frozen crane modules: {', '.join(sorted(missing))}")
    if DLL not in entries:
        raise SystemExit(f"Missing frozen {DLL}")

    root = Path(__file__).resolve().parents[1]
    resolver = root / "Vehicle Mod Loader" / "Steam01410" / "crane_panel_runtime_01410.py"
    required_exports = set(re.findall(rb'^\w*EXPORT = b"([^"]+)"', resolver.read_bytes(), re.MULTILINE))
    if not required_exports:
        raise SystemExit("Cannot read the crane DLL resolver contract.")
    with pefile.PE(data=archive.extract(entries[DLL])) as image:
        exports = {symbol.name for symbol in image.DIRECTORY_ENTRY_EXPORT.symbols}
    if missing_exports := required_exports - exports:
        names = ", ".join(name.decode("ascii") for name in sorted(missing_exports))
        raise SystemExit(f"Missing frozen crane DLL exports: {names}")
    print(f"Verified {len(CRANE_MODULES)} frozen crane modules and {len(required_exports)} DLL exports.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Verify the bundled Steam 0.1.4.10 crane runtime.")
    parser.add_argument("builder", type=Path)
    verify(parser.parse_args().builder)
