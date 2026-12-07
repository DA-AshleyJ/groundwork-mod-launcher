"""Read the rig used by the EC530EL's lift rams and Dig Assist controller."""

from dataclasses import dataclass
import json
from math import hypot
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
    return EC530Rig(half_spacing, DigAssistRig(boom, bucket, *geometry, edge_pitch))
