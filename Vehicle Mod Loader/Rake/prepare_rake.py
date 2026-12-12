"""Add the named hand rake plug-in to a separate Groundwork 0.1.4.10 session."""
from pathlib import Path
import sys

import lief


def prepare(source, output):
    if (source.name.lower() not in ("game.exe", "groundwork shared vehicle mods.exe")
            and not source.name.startswith("Control Dial ")):
        raise ValueError("Expected a Groundwork session")
    if output.exists() or output.name != "Groundwork Rake.exe":
        raise ValueError("A new Rake session is required")
    game = lief.PE.parse(str(source))
    if (not game or game.header.time_date_stamps != 0x6b11959b
            or bytes(game.get_content_from_virtual_address(0x74319d8, 8))
            != bytes.fromhex("c74424200000403f")):
        raise ValueError("Rake requires Groundwork Simulator 0.1.4.10")
    game.add_import("GroundworkRake.dll").add_entry("RakeModSize")
    cfg = lief.PE.Builder.config_t()
    cfg.imports = True
    cfg.debug = cfg.relocations = cfg.resources = cfg.tls = cfg.load_configuration = False
    game.write(str(output), cfg)
    if not output.is_file() or output.stat().st_size < source.stat().st_size:
        raise OSError("Could not prepare the Rake session. Check free space.")


if __name__ == "__main__":
    prepare(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
