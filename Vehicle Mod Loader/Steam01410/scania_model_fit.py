"""Complete the released G500 wheel backs and the roof beacon in model space."""
from hashlib import sha256
from math import cos, hypot, sin, tau
from struct import pack, pack_into, unpack_from

from man_tipper_asset_01410 import read, write_model


SOURCE = "622b60a0d2155a316bb002dfd28a2d344b37d3d72ae0dd97ca547b9d386ea604"


ROOKDEN = "c7fdc1abaf5fc3a8ee471e05667715fd2eb6499fb66d3c4cab3cdbaf263a0d7b"


def fit_model(model):
    """Run before the speed display, steering wheel and axle marker transforms."""
    digest = sha256(model).hexdigest()
    if digest not in (SOURCE, ROOKDEN):
        return model
    doc, original = read(model)
    raw = bytearray(original)
    meshes = {n["name"]: doc["meshes"][n["mesh"]]["primitives"] for n in doc["nodes"]}
    materials = {m["name"]: i for i, m in enumerate(doc["materials"])}

    def stream(rows, fmt, kind, **bounds):
        vertex = kind != "SCALAR"
        raw.extend(b"\0" * (-len(raw) % 4))
        offset = len(raw)
        for row in rows:
            raw.extend(pack("<" + fmt, *row))
        view = len(doc["bufferViews"])
        doc["bufferViews"].append(dict(buffer=0, byteOffset=offset, byteLength=len(raw)-offset,
                                       target=34962 if vertex else 34963))
        doc["accessors"].append(dict(bufferView=view, componentType=5126 if vertex else 5123,
                                      type=kind, count=len(rows), **bounds))
        return len(doc["accessors"]) - 1

    def turned_part(mesh, material, axis, profile, sides=40):
        # Each adjacent pair forms a bevel, cylindrical wall or flat annulus.
        # Duplicate edges at changes of slope so the steel lips catch the light.
        positions, normals, indices = [], [], []
        for (x, r), (end, radius) in zip(profile, profile[1:]):
            dx, dr = end - x, radius - r
            length = hypot(dx, dr)
            first = len(positions)
            for i in range(sides):
                a = tau*i/sides
                c, s = cos(a), sin(a)
                for distance, width in ((x, r), (end, radius)):
                    positions.append(axis(distance, width*c, width*s, 1))
                    normals.append(axis(-dr/length, dx*c/length, dx*s/length, 0))
                j, k = first + 2*i, first + 2*((i+1) % sides)
                if r:
                    indices.extend((j, k, j+1))
                if radius:
                    indices.extend((j+1, k, k+1))
        position = stream(positions, "3f", "VEC3", min=list(map(min, zip(*positions))),
                          max=list(map(max, zip(*positions))))
        normal = stream(normals, "3f", "VEC3")
        triangles = stream([(i,) for i in indices], "H", "SCALAR")
        mesh.append(dict(attributes=dict(POSITION=position, NORMAL=normal),
                         indices=triangles, material=materials[material], mode=4))

    for side, sign in (("L", -1), ("R", 1)):
        for axle, z in enumerate((2.10, -1.05, -2.40), 1):
            wheel = meshes[f"Semi_Day_Cab_Wheels_{side}{axle}"]
            if axle == 1:
                # Centre the three tread rows on the 238 mm crown. Keep the
                # authored circumference and the 1.062 m steering pivot.
                tread = next(p for p in wheel if p["material"] == materials["Tyre tread blocks"])
                pos = doc["accessors"][tread["attributes"]["POSITION"]]
                view = doc["bufferViews"][pos["bufferView"]]
                origin = view.get("byteOffset", 0) + pos.get("byteOffset", 0)
                lo, hi = pos["min"][0], pos["max"][0]
                for i in range(pos["count"]):
                    offset = origin + i * view.get("byteStride", 12)
                    x, = unpack_from("<f", raw, offset)
                    pack_into("<f", raw, offset, sign*1.062 + .232*((x-lo)/(hi-lo) - .5))
                pos["min"][0], pos["max"][0] = sign*1.062 - .116, sign*1.062 + .116

            # The donor supplies the decorated outside face and a thin brake
            # ring. Bridge the open inboard bore to that face on the same
            # moving part, including the gap between each pair of rear tyres.
            inner, outer = (.878, 1.230) if axle == 1 else (.566, 1.190)

            def lateral(x, y, depth, point):
                return sign*x, .55*point + y, z*point + sign*depth

            turned_part(wheel, "XT powder-coated steel", lateral, (
                (inner+.030, 0), (inner+.030, .158), (inner+.048, .173),
                (inner+.048, .242), (inner+.026, .263), (inner-.008, .272),
                (inner-.012, .286), (inner-.006, .301), (inner+.005, .301),
                (inner+.012, .293), (outer, .293), (outer, .272),
                (1.018, .261), (1.018, .189), (1.042, .175), (1.042, 0)))

    body = meshes["Semi_Day_Cab_Body"]
    # The two bare 6 mm aerials protrude through the sloping front roof corners.
    # Keep their original feet, shorten the whips and seat them in rubber boots.
    reveal = next(p for p in body if p["material"] == materials["G500 window reveal"])
    pos = doc["accessors"][reveal["attributes"]["POSITION"]]
    view = doc["bufferViews"][pos["bufferView"]]
    origin = view.get("byteOffset", 0) + pos.get("byteOffset", 0)
    for i in range(pos["count"]):
        offset = origin + i * view.get("byteStride", 12)
        x, y, z = unpack_from("<3f", raw, offset)
        if abs(abs(x)-1.103) < .004 and y > 3.71 and abs(z-2.903) < .004:
            pack_into("<3f", raw, offset, x, 3.477, z+.007)

        elif .774 < abs(x) < .806 and y > 3.77 and 1.26 < z < 1.28:
            # The spoiler braces poked through the crown by up to 24 mm.
            # Terminate each upper rim in the panel, following its slope.
            pack_into("<f", raw, offset+4, 3.775 - .16*(z-1.27) - .22*(abs(x)-.79))
    pos["max"][1] = max(unpack_from("<f", raw, origin + i * view.get("byteStride", 12)+4)[0]
                        for i in range(pos["count"]))

    for side in (-1, 1):
        def aerial(height, depth, x, point):
            return side*1.103*point+x, height, 2.915*point+depth

        turned_part(body, "Grille and rubber trim", aerial, (
            (3.267, .011), (3.348, .011), (3.355, .009), (3.363, .009),
            (3.371, .007), (3.388, .006), (3.388, 0)), 16)

    chassis = meshes["Semi_Day_Cab_Chassis"]

    def surface(mesh, material):
        return next(p for p in mesh if p["material"] == materials[material])

    def paint(mesh, material, finish, select):
        # Reuse the exact positions, normals, colours and UVs. Only move complete
        # disconnected panels into a second triangle list with another finish.
        part = surface(mesh, material)
        faces = doc["accessors"][part["indices"]]
        at = doc["bufferViews"][faces["bufferView"]].get("byteOffset", 0) + faces.get("byteOffset", 0)
        assert faces["componentType"] == 5123
        pos = doc["accessors"][part["attributes"]["POSITION"]]
        view = doc["bufferViews"][pos["bufferView"]]
        start = view.get("byteOffset", 0) + pos.get("byteOffset", 0)
        chosen = [select(i, *unpack_from("<3f", raw, start + i * view.get("byteStride", 12)))
                  for i in range(pos["count"])]
        original_faces, new_faces = [], []
        for index in range(0, faces["count"], 3):
            a, b, c = unpack_from("<3H", raw, at+2*index)
            if not chosen[a] == chosen[b] == chosen[c]:
                raise ValueError("A Rookden finish would cut across a panel")
            (new_faces if chosen[a] else original_faces).extend(((a,), (b,), (c,)))
        part["indices"] = stream(original_faces, "H", "SCALAR")
        mesh.append(dict(part, indices=stream(new_faces, "H", "SCALAR"), material=materials[finish]))

    # Split the mirror housings, ribs, arms and mounting pads from the
    # shared door trim. Keep the glass and the painted door handles intact.
    for side in ("L", "R"):
        paint(meshes[f"Semi_Day_Cab_Door_{side}_Trim"], "Plain silver metallic cab",
              "Tandem guard charcoal", lambda i, x, y, z: 1050 <= i < 3087 or i >= 3855)
    paint(body, "Plain silver metallic cab", "Tandem guard charcoal",
          lambda i, x, y, z: 3950 <= i < 4480)

    # The coils already turn back towards three rubber blanks below the
    # manifold. Sleeve each end in a parked plug and a metal locking collar.
    # Both ends remain on the tractor regardless of the trailer chosen.
    for centre in (-.213, .031, .275):
        def socket(distance, x, y, point):
            return centre*point+x, 1.514*point+y, distance

        turned_part(chassis, "Black painted steel", socket, (
            (.614, .012), (.626, .016), (.632, .018), (.641, .018),
            (.647, .024), (.670, .024), (.679, .031), (.694, .031)), 16)
        turned_part(chassis, "Machined steel", socket, (
            (.638, .017), (.641, .027), (.645, .030), (.659, .030),
            (.662, .027), (.662, .020)), 12)

    # The outer cheek mouldings are the last two 306-vertex islands. Keep
    # those in the body colour. The chassis panels end before the side boxes.
    paint(body, "Plain silver metallic front", "Plain silver metallic cab",
          lambda i, x, y, z: i >= 4748)
    surface(body, "Plain silver metallic front")["material"] = materials["Black painted steel"]
    paint(chassis, "Plain silver metallic cab", "XT powder-coated steel",
          lambda i, x, y, z: z > 1.235)
    if digest == ROOKDEN:
        # Only the grille backing remains after the original trim was removed.
        surface(body, "Front identification enamel")["material"] = materials["Black painted steel"]
    else:
        paint(body, "Front identification enamel", "Black painted steel",
              lambda i, x, y, z: abs(x) < .53 and y > 1.70)
    surface(body, "Ruby identification enamel")["material"] = materials["Front identification enamel"]
    for mesh in (body, chassis):
        surface(mesh, "Satin silver radiator weave")["material"] = materials["Grille and rubber trim"]
    surface(chassis, "Silver pressed panel returns")["material"] = materials["Black painted steel"]

    # The roof crown is 3.570 m at both mounts and falls away towards
    # the edges. Let the pedestal penetrate the skin across the whole foot.
    for side in (-1, 1):
        def vertical(height, depth, x, point):
            return side*.780*point + x, height, 2.100*point + depth

        turned_part(body, "Black painted steel", vertical, (
            (3.504, .074), (3.607, .074), (3.614, .083), (3.636, .083),
            (3.643, .077), (3.643, 0)), 24)
        turned_part(body, "Amber moulded optic", vertical, (
            (3.643, .071), (3.663, .071), (3.666, .068), (3.669, .071),
            (3.718, .068), (3.726, .061), (3.731, .042), (3.733, 0)), 24)

    from scania_lights_01410 import add_guards
    add_guards(chassis, materials, stream)
    raw.extend(b"\0" * (-len(raw) % 4))
    doc["buffers"][0]["byteLength"] = len(raw)
    return write_model(doc, bytes(raw))
