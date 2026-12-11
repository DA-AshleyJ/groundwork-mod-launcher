"""Per-instance driver and view placements for Steam 0.1.4.10 vehicles."""
from dataclasses import dataclass
import json
import re
from struct import pack, unpack_from


CAMERA = 0x4DE3DB0
WORKER = 0x4DE4220
EX76_CAMERA_PIVOT_Y = 1.28
EYE = (0.625, 2.835, 1.987)
SEAT_TRIM = (0.115, 0.295, 1.057)
STEERING_HUB = (0.625, 2.310, 2.435)
STEERING_NODE = "Semi_Day_Cab_Steering_Wheel"
STEERING_SPACE = "scania_column_space"
STEERING_CENTRE = "scania_column_hub"
NUMBER = rb"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"
VECTOR = re.compile(rb"\s*\(\s*(" + NUMBER + rb")\s*,\s*(" + NUMBER
                    + rb")\s*,\s*(" + NUMBER + rb")\s*,?\s*\)\s*(?=,|$)")
COMMENTS_OR_STRINGS = re.compile(rb'"(?:\\.|[^"\\])*"|//[^\r\n]*|/\*.*?\*/', re.DOTALL)


@dataclass(frozen=True)
class CabRig:
    eye: tuple[float, float, float] = EYE
    seat_trim: tuple[float, float, float] = SEAT_TRIM
    steering_hub: tuple[float, float, float] = STEERING_HUB


DEFAULT_CAB_RIG = CabRig()


def read_cab_rig(data):
    """Read the coordinates used by the Scania's native cab and mesh bindings."""
    data = COMMENTS_OR_STRINGS.sub(lambda match: match[0] if match[0].startswith(b'"') else b" ", data)

    def section(name):
        sections = list(re.finditer(rb"\b" + name + rb"\s*:", data))
        if not sections:
            return b""
        values = re.match(rb"\s*\{([^{}]*)\}", data[sections[0].end():])
        if len(sections) != 1 or values is None:
            raise ValueError(f"Invalid {name.decode()} section in the Scania rig.")
        return values[1]

    def coordinate(section_data, name, fallback=None):
        fields = list(re.finditer(rb'"' + name + rb'"\s*:', section_data))
        if not fields and fallback is not None:
            return fallback
        match = VECTOR.match(section_data, fields[0].end()) if len(fields) == 1 else None
        if not match:
            raise ValueError(f"Invalid {name.decode()} coordinates in the Scania rig.")
        placement = tuple(float(value) for value in match.groups())
        if not all(-20 <= value <= 20 for value in placement):
            raise ValueError(f"Out-of-range {name.decode()} coordinates in the Scania rig.")
        return placement

    pivots = section(b"pivots")
    return CabRig(coordinate(section(b"cameras"), b"cabin"),
                  coordinate(pivots, b"driver_seat_trim", SEAT_TRIM),
                  coordinate(pivots, b"steering_hub", STEERING_HUB))


