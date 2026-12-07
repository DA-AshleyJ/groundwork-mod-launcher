"""Validate a UK Tipper package rig and configure its Steam cargo adapters."""

import json
from math import cos, hypot, sin
from struct import Struct


RIG_VERSION = 1
RIG_LAYOUT = Struct("<I105f")
RIG_FIELDS = (
    ("hinge_yz_m", 2, -15, 15),
    ("max_bed_angle_rad", 1, 0.1, 1.2),
    ("cargo_bounds_m", 4, -15, 15),
    ("cargo_heights_m", 2, 0, 10),
    ("discharge_z_m", 2, -15, 15),
    ("hoist_stage_starts_m", 7, 0.01, 10),
    ("hoist_stage_stroke_m", 1, 0.01, 5),
    ("hoist_rest_length_m", 1, 0.1, 20),
    ("hoist_base_yz_m", 2, -15, 15),
    ("hoist_bed_offset_yz_m", 2, -15, 15),
    ("tailgate_offset_yz_m", 2, -15, 15),
    ("tailgate_extra_angle_rad", 1, 0, 0.75),
)
BOX_FIELDS = {"bed_boxes": 5, "chassis_boxes": 8}


def encode_tipper_rig(data):
    rig = json.loads(data)
    keys = {"version", *BOX_FIELDS, *(name for name, _, _, _ in RIG_FIELDS)}
    if not isinstance(rig, dict) or set(rig) != keys or type(rig["version"]) is not int or rig["version"] != RIG_VERSION:
        raise ValueError("Invalid UK Tipper rig fields or version")

    def numbers(name, values, count, low, high):
        if (not isinstance(values, list) or len(values) != count
                or any(type(value) not in (int, float) or not low <= value <= high for value in values)):
            raise ValueError(f"Invalid {name} in the UK Tipper rig")
        return values

    fields = []
    for name, count, low, high in RIG_FIELDS:
        values = [rig[name]] if count == 1 else rig[name]
        fields.extend(numbers(name, values, count, low, high))

    left, right, rear, front = rig["cargo_bounds_m"]
    floor, top = rig["cargo_heights_m"]
    lip, drop = rig["discharge_z_m"]
    if not (right - left >= 0.5 and front - rear >= 1 and top > floor and front > lip >= rear > drop):
        raise ValueError("Invalid cargo bed dimensions in the UK Tipper rig")

    hinge_y, hinge_z = rig["hinge_yz_m"]
    lower_y, lower_z = rig["hoist_base_yz_m"]
    upper_y, upper_z = rig["hoist_bed_offset_yz_m"]
    for step in range(17):
        angle = rig["max_bed_angle_rad"] * step / 16
        dy = hinge_y + cos(angle) * upper_y + sin(angle) * upper_z - lower_y
        dz = hinge_z + cos(angle) * upper_z - sin(angle) * upper_y - lower_z
        if hypot(dy, dz) + dy < 0.01:
            raise ValueError("The UK Tipper hoist cannot articulate through the bed travel")

    for key, count in BOX_FIELDS.items():
        boxes = rig[key]
        if not isinstance(boxes, list) or len(boxes) != count:
            raise ValueError(f"Invalid {key} in the UK Tipper rig")
        for box in boxes:
            if not isinstance(box, list) or len(box) != 2:
                raise ValueError(f"Invalid shape in {key} in the UK Tipper rig")
            fields.extend(numbers(key, box[0], 3, -15, 15))
            fields.extend(numbers(key, box[1], 3, 0.01, 10))
    return RIG_LAYOUT.pack(RIG_VERSION, *fields)


def configure_tipper_component(compiled, rig):
    if rig is None:
        return compiled

    import pefile

    dll = pefile.PE(data=compiled, fast_load=True)
    dll.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_EXPORT"]])
    table = getattr(dll, "DIRECTORY_ENTRY_EXPORT", None)
    address = next((symbol.address for symbol in table.symbols if symbol.name == b"TipperRig"), None) if table else None
    if address is None:
        raise ValueError("The launcher needs its updated UK Tipper runtime files")
    section = dll.get_section_by_rva(address)
    if (section is None or not section.Characteristics & 0x80000000
            or address - section.VirtualAddress + RIG_LAYOUT.size > section.SizeOfRawData
            or len(rig) != RIG_LAYOUT.size):
        raise ValueError("Unexpected UK Tipper runtime rig layout")
    offset = dll.get_offset_from_rva(address)
    if (compiled[offset:offset + 4] != rig[:4] or len(compiled) < offset + RIG_LAYOUT.size):
        raise ValueError("Unexpected UK Tipper runtime rig version")
    return compiled[:offset] + rig + compiled[offset + RIG_LAYOUT.size:]
