"""Bind amber beacons to the upper-body mount authored in each Volvo model."""
import fw30x

from math import isfinite

from runtime.man_light_routing import LAMP_KINDS, LAMP_RECORD
from volvo_light_meshes import glb_parts
from volvo_lights_01410 import STOCK_MOUNTS


def beacon_record(model, upper_pivot):
    document, _ = glb_parts(model)
    anchors = [node for node in document["nodes"] if node.get("name") == "gws_beacon_anchor"]
    if not anchors:
        return b""
    if len(anchors) != 1 or not isinstance(anchors[0].get("translation"), list):
        raise ValueError("Expected one authored Dunfell beacon anchor")
    position = tuple(float(value) for value in anchors[0]["translation"])
    if len(position) != 3 or any(not isfinite(value) or abs(value) > 20 for value in position):
        raise ValueError("Invalid Dunfell beacon anchor")
    position = tuple(value - pivot for value, pivot in zip(position, upper_pivot, strict=True))
    return LAMP_RECORD.pack(6, *position, 0., 0., 0., 650., 12., 120.,
                            STOCK_MOUNTS.index(b"Upper"), LAMP_KINDS["Beacon"], 0, False)


def ec950_work_lights():
    # Donor emitters measured in their Upper or Boom mount frame. The
    # housings are already part of the mesh. Aim outward to clear the cab.
    lamps = (
        (1, b"Upper", "Headlight", (0.71, 1.956, 1.575), 19.944, 12000., 65., 70.),
        (2, b"Upper", "WorkLight", (0.844, 1.956, 1.575), 19.944, 10000., 55., 75.),
        (3, b"Upper", "WorkLight", (1.396, 1.956, 1.575), 24.0, 9000., 55., 85.),
        (4, b"Upper", "WorkLight", (1.53, 1.956, 1.575), 24.0, 9000., 55., 85.),
    ) if fw30x.large() else (
        (1, b"Upper", "Headlight", (0.655, 1.923, 1.455), 19.944, 12000., 65., 70.),
        (2, b"Upper", "WorkLight", (0.864, 1.923, 1.455), 19.944, 10000., 55., 75.),
        (3, b"Upper", "WorkLight", (1.073, 1.923, 1.455), 24.0, 9000., 55., 85.),
        (4, b"Upper", "WorkLight", (1.282, 1.923, 1.455), 24.0, 9000., 55., 85.),
    ) if fw30x.active() else (
        (1, b"Upper", "Headlight", (1.490000, .363851, 2.552710), 19.944, 12000., 65., 70.),
        (2, b"Upper", "WorkLight", (1.144828, 2.341776, 2.387738), 19.944, 10000., 55., 75.),
        (3, b"Boom", "WorkLight", (.452129, 1.204109, 5.251840), 49.003, 9000., 55., 85.),
        (4, b"Boom", "WorkLight", (-.537992, 1.204109, 5.251840), 49.003, 9000., 55., 85.),
    )
    return b"".join(
        LAMP_RECORD.pack(identity, *position, pitch, 0., 0., intensity, reach, beam,
                         STOCK_MOUNTS.index(mount), LAMP_KINDS[kind], 0, True)
        for identity, mount, kind, position, pitch, intensity, reach, beam in lamps
    )