def steering_mesh(data, *, cab_rig=DEFAULT_CAB_RIG):
    """Bake wheel vertices into the spinning column's frame; leave other meshes alone."""
    size = unpack_from("<I", data, 12)[0]
    scene = json.loads(data[20:20+size])
    node = next(n for n in scene["nodes"] if n.get("name") == STEERING_NODE)
    extras = node.setdefault("extras", {})
    hub = cab_rig.steering_hub
    if extras.get(STEERING_SPACE) == "local":
        if tuple(extras.get(STEERING_CENTRE, STEERING_HUB)) != hub:
            raise ValueError("The Scania steering mesh was already baked for a different hub.")
        return data
    mesh = scene["meshes"][node["mesh"]]
    binary = bytearray(data[28+size:])
    node_translation = node.get("translation", (0, 0, 0))
    if any(k in node for k in ("rotation", "scale", "matrix", "children")):
        raise ValueError("Unsupported Scania steering wheel bind transform")
    # Retain the native steering parent's fixed rotation. The rig sets its centre.
    qx, qw = -.8432440757751465, .5375308990478516
    cosine, sine = 1-2*qx*qx, 2*qx*qw
    remapped = {}
    for prim in mesh["primitives"]:
        for semantic in ("POSITION", "NORMAL", "TANGENT"):
            attrs = prim["attributes"]
            if semantic not in attrs:
                continue
            original = attrs[semantic]
            key = (original, semantic)
            if key in remapped:
                attrs[semantic] = remapped[key]
                continue
            acc = scene["accessors"][original]
            width = 4 if semantic == "TANGENT" else 3
            if acc["componentType"] != 5126 or acc["type"] != f"VEC{width}" or "sparse" in acc:
                raise ValueError(f"Unsupported Scania wheel {semantic} accessor")
            view = scene["bufferViews"][acc["bufferView"]]
            offset = view.get("byteOffset", 0) + acc.get("byteOffset", 0)
            stride = view.get("byteStride", 4*width)
            values = []
            for i in range(acc["count"]):
                vector = unpack_from("<" + "f"*width, binary, offset + stride*i)
                x,y,z = vector[:3]
                if semantic == "POSITION":
                    x,y,z = (v+t-h for v,t,h in zip((x,y,z),node_translation,hub))
                values.append((x,cosine*y+sine*z,-sine*y+cosine*z,*vector[3:]))
            binary.extend(bytes(-len(binary)%4))
            start = len(binary)
            for value in values:
                binary.extend(pack("<" + "f"*width,*value))
            vi = len(scene["bufferViews"])
            scene["bufferViews"].append({"buffer":0,"byteOffset":start,"byteLength":len(binary)-start,"target":34962})
            new = dict(acc, bufferView=vi, byteOffset=0)
            if semantic == "POSITION" or "min" in new:
                new["min"] = list(map(min,zip(*values)))
                new["max"] = list(map(max,zip(*values)))
            attrs[semantic] = remapped[key] = len(scene["accessors"])
            scene["accessors"].append(new)
    node.pop("translation",None)
    extras[STEERING_SPACE] = "local"
    if hub != STEERING_HUB:
        extras[STEERING_CENTRE] = hub
    scene["buffers"][0]["byteLength"] = len(binary)
    encoded = json.dumps(scene,ensure_ascii=False,separators=(",",":")).encode()
    encoded += b" " * (-len(encoded)%4)
    binary.extend(bytes(-len(binary)%4))
    return (pack("<4sIIII",b"glTF",2,28+len(encoded)+len(binary),len(encoded),0x4E4F534A)
            + encoded + pack("<II",len(binary),0x004E4942) + binary)


def fleet_record(world, index):
    return f"""
        mov r9, {world}
        test r9, r9
        jz stock
        mov r10, {index}
        cmp r10, [r9+0x2e58]
        jae stock
        imul r10, r10, 0x620
        add r10, [r9+0x2e50]
        mov r9, r10
    """


