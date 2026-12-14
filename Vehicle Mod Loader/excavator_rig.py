"""Validate the authored rig included in an excavator mod package."""

import json
from math import dist, isclose
from re import fullmatch


PIVOTS = ("upper", "boom", "stick", "tool")
WHEEL_NAMES = frozenset(f"ex-76_wheel_{index}" for index in range(26))
BUCKET_LINK_PINS = ("rocker_pivot", "dogbone_bucket_pivot", "rocker_rod_pivot")
EC950_SLEW_DEFAULTS = {"max_rpm": 6.9, "acceleration_seconds": 0.85, "brake_seconds": 0.6}


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate excavator rig key {key!r}.")
        result[key] = value
    return result


def number(value, feature, minimum, maximum):
    if type(value) not in (float, int) or not minimum <= value <= maximum:
        raise ValueError(f"Invalid excavator rig {feature}.")
    return float(value)


def vector(value, feature, minimum=-30.0, maximum=30.0):
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError(f"Excavator rig {feature} needs three coordinates.")
    return tuple(number(coordinate, feature, minimum, maximum) for coordinate in value)


def mapping(value, feature):
    if not isinstance(value, dict):
        raise ValueError(f"Excavator rig {feature} needs named fields.")
    return value


def read_rig(data: bytes, mod_id="volvo-ec950el"):
    """Return a validated rig in metres in the Groundwork model's XYZ basis."""
    try:
        document = json.loads(data.decode("utf-8"), object_pairs_hook=unique_keys)
    except (UnicodeError, ValueError, RecursionError) as error:
        raise ValueError("Invalid excavator rig JSON.") from error
    rig = mapping(document, "document")
    if type(rig.get("version")) is not int or rig["version"] != 1 or rig.get("id") != mod_id:
        raise ValueError(f"Expected version 1 of the {mod_id} excavator rig.")

    pivots = mapping(rig.get("pivots"), "pivots")
    for name in PIVOTS:
        pivots[name] = vector(pivots.get(name), f"{name} pivot")
    for start, end in zip(PIVOTS, PIVOTS[1:]):
        if not 0.15 <= dist(pivots[start], pivots[end]) <= 18:
            raise ValueError(f"Invalid excavator linkage between {start} and {end}.")

    linkage = mapping(rig.get("linkage_measurements"), "linkage measurements")
    width = number(linkage.get("bucket_width_m"), "bucket width", 0.4, 8.0)
    number(linkage.get("bucket_inside_width_m"), "inside bucket width", 0.3, width)
    number(rig.get("lift_ram_half_spacing_m"), "boom ram half-spacing", 0.1, 2.0)

    for feature, names in (("attachment_points", ("quick_coupler", "rigging_rope")),
                           ("cameras", ("chase", "cabin"))):
        points = mapping(rig.get(feature), feature)
        for name in names:
            points[name] = vector(points.get(name), f"{name} {feature}")
    if "driver_root" in rig:
        rig["driver_root"] = vector(rig["driver_root"], "driver root")
    if "driver_seat_trim" in rig:
        rig["driver_seat_trim"] = vector(rig["driver_seat_trim"], "driver seat trim", -3, 3)

    if "cabin_display" in rig:
        display = mapping(rig["cabin_display"], "cab display")
        for name in ("instrument_tag", "rear_tag"):
            tag = display.get(name)
            if not isinstance(tag, str) or fullmatch(r"[0-9a-f]{32}", tag) is None:
                raise ValueError(f"Invalid EC950EL cab display {name}.")
        if display["instrument_tag"] == display["rear_tag"]:
            raise ValueError("EC950EL cab displays need distinct texture tags.")
        display["rear_eye"] = vector(display.get("rear_eye"), "rear camera eye")
        for name in ("rear_forward", "rear_up"):
            direction = vector(display.get(name), name, -1, 1)
            if not isclose(sum(axis * axis for axis in direction), 1, abs_tol=0.001):
                raise ValueError(f"Invalid rear camera unit vector {name}.")
            display[name] = direction
        dot = sum(a * b for a, b in zip(display["rear_forward"], display["rear_up"], strict=True))
        if abs(dot) > 0.001:
            raise ValueError("EC950EL rear camera forward and up vectors must be perpendicular.")

    proxies = rig.get("collision_proxies")
    if not isinstance(proxies, list) or len(proxies) != 1:
        raise ValueError("Excavator rig needs one undercarriage collision proxy.")
    proxy = mapping(proxies[0], "undercarriage collision proxy")
    if proxy.get("name") != "undercarriage":
        raise ValueError("Expected an undercarriage collision proxy.")
    proxy["center"] = vector(proxy.get("center"), "undercarriage collision centre")
    proxy["half_extents"] = vector(proxy.get("half_extents"), "undercarriage collision half-extents", 0.1, 8)

    for name, ram in mapping(rig.get("hydraulics", {}), "hydraulics").items():
        ram = mapping(ram, f"{name} hydraulic cylinder")
        for endpoint in ("base", "rod"):
            ram[endpoint] = vector(ram.get(endpoint), f"{name} hydraulic cylinder {endpoint}")
        if dist(ram["base"], ram["rod"]) < 0.15:
            raise ValueError(f"Invalid length of the {name} hydraulic cylinder.")

    if "bucket_linkage" in rig:
        links = mapping(rig["bucket_linkage"], "bucket linkage")
        for name in BUCKET_LINK_PINS:
            links[name] = vector(links.get(name), f"bucket linkage {name}")
        if rig.get("id") in ("volvo-ec950el", "fellward-f30x", "fellward-f46x"):
            tooth = vector(links.get("teeth_contact"), "bucket tooth contact")
            # Older version 1 packages only declared the tooth point. Keep
            # them importable; new packages may specify the separate trigger.
            pickup = (vector(links["pickup_trigger"], "bucket pickup trigger")
                      if "pickup_trigger" in links else tooth)
            if dist(tooth, pickup) > 0.3:
                raise ValueError("EC950EL bucket pickup trigger misses the teeth.")
            links["teeth_contact"] = tooth
            links["pickup_trigger"] = pickup
        if "travel_rad" in links:
            limit = links["travel_rad"]
            if not isinstance(limit, list) or len(limit) != 2:
                raise ValueError("Excavator bucket travel needs curl and dump limits.")
            curl = number(limit[0], "bucket curl limit", -3.5, 0)
            dump = number(limit[1], "bucket dump limit", curl + 0.2, 0.5)
            links["travel_rad"] = (curl, dump)
        if "collision_contour" in links:
            contour = links["collision_contour"]
            if not isinstance(contour, list) or len(contour) != 25:
                raise ValueError("Excavator bucket collision needs a 25-point contour.")
            contour = [vector(point, "bucket collision point") for point in contour]
            segments = list(zip(contour, contour[1:] + contour[:1], strict=True))
            area = sum(a[1] * b[2] - b[1] * a[2] for a, b in segments) / 2
            if any(abs(point[0]) > 0.01 for point in contour) or area < 0.05:
                raise ValueError("Invalid excavator bucket collision contour winding or extent.")
            links["collision_contour"] = contour

    wheels = mapping(rig.get("wheel_centres", {}), "wheel centres")
    for name, centre in wheels.items():
        if name not in WHEEL_NAMES:
            raise ValueError(f"Invalid excavator wheel name {name!r}.")
        wheels[name] = vector(centre, f"{name} centre", -8, 8)
    radii = mapping(rig.get("wheel_radii_m", {}), "wheel radii")
    for name, radius in radii.items():
        if name not in wheels:
            raise ValueError(f"Excavator wheel radius {name!r} needs a matching centre.")
        radii[name] = number(radius, f"{name} radius", 0.01, 3.5)

    if "slew" in rig:
        slew = mapping(rig["slew"], "slew motor")
        slew["max_rpm"] = number(slew.get("max_rpm"), "slew speed", 0.5, 25)
        for name in ("acceleration_seconds", "brake_seconds"):
            slew[name] = number(slew.get(name), f"slew {name}", 0.1, 5)

    return rig
