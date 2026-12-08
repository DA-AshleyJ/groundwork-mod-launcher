"""Sweep the packaged EC950EL link pins and cylinder meshes through native travel."""

import json
from math import cos, hypot, sin, sqrt
from pathlib import Path
from struct import unpack_from
import sys


def rotate(point, centre, angle):
    y, z = point[1] - centre[1], point[2] - centre[2]
    return (point[0], centre[1] + y*cos(angle) - z*sin(angle),
            centre[2] + y*sin(angle) + z*cos(angle))


def length(a, b):
    return hypot(a[1] - b[1], a[2] - b[2])


def rocker_joint(rocker, dogbone, rocker_length, dogbone_length, bind):
    dy, dz = dogbone[1] - rocker[1], dogbone[2] - rocker[2]
    span = hypot(dy, dz)
    assert abs(rocker_length - dogbone_length) <= span <= rocker_length + dogbone_length
    along = (rocker_length**2 - dogbone_length**2 + span**2) / (2*span)
    across = sqrt(max(0, rocker_length**2 - along**2))
    options = [(0, rocker[1] + dy*along/span - dz*across/span,
                rocker[2] + dz*along/span + dy*across/span),
               (0, rocker[1] + dy*along/span + dz*across/span,
                rocker[2] + dz*along/span - dy*across/span)]
    return min(options, key=lambda option: length(option, bind))


def mesh_vertices(glb, name):
    json_length = unpack_from("<I", glb, 12)[0]
    document = json.loads(glb[20:20+json_length])
    binary_start = 28 + json_length
    node = next(node for node in document["nodes"] if node.get("name") == name)
    primitive = document["meshes"][node["mesh"]]["primitives"][0]
    accessor = document["accessors"][primitive["attributes"]["POSITION"]]
    view = document["bufferViews"][accessor["bufferView"]]
    assert accessor["componentType"] == 5126 and accessor["type"] == "VEC3"
    start = binary_start + view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
    stride = view.get("byteStride", 12)
    return [unpack_from("<3f", glb, start + index*stride)
            for index in range(accessor["count"])]


def stroke_reach(glb, name, base, rod):
    axis = tuple((rod[i] - base[i]) / length(base, rod) for i in range(3))
    shell = mesh_vertices(glb, name + "_black")
    shaft = mesh_vertices(glb, name + "_chrome")
    projection = lambda p: sum((p[i] - base[i])*axis[i] for i in range(3))
    housing_reach = max(map(projection, shell))
    rod_reach = length(base, rod) - min(map(projection, shaft))
    return housing_reach + rod_reach


def run(rig_path, model_path):
    rig = json.loads(Path(rig_path).read_text(encoding="utf-8"))
    glb = Path(model_path).read_bytes()
    pivots = rig["pivots"]
    hydraulics = rig["hydraulics"]
    links = rig["bucket_linkage"]
    reaches = {name: stroke_reach(glb, "p1" if name.startswith("lift_") else
                                  "p2" if name == "stick" else "p3", **pins)
               for name, pins in hydraulics.items()}
    ranges = {name: [float("inf"), 0] for name in hydraulics}
    for boom_step in range(17):
        boom_angle = -.87 + (1.32*boom_step/16)
        boom_pose = lambda p: rotate(p, pivots["boom"], boom_angle)
        for stick_step in range(23):
            stick_angle = -2.7 + (3.2*stick_step/22)
            stick_pose = lambda p: boom_pose(rotate(p, pivots["stick"], stick_angle))
            prior_joint = links["rocker_rod_pivot"]
            for bucket_step in range(33):
                bucket_angle = links["travel_rad"][0]*bucket_step/32
                dogbone = rotate(links["dogbone_bucket_pivot"], pivots["tool"], bucket_angle)
                joint = rocker_joint(links["rocker_pivot"], dogbone,
                                     links["rocker_length_m"], links["dogbone_length_m"],
                                     prior_joint)
                prior_joint = joint
                assert abs(length(links["rocker_pivot"], joint) - links["rocker_length_m"]) < 1e-5
                assert abs(length(dogbone, joint) - links["dogbone_length_m"]) < 1e-5
                for name, pins in hydraulics.items():
                    if name.startswith("lift_"):
                        base, tip = pins["base"], boom_pose(pins["rod"])
                    elif name == "stick":
                        base, tip = boom_pose(pins["base"]), stick_pose(pins["rod"])
                    else:
                        base, tip = stick_pose(pins["base"]), stick_pose(joint)
                    span = length(base, tip)
                    ranges[name][0] = min(ranges[name][0], span)
                    ranges[name][1] = max(ranges[name][1], span)
    for name, (minimum, maximum) in ranges.items():
        assert maximum < reaches[name], f"{name} rod leaves its housing"
        print(f"{name}: {minimum:.3f} to {maximum:.3f} m pin span; {reaches[name]:.3f} m mesh reach")
    expected = links["cylinder_span_m"]
    actual = ranges["bucket"]
    assert all(abs(a - b) < .002 for a, b in zip(actual, expected)), (actual, expected)


if __name__ == "__main__":
    run(sys.argv[1], sys.argv[2])
