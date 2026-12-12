"""G500 XT scene emitters, measured on the cab and chassis in sg500.glb."""

from runtime.man_light_routing import LAMP_KINDS, LAMP_RECORD


# Retain the Steam TT-64 switch IDs. Pair the beams by reflector type and
# share the warning light output between the two roof beacons.
# The two front reflector bowls are behind a curved transparent cover, so
# the outer beams sit 83 mm further back than the inner beams. The rear
# beams use the outer red lenses, clear of the amber and reverse lenses.
def fixture_records():
    lamps = (
        (1, "Headlight", (-1.100, 1.062, 3.391), 3000, 60, 98),
        (2, "Headlight", ( .921, 1.047, 3.474), 10000, 60, 88),
        (3, "RearLight", (-.865, .547, -3.205), 10000, 4, 100),
        (4, "RearLight", ( .865, .547, -3.205), 10000, 4, 100),
        (5, "Beacon", (.780, 3.688, 2.100), 5000, 9, 50),
        (6, "Headlight", (-.921, 1.047, 3.474), 10000, 60, 88),
        (7, "Headlight", (1.100, 1.062, 3.391), 3000, 60, 98),
        (8, "Beacon", (-.780, 3.688, 2.100), 5000, 9, 50),
    )
    records = []
    for number, kind, position, intensity, distance, beam in lamps:
        pitch = 4 if kind == "Headlight" else 0
        yaw = -180 if kind == "RearLight" else 0
        records.append(LAMP_RECORD.pack(number, *position, pitch, yaw, 0, intensity, distance, beam,
                                        0, LAMP_KINDS[kind], 0, kind != "Beacon"))
    return b"".join(records)

def add_guards(mesh, materials, stream):
    """Bent steel lamp guards following the G500's wraparound lens profile."""
    from math import cos, hypot, sin, tau

    vertices, normals, triangles = [], [], []
    # (distance from centre, fore/aft). Leave room behind the two cross
    # wires for the vertical wires, and keep both reflector axes open.
    rail = ((.810, 3.500), (.870, 3.501), (.970, 3.493), (1.030, 3.467),
            (1.078, 3.439), (1.138, 3.381), (1.168, 3.355), (1.215, 3.298))

    def wire(path, radius, vertical=False):
        sides = 8
        for i, (x, y, z) in enumerate(path):
            x0, _, z0 = path[max(i-1, 0)]
            x1, _, z1 = path[min(i+1, len(path)-1)]
            dx, dz = x1-x0, z1-z0
            start = len(vertices)
            for j in range(sides):
                c, s = cos(tau*j/sides), sin(tau*j/sides)
                if vertical:
                    nx, ny, nz = c, 0, -s
                else:
                    length = hypot(dx, dz)
                    nx, ny, nz = -dz*s/length, c, dx*s/length
                vertices.append((x+radius*nx, y+radius*ny, z+radius*nz))
                normals.append((nx, ny, nz))
                if i:
                    a, b = start+j, start+(j+1) % sides
                    triangles.extend(((a-sides, b-sides, a), (a, b-sides, b)))

    for sign in (-1, 1):
        for height, radius in ((.880, .005), (.980, .0036), (1.090, .0036), (1.183, .005)):
            wire([(sign*x, height, z) for x, z in rail], radius)
        for j in (0, 1, 2, 4, 6, 7):
            x, z = rail[j]
            edge = j in (0, 7)
            z -= 0 if edge else .005
            wire([(sign*x, y, z) for y in (.880, 1.183)], .005 if edge else .003, True)
            if edge:
                for y in (.880, 1.183):
                    wire([(sign*x, y, z-.114), (sign*x, y, z)], .010)

    pos = stream(vertices, "3f", "VEC3", min=list(map(min, zip(*vertices))),
                 max=list(map(max, zip(*vertices))))
    normal = stream(normals, "3f", "VEC3")
    indices = stream([(i,) for tri in triangles for i in tri], "H", "SCALAR")
    mesh.append(dict(attributes=dict(POSITION=pos, NORMAL=normal), indices=indices,
                     material=materials["XT powder-coated steel"], mode=4))
