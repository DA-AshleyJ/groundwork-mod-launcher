"""Fit the original John Deere 50G export to the Steam 0.1.4.10 EX-20C rig.

Only this specific GLB has the expected node indices and unwrapped tread layout.
The game supplies its existing joints, collision and controls.
The donor is supplied by the player. No mesh data is included here.
"""

import hashlib
import json
from math import cos, sin, radians
import struct
from copy import deepcopy

MARKER = "!GWS_DEERE_50G__"
SOURCE_SHA256 = "2bacfb748d94faf9209bd03c922fd661bd962b8c3e6ec304e2d8141a85b5ddfe"


# Match the EX-20C tooth direction about K without moving either linkage pin.
BUCKET_TILT = radians(40)
EXHAUST = (-.35, 2.30, -.98)


def rotate_bucket(y, z):
    c, s = cos(BUCKET_TILT), sin(BUCKET_TILT)
    dy, dz = y - .9162, z - 4.3342
    return .9162 + c*dy - s*dz, 4.3342 + s*dy + c*dz


def fit_model(model: bytes) -> bytes:
    """Bake the ten rigid EX-20C meshes once. All other exports pass through."""
    if hashlib.sha256(model).hexdigest() != SOURCE_SHA256:
        return model
    import numpy as np

    size = struct.unpack_from("<I", model, 12)[0]
    d = json.loads(model[20 : 20 + size])
    raw = bytearray(model[28 + size :])
    n = d["nodes"]

    def arr(i):
        a = d["accessors"][i]
        v = d["bufferViews"][a["bufferView"]]
        nc = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}[a["type"]]
        tp = np.dtype({5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}[a["componentType"]])
        return np.ndarray(
            (a["count"], nc),
            tp,
            raw,
            offset=v.get("byteOffset", 0) + a.get("byteOffset", 0),
            strides=(v.get("byteStride", nc * tp.itemsize), tp.itemsize),
        )

    def mat(q):
        x, y, z, w = q
        return np.array(
            [
                [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                [2 * (x * z - y * w), 2 * (z * y + x * w), 1 - 2 * (x * x + y * y)],
            ]
        )

    world = {}

    def descend(i, par):
        u = n[i]
        t = np.eye(4)
        t[:3, :3] = mat(u.get("rotation", [0, 0, 0, 1])) @ np.diag(u.get("scale", [1] * 3))
        t[:3, 3] = u.get("translation", [0] * 3)
        world[i] = par @ t
        for j in u.get("children", []):
            descend(j, par @ t)

    for i in d["scenes"][0]["nodes"]:
        descend(i, np.eye(4))

    def points(i):
        p = np.concatenate(
            [arr(a["attributes"]["POSITION"]) for a in d["meshes"][n[i]["mesh"]]["primitives"]]
        )
        return p @ world[i][:3, :3].T + world[i][:3, 3]

    # Rest pivots (metres) and bucket width from ex-20c.rig.ron.
    U = np.array([0.0, 0.8088, 0.0])
    B = np.array([-0.0765, 1.6293, 0.339])
    S = np.array([-0.0734, 3.449, 5.1456])
    K = np.array([-0.0729, 0.9162, 4.3342])

    def coord(i):
        return world[i][:3, 3]

    def affine(q, r, M):
        t = np.eye(4)
        t[:3, :3] = M
        t[:3, 3] = r - M @ q
        return t

    def apply(t, q):
        return np.array(q) @ t[:3, :3].T + t[:3, 3]

    def span(a, b, c, e, width=1.45):
        def basis(v):
            y, z = v[1:]
            return np.array([[1.0, 0.0, v[0]], [0.0, z, y], [0.0, -y, z]])

        M = basis(e - c) @ np.diag([width, 1.0, 1.0]) @ np.linalg.inv(basis(b - a))
        return affine(a, c, M)

    def scale(q, r, s):
        return affine(np.array(q), np.array(r), np.diag(s))

    boom = span(coord(9), coord(33), B, S)
    stick = span(coord(33), coord(50), S, K)
    bucketW = 1.0186125
    bucket = scale(coord(50), K, [bucketW / np.ptp(points(43)[:, 0]), 1.26, 1.42])
    upper = scale(coord(109), U + [0.075, 0.025, 0.045], [1.36, 1.26, 1.43])
    shoulder = scale(coord(9), B, [1.4, 1.38, 1.47])
    frame = scale([0, 0.598, -0.055], [0, 0.81, -0.0051], [0.9931 / 0.803, 1.414, 1.60])
    blade = scale([0, 0.341, 0.346], apply(frame, [0, 0.341, 0.346]), [1.285, 1.4, 1.245])

    groups = {i: [] for i in [178, 179, 163, 109, 9, 33, 50, 174, 176, 110]}

    def assign(root, t, ids):
        for i in ids:
            groups[root].append((i, t))

    for i in [178, 179]:
        assign(i, np.eye(4), [i])

    # The exported rollers were scaled with the frame. Fit the round wheels
    # individually to the common sprocket, idler and track running surfaces.
    assign(163, frame, [163])
    for first, sprocket, side in ((142, 167, 1), (154, 168, -1)):
        wheels = [
            (sprocket, 0.391, -1.4911, 0.307, 0.396),
            (first + 6, 0.391, 1.4809, 0.307, 0.396),
            (first + 5, 0.605, -0.0051, 0.094, 0.357),
        ]
        for j in range(5):
            wheels.append((first + j, 0.214, 0.975 - 0.49 * j, 0.131, 0.386))
        for i, y, z, radius, width in wheels:
            v = points(i)
            centre = (v.min(0) + v.max(0)) * 0.5
            target_size = np.array([width, 2 * radius, 2 * radius])
            assign(163, scale(centre, [side * 0.9931, y, z], target_size / np.ptp(v, axis=0)), [i])

    assign(163, blade, [119, 120, 121, 215])
    assign(109, upper, [102, 103, 105, 107, 109, 110, 166, 210, 222, 223])
    assign(110, upper, [104, 106, 164, 165])
    assign(109, shoulder, [95, 211, 214, 216])
    assign(9, boom, [0, 1, 9, 212, 213, 219])
    assign(33, stick, [16, 33, 220, 221])
    # Fit the four-bar to its actual pin centres. The constructor supplies
    # moving cylinders, so do not also bake the donor rams onto the arm.
    rocker = np.array([-0.0716, 1.2618, 4.5287])
    dogbone = np.array([-0.0716, 0.3881, 4.2737])
    joint = np.array([-0.0716, 0.7647, 4.7576])
    # Keep the donor quick hitch and both halves of the shovel rigid. Stretching
    # the hitch alone to the stock dogbone separated its two mating hooks.
    c, s = cos(BUCKET_TILT), sin(BUCKET_TILT)
    bucket = affine(K, K, np.array([[1, 0, 0], [0, c, -s], [0, s, c]])) @ bucket
    assert np.linalg.norm(apply(bucket, coord(23)) - apply(bucket, coord(34))) < 1e-5
    assign(50, bucket, [30, 43, 50])
    bridge = np.array([apply(bucket, coord(31)), dogbone]) + [0, .2, 0]
    assign(174, span(coord(10), coord(11), rocker, joint, width=1.62), [10])
    assign(176, span(coord(11), coord(31), joint, dogbone), [11])
    boss = apply(stick, coord(10))
    # The donor relies on FS shader parameters omitted by the Blender export.
    for i, m in enumerate(d["materials"]):
        p = m["pbrMetallicRoughness"]
        if i in (2, 14, 28, 29):
            m.update(alphaMode="MASK", alphaCutoff=0.40)
        if i == 15:
            m.update(alphaMode="BLEND", doubleSided=False)
            p.clear()
            p.update(baseColorFactor=[0.28, 0.43, 0.48, 0.22], roughnessFactor=0.13, metallicFactor=0)
        if i in (2, 15, 28, 29, 31, 34):
            continue
        col = [0.03, 0.033, 0.035]
        metal = 0.17
        rough = 0.64
        if i in (3, 5, 7, 8, 12, 13):
            col = [0.42, 0.45, 0.47]
            metal = 0.74
            rough = 0.31
        if i in (6, 4, 9, 11):
            col = [0.046, 0.049, 0.052]
            metal = 0.44
            rough = 0.47
        if i in (18, 20, 25, 27):
            col = [0.94, 0.49, 0.012]
            metal = 0.27
            rough = 0.43
        if i in (17, 23, 24):
            col = [0.09, 0.10, 0.11]
        if i == 19:
            col = [0.80, 0.018, 0.006]
        if i in (0, 1, 21, 26, 35):
            col = [0.012, 0.014, 0.014]
        p.update(baseColorFactor=col + [1.0], roughnessFactor=rough, metallicFactor=metal)

    # Satin steel running gear contrasts with the dark frame and rubber shoes.
    def running_gear(colour, metal, roughness):
        d["materials"].append(
            {
                "doubleSided": True,
                "pbrMetallicRoughness": {
                    "baseColorFactor": [*colour, 1.0],
                    "metallicFactor": metal,
                    "roughnessFactor": roughness,
                },
            }
        )
        return len(d["materials"]) - 1

    rail = running_gear([0.078, 0.088, 0.097], 0.28, 0.58)
    wheel = running_gear([0.15, 0.165, 0.172], 0.31, 0.50)
    hub = running_gear([0.255, 0.266, 0.272], 0.38, 0.42)
    d["materials"][34]["pbrMetallicRoughness"].update(baseColorFactor=[0.039, 0.042, 0.043, 1.0])
    # Keep embedded images, UVs and normals, bake all transforms to metres.
    # Several rollers reference the same mesh. Duplicate position and normal
    # accessors before baking, and continue sharing their original UVs and indices.

    def copy_geometry(primitive):
        for attr in ("POSITION", "NORMAL"):
            idx = primitive["attributes"][attr]
            a = deepcopy(d["accessors"][idx])
            content = arr(idx).tobytes()
            raw.extend(bytes(-len(raw) % 4))
            a.update(bufferView=len(d["bufferViews"]), byteOffset=0)
            d["bufferViews"].append(
                {"buffer": 0, "byteOffset": len(raw), "byteLength": len(content), "target": 34962}
            )
            raw.extend(content)
            primitive["attributes"][attr] = len(d["accessors"])
            d["accessors"].append(a)

    visited_mesh = set()
    for inode in n:
        if "mesh" not in inode:
            continue
        mesh_idx = inode["mesh"]
        if mesh_idx in visited_mesh:
            mesh = deepcopy(d["meshes"][mesh_idx])
            inode["mesh"] = len(d["meshes"])
            d["meshes"].append(mesh)
            for prim in mesh["primitives"]:
                copy_geometry(prim)
        else:
            visited_mesh.add(mesh_idx)

    d["buffers"][0]["byteLength"] = len(raw)
    meshes = []
    nodes = []
    used = set()
    for root, parts in groups.items():
        name = n[root]["name"]
        prims = []
        for i, t in parts:
            assert i not in used
            used.add(i)
            transform = t @ world[i]
            for prim in d["meshes"][n[i]["mesh"]]["primitives"]:
                att = prim["attributes"]
                att.pop("JOINTS_0", None)
                att.pop("WEIGHTS_0", None)
                p = arr(att["POSITION"])
                p[:] = apply(transform, p)

                if i == 163:
                    # Pull the donor's deep side rails between the wheel cheeks.
                    p[:, 0] -= np.sign(p[:, 0]) * np.maximum(0.0, np.abs(p[:, 0]) - 0.8) * 0.32
                    p[:, 1] += np.clip((0.32 - p[:, 1]) * 0.35, 0.0, 0.10)
                    if prim["material"] == 6:
                        prim["material"] = rail
                elif i in (167, 168, 148, 160):
                    prim["material"] = wheel
                elif 142 <= i <= 147 or 154 <= i <= 159:
                    prim["material"] = hub
                if root in (109, 110) and i not in (95, 211, 214, 216):
                    # Shift the cab side of the body to clear the raised boom.
                    p[:, 0] += (
                        0.205
                        * np.clip(1.0 - abs(p[:, 0] + 0.03) / 1.21, 0.0, 1.0)
                        * np.clip((p[:, 1] - 0.96) / 0.38, 0.0, 1.0)
                    )

                if i == 33:
                    distance = np.linalg.norm(p[:, 1:] - boss[1:], axis=1)
                    p += np.clip((0.22 - distance) / 0.13, 0, 1)[:, None] * (rocker - boss)
                # EX-20C binds moving meshes 200 mm above the physical pins.
                if root not in (163, 178, 179):
                    p[:, 1] += 0.2
                norm = arr(att["NORMAL"])
                new = norm @ np.linalg.inv(transform[:3, :3])
                norm[:] = new / np.maximum(1.0e-10, np.linalg.norm(new, axis=1))[:, None]
                for k in ("POSITION", "NORMAL"):
                    a = d["accessors"][att[k]]
                    x = arr(att[k])
                    if k == "POSITION" or "min" in a:
                        a.update(min=x.min(0).tolist(), max=x.max(0).tolist())
                prims.append(prim)

        nodes.append({"name": name, "mesh": len(meshes)})
        meshes.append({"name": name, "primitives": prims})

    d.update(nodes=nodes, meshes=meshes, scenes=[{"nodes": list(range(len(nodes)))}], scene=0)
    d.pop("skins")
    d["asset"]["generator"] = "Groundwork 50G adapter"
    h = json.dumps(d, separators=(",", ":")).encode()
    h += b" " * (-len(h) % 4)
    model = (
        struct.pack("<4sIII4s", b"glTF", 2, len(h) + len(raw) + 28, len(h), b"JSON")
        + h
        + struct.pack("<I4s", len(raw), b"BIN\x00")
        + raw
    )
    return compact_model(model, bridge)


def compact_model(model: bytes, bridge, decals=True) -> bytes:
    """Rebuild contiguous accessor buffers, retaining only materials used by the ten rigid parts."""
    import numpy as np

    size = struct.unpack_from("<I", model, 12)[0]
    d = json.loads(model[20 : 20 + size])
    raw = memoryview(model)[28 + size :]
    out = bytearray()
    dst = {k: d[k] for k in ("asset", "scene", "scenes", "nodes")}
    dst["scenes"][0]["nodes"].append(len(dst["nodes"]))
    dst["nodes"].append({"name": MARKER})
    dst.update(meshes=[], materials=[], accessors=[], bufferViews=[])

    def data(i):
        a = d["accessors"][i]
        v = d["bufferViews"][a["bufferView"]]
        tp = {5123: "<u2", 5125: "<u4", 5126: "<f4"}[a["componentType"]]
        count = {"SCALAR": 1, "VEC2": 2, "VEC3": 3}[a["type"]]
        assert "byteStride" not in v
        return np.frombuffer(
            raw,
            dtype=tp,
            count=a["count"] * count,
            offset=v.get("byteOffset", 0) + a.get("byteOffset", 0),
        ).reshape(-1, count)

    def view(payload, target=None):
        out.extend(bytes(-len(out) % 4))
        info = {"buffer": 0, "byteOffset": len(out), "byteLength": len(payload)}
        if target is not None:
            info["target"] = target
        dst["bufferViews"].append(info)
        out.extend(payload)
        return len(dst["bufferViews"]) - 1

    def accessor(points, kind):
        index = kind == "SCALAR"
        points = points.astype("<u2" if index else "<f4", copy=False)
        a = {
            "bufferView": view(points.tobytes(), 34963 if index else 34962),
            "componentType": 5123 if index else 5126,
            "count": len(points),
            "type": kind,
        }
        if kind == "VEC3":
            a.update(min=points.min(0).tolist(), max=points.max(0).tolist())
        dst["accessors"].append(a)
        return len(dst["accessors"]) - 1

    def material(i):
        src = d["materials"][i]
        p = src["pbrMetallicRoughness"]
        info = {
            "doubleSided": src.get("doubleSided", False),
            "pbrMetallicRoughness": {k: v for k, v in p.items() if not k.endswith("Texture")},
        }
        if i == 2 and decals:
            if "images" not in dst:
                v = d["bufferViews"][d["images"][4]["bufferView"]]
                start = v["byteOffset"]
                img = raw[start : start + v["byteLength"]]
                assert img[:8] == b"\x89PNG\r\n\x1a\n"
                dst.update(
                    images=[{"bufferView": view(img), "mimeType": "image/png", "name": "Decals"}],
                    textures=[{"source": 0, "sampler": 0}],
                    samplers=[{"magFilter": 9729, "minFilter": 9987}],
                )
            info["pbrMetallicRoughness"]["baseColorTexture"] = {"index": 0}
            info.update(alphaMode="MASK", alphaCutoff=0.4)
        if i == 15:
            info["alphaMode"] = "BLEND"
        if info not in dst["materials"]:
            dst["materials"].append(info)
        return dst["materials"].index(info)

    def add_hubs(groups):
        # A bevelled rim and recessed cap restore detail lost when the original
        # untextured roller and idler faces are viewed in direct side light.
        def ring(mat, side, centre, radius, outer, inner, depth, inset, count=24):
            phase = np.arange(count) * (2 * np.pi / count)
            axis = np.column_stack((np.zeros(count), np.cos(phase), side * np.sin(phase)))
            start = [(depth, outer), (inset, inner)]
            vertices = np.vstack([centre + [side * x, 0, 0] + axis * (radius * r) for x, r in start])
            a = np.arange(count)
            b = (a + 1) % count
            idx = np.column_stack((a, b, b + count, a, b + count, a + count)).reshape(-1, 1)
            normal = axis * (inset - depth) + [side * radius * (outer - inner), 0, 0]
            normal /= np.linalg.norm(normal, axis=1)[:, None]
            groups.setdefault(material(mat), []).append(
                (vertices, np.tile(normal, (2, 1)), np.zeros((2 * count, 2)), idx)
            )

        for side in (+1, -1):
            wheels = [(0.391, -1.4911, 0.307, 1.1911), (0.391, 1.4809, 0.307, 1.1911)]
            wheels += [(0.214, 0.975 - 0.49 * j, 0.131, 1.1861) for j in range(5)]
            wheels += [(0.605, -0.0051, 0.094, 1.1716)]
            for y, z, radius, x in wheels:
                major = radius > 0.2
                centre = np.array([side * x, y, z])
                ring(37, side, centre, radius, 0.94, 0.86, -0.025, 0.010)
                ring(38, side, centre, radius, 0.86, 0.74, 0.010, 0.012)
                ring(37, side, centre, radius, 0.74, 0.67, 0.012, 0.003)
                ring(37, side, centre, radius, 0.67, 0.36, 0.003, 0.003)
                ring(39, side, centre, radius, 0.36, 0.30, 0.003, 0.019)
                ring(38, side, centre, radius, 0.30, 0.015, 0.019, 0.020)
                if major:
                    for phase in np.arange(8) * (np.pi / 4):
                        bolt = centre + np.array([0, np.cos(phase), np.sin(phase)]) * (radius * 0.52)
                        ring(39, side, bolt, radius, 0.048, 0.04, 0.002, 0.013, 6)
                        ring(7, side, bolt, radius, 0.04, 0.001, 0.013, 0.013, 6)

    def add_exhaust(groups):
        # Socket, short stack, rolled lip and dark bore. The upper mesh binds
        # 200 mm above the particle origin used by the game.
        x, y, z = EXHAUST
        count = 24
        phase = np.arange(count) * (2*np.pi / count)
        radial = np.column_stack((np.cos(phase), np.zeros(count), -np.sin(phase)))
        a = np.arange(count)
        b = (a + 1) % count
        idx = np.column_stack((a, b, b+count, a, b+count, a+count)).reshape(-1, 1)
        section = [(.086, -.26), (.086, -.201), (.078, -.193), (.052, -.193),
                   (.045, -.184), (.045, -.012), (.048, -.008), (.048, -.003),
                   (.045, 0), (.037, 0), (.036, -.003), (.036, -.236)]
        for i, ((r, h), (t, k)) in enumerate(zip(section, section[1:])):
            vertices = np.vstack([radial*radius + [x, y+.2+height, z]
                                  for radius, height in ((r, h), (t, k))])
            normal = radial*(k-h) + [0, r-t, 0]
            normal /= np.linalg.norm(normal, axis=1)[:, None]
            mat = 0 if i >= 9 else 37 if i in (1, 7, 8) else 9
            groups.setdefault(material(mat), []).append(
                (vertices, np.tile(normal, (2, 1)), np.zeros((2*count, 2)), idx))

    def add_hitch(groups):
        # Two radiused cheeks join the donor coupler pin to the native dogbone.
        # Both pins remain on the same rigid part through the entire curl.
        a, b = bridge
        direction = b[1:] - a[1:]
        phase = np.arctan2(direction[1], direction[0])

        def plate(centre, ends, radius, thickness, mat):
            outline = []
            for point, start in ends:
                for t in np.linspace(start, start + np.pi, 13, endpoint=len(ends) == 2 and ends[0][0] is not ends[1][0]):
                    outline.append(point[1:] + radius * np.array([np.cos(t), np.sin(t)]))
            outline = np.array(outline)
            rings = [np.column_stack((np.full(len(outline), centre + dx), outline))
                     for dx in (-thickness / 2, thickness / 2)]
            faces = []
            for i in range(len(outline)):
                j = (i + 1) % len(outline)
                l, h = rings
                faces.extend([(l[i], l[j], h[j]), (l[i], h[j], h[i]),
                              (l.mean(0), l[j], l[i]), (h.mean(0), h[i], h[j])])
            triangles = np.array(faces)
            normals = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
            normals /= np.linalg.norm(normals, axis=1)[:, None]
            xyz = triangles.reshape(-1, 3)
            groups.setdefault(material(mat), []).append(
                (xyz, np.repeat(normals, 3, axis=0), np.zeros((len(xyz), 2)), np.arange(len(xyz))[:, None]))

        for side in (-1, 1):
            plate(a[0] + side*.214, [(a, phase + np.pi/2), (b, phase - np.pi/2)], .060, .026, 9)
        for pin in (a, b):
            plate(pin[0], [(pin, 0.), (pin, np.pi)], .041, .476, 7)

    def shoe_belt(side):
        # TrackBeltPending identifies repeated islands after welding coincident
        # vertices. A continuous donor strip has no independently movable shoes.
        # Extrude a closed, bevelled rubber pad with a swept, split tread rib.
        section = [
            (-.071, -.034), (-.061, -.042), (.061, -.042), (.071, -.034),
            (.078, -.005), (.074, .004), (.059, .008), (.039, .008),
            (.031, .034), (.024, .042), (-.024, .042), (-.031, .034),
            (-.039, .008), (-.059, .008), (-.074, .004), (-.078, -.005),
        ]
        sections = []
        for x in (-.265, -.251, -.174, -.148, -.128, -.11, -.04, -.022, .022,
                  .04, .11, .128, .148, .174, .251, .265):
            ring = []
            for z, r in section:
                if r > .008:
                    z += (.018 - .034 * abs(x) / .265)
                    if abs(x) in (.128, .022):
                        r = .008 + (r - .008) * .22
                if abs(x) == .265:
                    r *= .68
                    z *= .92
                ring.append((x, -r, z))
            sections.append(np.array(ring))
        # Outward-facing flat normals preserve the moulded edges. The seams
        # between faces weld inside a shoe, never across the pitch gap.
        triangles = []
        count = len(section)
        for j in range(count):
            k = (j + 1) % count
            for a, b in zip(sections, sections[1:]):
                triangles.extend(((a[j], a[k], b[k]), (a[j], b[k], b[j])))
            for end, sign in ((0, -1), (-1, 1)):
                centre = np.array([sections[end][0, 0], .017, 0.0])
                a, b = sections[end][[j, k]]
                triangles.append((centre, a, b) if sign > 0 else (centre, b, a))
        tri = np.array(triangles)
        norm = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        norm /= np.linalg.norm(norm, axis=1)[:, None]
        norm = np.repeat(norm, 3, axis=0)
        pos = tri.reshape(-1, 3)
        # Reuse flat face vertices shared by coplanar triangles (u16 indices).
        unique, index = np.unique(np.round(np.column_stack((pos, norm)), 7),
                                  axis=0, return_inverse=True)
        pos, norm = unique[:, :3], unique[:, 3:]
        axle, radius = 1.486, .349
        half = 2 * axle + np.pi * radius
        vertices, normals = [], []
        for j in range(48):
            distance = (j + .5) * half / 24
            sign = 1 if j < 24 else -1
            distance %= half
            angle = max(0, distance - 2 * axle) / radius
            c, s = sign * np.cos(angle), sign * np.sin(angle)
            rotation = np.array([[1, 0, 0], [0, c, s], [0, -s, c]])
            origin = [side * .9931, .391 - radius * c,
                      -.0051 + sign * (min(distance, 2 * axle) - axle) + radius * s]
            vertices.append(pos @ rotation.T + origin)
            normals.append(norm @ rotation.T)
        xyz = np.concatenate(vertices)
        indices = index.reshape(1, -1) + np.arange(48)[:, None] * len(pos)
        return xyz, np.concatenate(normals), np.zeros((len(xyz), 2)), indices.reshape(-1, 1)

    for mesh in d["meshes"]:
        groups = {}
        for prim in mesh["primitives"]:
            i = prim["material"]
            if i == 2 and not decals:
                continue
            attrs = prim["attributes"]
            pos = data(attrs["POSITION"])
            norm = data(attrs["NORMAL"])
            uv = (
                data(attrs["TEXCOORD_0"])
                if "TEXCOORD_0" in attrs
                else np.zeros((len(pos), 2), dtype="<f4")
            )
            index = data(prim["indices"]).astype(np.uint32)
            assert index.max() < len(pos)
            groups.setdefault(material(i), []).append((pos, norm, uv, index))
        if mesh["name"] in ("old_rusty_left_track", "old_rusty_right_track"):
            side = 1 if mesh["name"] == "old_rusty_left_track" else -1
            groups = {material(34): [shoe_belt(side)]}
        if mesh["name"] == "old_rusty_upper":
            add_exhaust(groups)
        if mesh["name"] == "old_rusty_bucket":
            add_hitch(groups)
        if mesh["name"] == "old_rusty_track_frame":
            add_hubs(groups)
        prims = []
        for mat_id, parts in groups.items():
            offsets = np.cumsum([0] + [len(p[0]) for p in parts[:-1]])
            pos, norm, uv = [np.concatenate([p[j] for p in parts]) for j in range(3)]
            idx = np.concatenate([part[3] + offset for offset, part in zip(offsets, parts, strict=True)])
            assert idx.max() < 65535
            prims.append(
                {
                    "attributes": {
                        "POSITION": accessor(pos, "VEC3"),
                        "NORMAL": accessor(norm, "VEC3"),
                        "TEXCOORD_0": accessor(uv, "VEC2"),
                    },
                    "indices": accessor(idx, "SCALAR"),
                    "material": mat_id,
                }
            )
        dst["meshes"].append({"name": mesh["name"], "primitives": prims})
    dst["buffers"] = [{"byteLength": len(out)}]
    out.extend(bytes(-len(out) % 4))
    h = json.dumps(dst, separators=(",", ":")).encode()
    h += b" " * (-len(h) % 4)
    return (
        struct.pack("<4sIII4s", b"glTF", 2, len(h) + len(out) + 28, len(h), b"JSON")
        + h
        + struct.pack("<I4s", len(out), b"BIN\x00")
        + out
    )
