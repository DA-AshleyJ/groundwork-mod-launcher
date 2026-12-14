"""Read the rig used by the EC530EL's lift rams and Dig Assist controller."""

from dataclasses import dataclass
import json
from math import atan2, hypot
from struct import Struct

from excavator_rig import mapping, number, unique_keys


DIG_ASSIST_LAYOUT = Struct("<I15f")
RELEASED_LIFT_RAM_HALF_SPACING = 0.255
BOOM_TRAVEL = (-0.87, 0.45)
BUCKET_TRAVEL = (-3.05, 0.15)


@dataclass(frozen=True)
class DigAssistRig:
    boom_limits_rad: tuple[float, float]
    bucket_limits_rad: tuple[float, float]
    boom_pivot_yz_m: tuple[float, float]
    boom_link_yz_m: tuple[float, float]
    stick_link_yz_m: tuple[float, float]
    tooth_yz_m: tuple[float, float]
    heel_yz_m: tuple[float, float]
    bucket_edge_pitch_rad: float

    def pack(self):
        return DIG_ASSIST_LAYOUT.pack(1, *self.boom_limits_rad, *self.bucket_limits_rad,
                                      *self.boom_pivot_yz_m, *self.boom_link_yz_m, *self.stick_link_yz_m,
                                      *self.tooth_yz_m, *self.heel_yz_m, self.bucket_edge_pitch_rad)


@dataclass(frozen=True)
class EC530Rig:
    lift_ram_half_spacing_m: float
    dig_assist: DigAssistRig
    cabin_camera_m: tuple[float, float, float] | None = None


def _pair(data, name, minimum, maximum):
    pair = data.get(name)
    if not isinstance(pair, list) or len(pair) != 2:
        raise ValueError(f"EC530EL rig {name} needs two coordinates.")
    return number(pair[0], name, minimum, maximum), number(pair[1], name, minimum, maximum)


def read_ec530_rig(data):
    """The Dig Assist links are expressed in the plane of the native EX-76 joints."""
    try:
        rig = mapping(json.loads(data, object_pairs_hook=unique_keys), "document")
    except (UnicodeError, ValueError, RecursionError) as error:
        raise ValueError("Invalid EC530EL rig JSON.") from error
    if type(rig.get("version")) is not int or rig["version"] != 1 or rig.get("id") != "volvo-ec530el":
        raise ValueError("Expected version 1 of the EC530EL rig.")
    half_spacing = number(rig.get("lift_ram_half_spacing_m"), "ram half-spacing", 0.1, 0.8)
    dig = mapping(rig.get("dig_assist"), "Dig Assist")
    boom = _pair(dig, "boom_limits_rad", *BOOM_TRAVEL)
    bucket = _pair(dig, "bucket_limits_rad", *BUCKET_TRAVEL)
    if boom[1] - boom[0] < 0.1 or bucket[1] - bucket[0] < 0.1:
        raise ValueError("EC530EL rig joint limits are out of order or too narrow.")

    geometry = []
    for name in ("boom_pivot_yz_m", "boom_link_yz_m", "stick_link_yz_m", "tooth_yz_m", "heel_yz_m"):
        vector = _pair(dig, name, -15, 15)
        if not 0.1 <= hypot(*vector) <= 15:
            raise ValueError(f"EC530EL rig {name} has an invalid length.")
        geometry.append(vector)
    edge_pitch = number(dig.get("bucket_edge_pitch_rad"), "bucket edge pitch", -1.57, 1.57)
    camera = None
    if "cameras" in rig:
        cameras = mapping(rig["cameras"], "cameras")
        eye = cameras.get("cabin")
        if not isinstance(eye, list) or len(eye) != 3:
            raise ValueError("EC530EL rig cabin camera needs three coordinates.")
        camera = tuple(number(value, "cabin camera", -15, 15) for value in eye)
    return EC530Rig(half_spacing, DigAssistRig(boom, bucket, *geometry, edge_pitch), camera)


def ec950_dig_assist(rig):
    """Use the EC950EL's packaged pivots and cutting contour for grade control."""
    pivots = rig["pivots"]
    upper, boom, stick, tool = (pivots[name] for name in ("upper", "boom", "stick", "tool"))
    links = rig["bucket_linkage"]
    tooth = links["teeth_contact"]
    contour = links["collision_contour"]
    # The back corner at the first lower contour rise is the second contact
    # point on the bucket's cutting face. It moves with the tool joint.
    heel = min(contour, key=lambda point: abs(point[1] - (tool[1] - .09))
               + abs(point[2] - (tool[2] - (.98 if rig.get("id") in ("fellward-f30x", "fellward-f46x") else 1.84))))
    local_tooth = (tooth[1] - tool[1], tooth[2] - tool[2])
    local_heel = (heel[1] - tool[1], heel[2] - tool[2])
    return DigAssistRig(
        (-.87, .45), tuple(links["travel_rad"]),
        (boom[1] - upper[1], boom[2] - upper[2]),
        (stick[1] - boom[1], stick[2] - boom[2]),
        (tool[1] - stick[1], tool[2] - stick[2]),
        local_tooth, local_heel,
        atan2(local_tooth[0] - local_heel[0], local_tooth[1] - local_heel[1]),
    )
