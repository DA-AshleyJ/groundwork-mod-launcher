"""G500 XT scene emitters, measured on the cab and chassis in sg500.glb."""

from runtime.man_light_routing import LAMP_KINDS, LAMP_RECORD


# Retain the Steam TT-64 switch IDs, beam directions, intensities and ranges.
# The two front reflector bowls are behind a curved transparent cover, so
# the outer beams sit 83 mm further back than the inner beams. The rear
# beams use the outer red lenses, clear of the amber and reverse lenses.
def fixture_records():
    lamps = (
        (1, "Headlight", (-1.100, 1.062, 3.391), 3000, 60, 98),
        (2, "Headlight", ( .921, 1.047, 3.474), 10000, 60, 88),
        (3, "RearLight", (-.865, .547, -3.205), 10000, 4, 100),
        (4, "RearLight", ( .865, .547, -3.205), 10000, 4, 100),
        (5, "Beacon", (.503, 3.839, 1.100), 10000, 12, 50),
        (6, "Headlight", (-.921, 1.047, 3.474), 10000, 60, 98),
        (7, "Headlight", (1.100, 1.062, 3.391), 3000, 60, 88),
    )
    records = []
    for number, kind, position, intensity, distance, beam in lamps:
        pitch = 4 if kind == "Headlight" else 0
        yaw = -180 if kind == "RearLight" else 0
        records.append(LAMP_RECORD.pack(number, *position, pitch, yaw, 0, intensity, distance, beam,
                                        0, LAMP_KINDS[kind], 0, kind != "Beacon"))
    return b"".join(records)
