"""Verify the MAN carrier emitted by the Steam fleet builder, including native readiness."""
from pathlib import Path
import sys

from man_tipper_asset_01410 import parked_hook_asset, read
from vehicle_man import read_man


def verify(package, runtime):
    source = read_man(package).payloads["assets/man-carrier.pak"][16:]
    original, original_bytes = read(source)
    carrier = parked_hook_asset(source)
    model, binary = read(carrier)
    assert binary.startswith(original_bytes)
    assert model["materials"] == original["materials"]
    assert model["nodes"] == original["nodes"]
    assert len(binary) == model["buffers"][0]["byteLength"]
    nodes = {n["name"]: n for n in model["nodes"]}
    tipper = nodes["tipper"]["mesh"]
    body = nodes["body"]["mesh"]
    assert tipper != body
    parts = original["meshes"][tipper]["primitives"]
    assert parts
    assert model["meshes"][body]["primitives"] == original["meshes"][body]["primitives"] + parts
    for index, mesh in enumerate(model["meshes"]):
        if index not in (tipper, body):
            assert mesh == original["meshes"][index]
    anchor, = model["meshes"][tipper]["primitives"]
    assert not model["materials"][anchor["material"]]["name"].startswith("MAN_Stowed_Hook/")
    for index in (anchor["indices"], *anchor["attributes"].values()):
        accessor = model["accessors"][index]
        view = model["bufferViews"][accessor["bufferView"]]
        assert accessor["count"] == 3
        assert len(original_bytes) <= view["byteOffset"] < view["byteOffset"] + view["byteLength"] <= len(binary)
    pos = model["accessors"][anchor["attributes"]["POSITION"]]
    assert pos["min"] == pos["max"] == [0, 0, 0]
    assert runtime.read_bytes().count(carrier) == 1
    print(f"MAN carrier verified in runtime. All {len(parts)} hook primitives on chassis, independent tipper anchor.")


if __name__ == "__main__":
    verify(*map(Path, sys.argv[1:]))

