"""Check the packaged Scania wheel envelope and roof fittings, optionally inside the EXE."""
from hashlib import sha256
from mmap import ACCESS_READ, mmap
from pathlib import Path
import sys

import numpy as np

STEAM = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(STEAM), str(STEAM.parent), str(STEAM.parents[1])]
from man_tipper_asset_01410 import read
from scania_cab_binding_01410 import read_cab_rig, steering_mesh
from scania_model_fit import ROOKDEN, fit_model
from scania_speed_display import set_live_speed
from scania_wheel_binding_01410 import mark_model
from vehicle_package import read_package
from volvo_light_meshes import _INDEX, _XYZ, _rows


def check(package, exe=None):
    source = package.model
    assert sha256(source).hexdigest() == ROOKDEN
    fitted = fit_model(source)
    assert source != fitted and fit_model(fitted) is fitted
    assert fit_model(source) == fitted
    other = source[:-1] + bytes([source[-1] ^ 1])
    assert fit_model(other) is other

    old, _ = read(source)
    doc, binary = read(fitted)
    for key in ("nodes", "extras", "images", "textures", "materials"):
        assert doc[key] == old[key], key
    meshes = {n["name"].removeprefix("Semi_Day_Cab_"): doc["meshes"][n["mesh"]]["primitives"]
              for n in doc["nodes"]}

    def xyz(p, key="POSITION"):
        return np.asarray(_rows(doc, binary, p["attributes"][key], _XYZ))

    def faces(p):
        i = p["indices"]
        fmt = _INDEX[doc["accessors"][i]["componentType"]]
        return np.asarray(_rows(doc, binary, i, fmt)).reshape((-1, 3))

    def material(p):
        return doc["materials"][p["material"]]["name"]

    def solid(p):
        v, n, indices = xyz(p), xyz(p, "NORMAL"), faces(p)
        a, b, c = v[indices].transpose(1, 0, 2)
        normals = np.cross(b-a, c-a)
        assert (np.sum(normals*n[indices[:, 0]], axis=1) > 0).all()
        assert np.allclose(np.linalg.norm(n, axis=1), 1)
        return v

    for side in ("L", "R"):
        for axle, z in enumerate((2.10, -1.05, -2.40), 1):
            wheel = meshes[f"Wheels_{side}{axle}"]
            assert material(wheel[-1]) == "XT powder-coated steel"
            x, y, depth = solid(wheel[-1]).T
            assert np.all(x < 0) if side == "L" else np.all(x > 0)
            assert np.isclose(np.hypot(y-.55, depth-z).max(), .301)
            assert np.ptp(x) > (.35 if axle == 1 else .62)
            if axle == 1:
                tread = xyz(next(p for p in wheel if material(p) == "Tyre tread blocks"))
                x, y, depth = tread.T
                assert np.allclose([abs(x).min(), abs(x).max()], [.946, 1.178])
                assert abs(np.hypot(y-.55, depth-z).max() - .55231) < .0001

    # Sample guard triangles at vertices, edge centres and centroid. Check an
    # enclosing tyre cylinder at each degree, nominal and 80 mm compression.
    samples = []
    for name in ("Body", "Door_L", "Door_R", "Chassis"):
        for part in meshes[name]:
            if name == "Chassis" and part is meshes[name][0]:  # axle runs through the hub
                continue
            tri = xyz(part)[faces(part)]
            near = tri[(tri[:, :, 1].min(1) < 1.22) & (tri[:, :, 2].min(1) < 2.75)
                       & (tri[:, :, 2].max(1) > 1.45)]
            if len(near):
                a, b, c = near.transpose(1, 0, 2)
                samples.extend((a, b, c, (a+b)/2, (b+c)/2, (c+a)/2, (a+b+c)/3))
    points = np.vstack(samples)
    points = points[np.hypot(abs(points[:, 0])-1.062, points[:, 2]-2.10) < .64]
    assert len(points) > 0
    x, y, z = points.T
    x, z = abs(x)-1.062, z-2.10
    # Ackermann turns the inside wheel further than the steering reference.
    from scania_axle_physics_01410 import LOCK_DEGREES
    rear_radius = 3.825 / np.tan(np.radians(LOCK_DEGREES))
    inner = np.arctan2(3.825, rear_radius - 1.062)
    assert np.degrees(inner) > 50
    for angle in np.linspace(-inner, inner, 203):
        u, v = x*np.cos(angle)+z*np.sin(angle), z*np.cos(angle)-x*np.sin(angle)
        for height in (.55, .63):
            assert not np.any((abs(u) < .188) & (np.hypot(y-height, v) < .554)), angle

    boots = [p for p in meshes["Body"] if material(p) == "Grille and rubber trim"
             and xyz(p)[:, 1].min() > 3.2]
    for sign, boot in zip((-1, 1), boots, strict=True):
        p = solid(boot)
        assert np.isclose(p[:, 0].mean(), sign*1.103)
    roof = xyz(next(p for p in meshes["Body"] if material(p) == "G500 window reveal"))
    whips = roof[(np.abs(abs(roof[:, 0])-1.103) < .004) & (abs(roof[:, 2]-2.910) < .01)]
    assert np.isclose(whips[:, 1].max(), 3.477)
    braces = roof[(abs(abs(roof[:, 0])-.790) < .016) & (abs(roof[:, 2]-1.270) < .011)]
    assert len(braces) and braces[:, 1].max() < 3.781
    for side, start in ((-1, -4), (1, -2)):
        mount = solid(meshes["Body"][start])
        lens = solid(meshes["Body"][start+1])
        assert np.isclose(mount[:, 1].max(), lens[:, 1].min())
        assert np.allclose((lens.min(0)+lens.max(0))/2, (side*.780, 3.688, 2.100))
    for side in ("L", "R"):
        trim = meshes[f"Door_{side}_Trim"]
        assert material(trim[-1]) == "Tandem guard charcoal"
        mirrors = xyz(trim[-1])[faces(trim[-1])]
        assert np.isclose(abs(mirrors[:, :, 0]).max(), 1.484, atol=.001)
        assert mirrors[:, :, 1].min() > 2.17
        assert any(material(part) == "Mirror glass" for part in trim)
    chassis = meshes["Chassis"]
    for i, (centre, hose) in enumerate(zip((-.213, .031, .275),
            ("Red tail lamp optics", "Amber marker optics", "Grille and rubber trim"))):
        sleeve = solid(chassis[-8+2*i])
        collar = solid(chassis[-7+2*i])
        assert np.isclose(sleeve[:, 0].mean(), centre)
        assert np.isclose(collar[:, 1].mean(), 1.514)
        coil = xyz(next(p for p in chassis if material(p) == hose))
        near = np.hypot(coil[:, 0]-centre, coil[:, 1]-1.514) < .014
        assert np.any(near & (coil[:, 2] > .66) & (coil[:, 2] < .69))
    assert material(chassis[-2]) == "XT powder-coated steel"
    assert xyz(chassis[-2])[faces(chassis[-2])][:, :, 2].min() > 1.23
    silver = next(p for p in chassis if material(p) == "Plain silver metallic cab")
    assert xyz(silver)[faces(silver)][:, :, 2].max() < 1.23
    assert material(chassis[-1]) == "XT powder-coated steel"
    guards = xyz(chassis[-1])
    assert guards[:, 0].min() < -1.15 and guards[:, 0].max() > 1.15
    assert not any(material(p) == "Ruby identification enamel" for p in meshes["Body"])

    cab = read_cab_rig(package.rig)
    rendered = mark_model(steering_mesh(set_live_speed(fitted, True), cab_rig=cab))
    if exe:
        with exe.open("rb") as f, mmap(f.fileno(), 0, access=ACCESS_READ) as runtime:
            assert runtime.find(rendered) >= 0, "Assembled Scania model missing"
    print("Scania wheel backs, tread, full inside-lock guard sweep, aerials, paired beacons, mirrors, service plugs and guards passed.")


if __name__ == "__main__":
    check(read_package(Path(sys.argv[1])), Path(sys.argv[2]) if len(sys.argv) > 2 else None)
