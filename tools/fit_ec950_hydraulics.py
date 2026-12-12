"""Rebuild the EC950EL hydraulics from the Preview 30 release and measured bore fit."""

import copy, json, struct, zipfile, sys, hashlib
import numpy as np
from pathlib import Path

loader = Path(__file__).resolve().parents[1] / "Vehicle Mod Loader"
sys.path[:0] = [
    str(loader),
    str(loader / "Steam01410"),
    str(loader / "runtime"),
    str(loader / "NativeLauncher"),
]
from vehicle_package import read_package

sha = lambda b: hashlib.sha256(b).hexdigest()


def build(original, out):
    assert sha(original.read_bytes()) == "2f1367398e5daa338a636c470a414c3f7e548c508f46b911018475e694b7c4a6"
    with zipfile.ZipFile(original) as z:
        payload = {k: z.read(k) for k in z.namelist()}
    b = payload["model.glb"]
    size = struct.unpack_from("<I", b, 12)[0]
    g = json.loads(b[20 : 20 + size])
    data = bytearray(b[28 + size :])
    r = json.loads(payload["excavator.rig.json"])
    nodes = {n["name"]: n for n in g["nodes"]}

    def prim(name):
        return g["meshes"][nodes[name]["mesh"]]["primitives"][0]

    def read(i):
        a = g["accessors"][i]
        v = g["bufferViews"][a["bufferView"]]
        return (
            np.frombuffer(
                data,
                offset=v["byteOffset"],
                count=v["byteLength"] // (2 if a["componentType"] == 5123 else 4),
                dtype={5123: "<u2", 5126: "<f4"}[a["componentType"]],
            )
            .reshape(a["count"], -1)
            .copy()
        )

    def write(i, m):
        a = g["accessors"][i]
        v = g["bufferViews"][a["bufferView"]]
        assert sum(x["bufferView"] == a["bufferView"] for x in g["accessors"]) == 1
        v.update(byteOffset=len(data), byteLength=m.nbytes)
        data.extend(m.tobytes())
        data.extend(bytes(-len(data) % 4))
        a["count"] = len(m)
        if "min" in a:
            a.update(min=m.min(0).tolist(), max=m.max(0).tolist())

    # Rigid rotations about X and translations (Y,Z in metres) obtained by
    # fitting the donor mount rims and two cross-sections of each shaft.
    fits = {
        "p1_black": (0.004892925, 0.006700576, -0.012395561),
        "p1_chrome": (0.005109209, -0.014530779, -0.030729093),
        "p2_black": (0.012819194, 0.063531703, -0.074932651),
        "p2_chrome": (0.012603155, 0.041620670, -0.010275594),
        "p3_black": (0.003452823, 0.035536058, -0.008643671),
        "p3_chrome": (0.003154112, 0.023259682, -0.026519998),
    }
    for name, (angle, dy, dz) in fits.items():
        c, s = np.cos(angle), np.sin(angle)
        for key, i in prim(name)["attributes"].items():
            if key not in ("POSITION", "NORMAL", "TANGENT"):
                continue
            v = read(i)
            yz = v[:, 1:3] @ np.array([[c, s], [-s, c]])
            if key == "POSITION":
                yz += [dy, dz]
            v[:, 1:3] = yz
            write(i, v)
    # The EX-76 loader partitions p1 into left and right components by X.
    for name in ["p1_black", "p1_chrome"]:
        p = prim(name)
        n = len(read(p["attributes"]["POSITION"]))
        for key, i in p["attributes"].items():
            right = read(i)
            if key == "POSITION":
                right[:, 0] += r["lift_ram_half_spacing_m"]
            left = right.copy()
            if key in ("POSITION", "NORMAL", "TANGENT"):
                left[:, 0] *= -1
            if key == "TANGENT":
                left[:, 3] *= -1
            write(i, np.vstack([right, left]))
        i = p["indices"]
        idx = read(i).reshape(-1, 3)
        assert idx.max() + int(n) < 65535
        write(i, np.vstack([idx, idx[:, ::-1] + n]).reshape(-1, 1))
    # H1 rotates about the stick. H2 rotates about the bucket.
    nodes["h1"]["mesh"], nodes["h2"]["mesh"] = nodes["h2"]["mesh"], nodes["h1"]["mesh"]

    # Chrome is normalised to [0,1] and stretched by the game. Keep the
    # circular eyes rigid on their driven pins, stretching only the shaft.
    def duplicate(i, arr):
        a = copy.deepcopy(g["accessors"][i])
        g["bufferViews"].append(dict(g["bufferViews"][a["bufferView"]]))
        a["bufferView"] = len(g["bufferViews"]) - 1
        g["accessors"].append(a)
        j = len(g["accessors"]) - 1
        write(j, arr)
        return j

    for name, parent, key in [
        ("p1_chrome", "a1", "lift_left"),
        ("p2_chrome", "a2", "stick"),
        ("p3_chrome", "h1", "bucket"),
    ]:
        p = prim(name)
        idx = read(p["indices"]).reshape(-1, 3)
        v = read(p["attributes"]["POSITION"])
        ram = r["hydraulics"][key]
        u = np.subtract(ram["rod"], ram["base"])[1:]
        u /= np.linalg.norm(u)
        t = (v[:, 1:] - ram["rod"][1:]) @ u
        shaft = t[idx].min(1) < -0.20
        assert 0 < shaft.sum() < len(idx)

        def section(tris):
            keep, inv = np.unique(tris.ravel(), return_inverse=True)
            return dict(
                indices=duplicate(p["indices"], inv.astype("<u2").reshape(-1, 1)),
                attributes={k: duplicate(i, read(i)[keep]) for k, i in p["attributes"].items()},
                material=p["material"],
            )

        eye = section(idx[~shaft])
        tube = section(idx[shaft])
        g["meshes"][nodes[parent]["mesh"]]["primitives"].append(eye)
        g["meshes"][nodes[name]["mesh"]]["primitives"] = [tube]
    # Undo the fixed EX-76 bucket mounting offset in the bucket's own frame.
    for p in g["meshes"][nodes["a3"]["mesh"]]["primitives"]:
        i = p["attributes"]["POSITION"]
        v = read(i)
        v += np.array([0.0, -0.37266, 0.111467], dtype=np.float32)
        write(i, v)
    # Match the native EX-76 slew datum used by the hydraulic animator.
    r["pivots"]["upper"][1] = 1.28
    g["buffers"][0]["byteLength"] = len(data)
    js = json.dumps(g, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    glb = (
        struct.pack("<4sIII4s", b"glTF", 2, 28 + len(js) + len(data), len(js), b"JSON")
        + js
        + struct.pack("<I4s", len(data), b"BIN\0")
        + data
    )
    meta = json.loads(payload["manifest.json"])
    for field, content in [("model", glb), ("rig", json.dumps(r, indent=2).encode())]:
        meta[field].update(size=len(content), sha256=sha(content))
        payload[meta[field]["path"]] = content
    payload["manifest.json"] = json.dumps(meta, sort_keys=True, separators=(",", ":")).encode()
    out.mkdir(parents=True)
    target = out / original.name
    with zipfile.ZipFile(target, "w") as z:
        for name, content in payload.items():
            z.writestr(zipfile.ZipInfo(name), content, compress_type=zipfile.ZIP_DEFLATED, compresslevel=4)
            if name in ("model.glb", "excavator.rig.json"):
                (out / name).write_bytes(content)
    pkg = read_package(target)
    assert pkg.model == glb
    print(target, sha(target.read_bytes()))


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]))