def install(base, thunk, patch, rel, literal, match_numbered, *, cab_rig=DEFAULT_CAB_RIG,
            ec530_rig=None, ec950_rig=None):
    # Normal Win64 calls. The original lookup takes the destination in RCX and
    # the native kind in DL. Each selected record comes from that caller's frame.
    sites = (
        (0x4484659, "e852f79500", CAMERA, "mov r9, [rsp+0x90]", ""),
        (0x3D2AF03, "488d8d50020000e811930b01", WORKER,
         "lea r9, [rax+rcx]", "lea rcx, [rbp+0x250]"),
        (0x46D4454, "e8c7fd7000", WORKER,
         fleet_record("[rbp+0xba0]", "[rbp+0x710]"), ""),
        (0x46DCBE4, "e837767000", WORKER,
         fleet_record("rsi", "[rsi+0x3178]"), ""),
    )
    entries = {}
    for site, signature, lookup, select, destination in sites:
        camera = lookup == CAMERA
        placements = []
        if cab_rig is not None:
            placements.append(("scania", 18, b"-scania-xt-6x4",
                               cab_rig.eye if camera else cab_rig.seat_trim))
        if camera and ec530_rig is not None and ec530_rig.cabin_camera_m is not None:
            x, y, z = ec530_rig.cabin_camera_m
            placements.append(("ec530", 25, b"-volvo-ec530el",
                               (x, y - EX76_CAMERA_PIVOT_Y, z)))
        if ec950_rig is not None:
            if camera:
                x, y, z = ec950_rig["cameras"]["cabin"]
                # The EX-76 camera caller already adds the native slew origin.
                point = (x, y - EX76_CAMERA_PIVOT_Y, z)
            else:
                point = ec950_rig.get("driver_seat_trim")
            if point is not None:
                placements.append(("ec950", 25, b"-volvo-ec950el", point))
        if not placements:
            continue

        routes = []
        data = []
        for index, (name, family, suffix, point) in enumerate(placements):
            fallback = f"placement_{index + 1}" if index + 1 < len(placements) else "stock"
            matcher = match_numbered("r9", 8, 0x10, b"runtime-spawn-", suffix,
                                     f"{name}_digits", fallback)
            value = f"{name}_value"
            copy = (f"movups xmm0, [rip+{value}]\nmovups [rcx], xmm0" if camera else
                    f"movq xmm0, [rip+{value}]\nmovq [rcx], xmm0\n"
                    f"movss xmm0, [rip+{value}+8]\nmovss [rcx+8], xmm0")
            routes.append(f"""
                placement_{index}:
                cmp dl, {family}
                jne {fallback}
                cmp byte ptr [r9+0x616], {family}
                jne stock
                {matcher}
                {copy}
                mov rax, rcx
                ret
            """)
            data.append(literal(value, pack("<I3f", 1, *point) if camera else pack("<3f", *point)))
        # One site still holds the machine displacement in RCX on entry.
        # Derive its record before restoring the stock output pointer.
        prepare = select + "\n" + destination if destination else ""
        after_prepare = "" if destination else select
        kind = "\n".join(f"cmp dl, {family}\nje select_record" for _, family, _, _ in placements)
        code = f"""
            {prepare}
            {kind}
            jmp stock
        select_record:
            {after_prepare}
            test r9, r9
            jz stock
            {''.join(routes)}
        stock:
            jmp {base + lookup}
            {''.join(data)}
        """
        address = thunk(code)
        expected = bytes.fromhex(signature)
        patch(site, expected, rel(b"\xe8", site, address).ljust(len(expected), b"\x90"))
        for name, *_ in placements:
            entries[f"{name}-{'eye' if camera else 'driver'}-{site:x}"] = address
    return entries


def install_steering(base, thunk, patch, rel, literal, *, cab_rig=DEFAULT_CAB_RIG):
    from scania_wheel_binding_01410 import MARKER
    first, last = unpack_from("<QQ", MARKER.encode("ascii"))
    start = 0x47F9A99
    expected = bytes.fromhex("f20f10352f526a05f20f11b570030000c785780300005bd3943f")
    code = f"""
        mov r10, [rbp+0x9e0]
        mov r11, [rbp+0x988]
        cmp r11, 8
        ja stock
    descend:
        test r10, r10
        jz stock
        test r11, r11
        jz leaf
        mov r10, [r10+0x170]
        dec r11
        jmp descend
    leaf:
        cmp word ptr [r10+0x16a],0
        je stock
        cmp qword ptr [r10+0x18],16
        jne stock
        mov r10,[r10+0x10]
        test r10,r10
        jz stock
        mov r11,{first:#x}
        cmp [r10],r11
        jne stock
        mov r11,{last:#x}
        cmp [r10+8],r11
        jne stock
        lea r10,[rip+custom_hub]
        jmp write_hub
    stock:
        lea r10,[rip+stock_hub]
    write_hub:
        movsd xmm6,[r10]
        movsd [rbp+0x370],xmm6
        mov r11d,[r10+8]
        mov [rbp+0x378],r11d
        jmp {base+start+len(expected)}
        {literal("custom_hub",pack("<3f",*cab_rig.steering_hub))}
        {literal("stock_hub",pack("<3f",.4828,2.1309,1.1627))}
    """
    address = thunk(code,hook_inside=start)
    patch(start,expected,rel(b"\xe9",start,address).ljust(len(expected),b"\x90"))
    for site in (0x47F9B4A, 0x4802CAF):
        # Both stock render paths duplicate the parent's Z as an immediate.
        # Reuse the already-selected centre also used for the physical parent.
        original = bytes.fromhex("c74418205bd3943f")
        branch = thunk(f"""
            mov r10d,[rbp+0x378]
            mov [rax+rbx+0x20],r10d
            jmp {base+site+len(original)}
        """,hook_inside=site)
        patch(site,original,rel(b"\xe9",site,branch).ljust(len(original),b"\x90"))
    return address
