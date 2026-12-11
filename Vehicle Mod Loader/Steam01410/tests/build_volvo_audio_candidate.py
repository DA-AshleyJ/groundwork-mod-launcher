"""Build a private Steam 0.1.4.10 Volvo-only native audio candidate."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from build_playthrough_models import build, fleet_payloads
from ec530_rig import read_ec530_rig
from excavator_rig import read_rig
from vehicle_package import read_package


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("stock", type=Path)
    parser.add_argument("ec530", type=Path)
    parser.add_argument("ec950", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    small = read_package(args.ec530)
    large = read_package(args.ec950)
    if small.mod_id != "volvo-ec530el" or large.mod_id != "volvo-ec950el":
        parser.error("Expected EC530EL and EC950EL packages")
    payloads = fleet_payloads(None, None, None, None, None, None,
                              rigged_man=False, ec530el=small, ec950el=large)
    build(args.stock, args.output, "gws-map-3ac752f0418b", payloads,
          ec530_rig=read_ec530_rig(small.rig),
          ec950_rig=read_rig(large.rig, "volvo-ec950el"))
    print(args.output)


if __name__ == "__main__":
    main()
