"""John Deere 50G lights measured in the compact excavator rest pose."""

from runtime.man_light_routing import LAMP_KINDS, LAMP_RECORD
from volvo_lights_01410 import STOCK_MOUNTS


def fixture_records():
    # Model-space points just ahead of the cab roof lip and outboard of
    # the boom web. Use the native mount frames and suppress stock housings.
    upper = (0., .8088, 0.)
    boom = (-.0765, 1.6293, .339)
    lamps = (
        (1, b"Upper", upper, "Headlight", (.206, 3.188, .742), 22., -12., 3800., 32., 75.),
        (2, b"Upper", upper, "Headlight", (1.208, 3.188, .742), 22., 12., 3800., 32., 75.),
        (3, b"Boom", boom, "WorkLight", (-.241, 3.542, 2.326), 42., -6., 3200., 26., 85.),
    )
    return b"".join(
        LAMP_RECORD.pack(identity, *(v - p for v, p in zip(point, pivot, strict=True)),
                         pitch, yaw, 0., intensity, reach, beam, STOCK_MOUNTS.index(mount),
                         LAMP_KINDS[kind], 0, True)
        for identity, mount, pivot, kind, point, pitch, yaw, intensity, reach, beam in lamps
    )
