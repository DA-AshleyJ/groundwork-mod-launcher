"""Per-instance driver and view placements for Steam 0.1.4.10 vehicles."""
import fw30x
from dataclasses import dataclass
import json
import re
from struct import pack, unpack_from


CAMERA = 0x4DE3DB0
WORKER = 0x4DE4220
EX76_CAMERA_PIVOT_Y = 1.28
# The caller adds the EX-20C slew origin. Centre the view between the levers
# and behind the screen rail, above the seat and clear of the headrest.
JD50G_SEAT_DROP = 0.20
JD50G_EYE = (0.734, 2.590 - JD50G_SEAT_DROP - 0.8088, 0.145)
JD50G_SEAT_TRIM = (-0.096, 0.54 - JD50G_SEAT_DROP, -0.495)
# The first release put the driver's eye 62 mm ahead of the headrest.
# Clear the centre LCD above the steering rim while keeping the seat fixed.
ORIGINAL_EYE = (0.625, 2.835, 1.987)
EYE = (0.625, 2.85, 2.20)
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
    eye = coordinate(section(b"cameras"), b"cabin")
    return CabRig(EYE if eye == ORIGINAL_EYE else eye,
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
            raise ValueError("The Rookden steering mesh was already baked for a different hub.")
        return data
    mesh = scene["meshes"][node["mesh"]]
    binary = bytearray(data[28+size:])
    node_translation = node.get("translation", (0, 0, 0))
    if any(k in node for k in ("rotation", "scale", "matrix", "children")):
        raise ValueError("Unsupported Rookden steering wheel bind transform")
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


CRANE_CAMERA_MODE_SITES = (
    # Each site selects either the DR-64's two-view mode table or the
    # three-view table that also includes Cabin. Cover live cycling and the
    # paths that save or restore the selected view when switching machines.
    (0x7391CA5, "80bc101606000014750d", "rax+rdx", 0x7391CBC),
    (0x7393DF6, "4280bc0216060000140f8530010000", "rdx+r8", 0x7393F35),
    (0x7395769, "4280bc021606000014751e", "rdx+r8", 0x7395792),
    (0x73957F9, "4380bc081606000014750f", "r8+r9", 0x7395813),
    (0x73A4047, "4180bc081606000014753a", "r8+rcx", 0x73A408C),
    (0x73A5CA7, "4180b916060000147516", "r9", 0x73A5CC7),
    (0x757E428, "4280bc0a16060000140f85a5000000", "rdx+r9", 0x757E4DC),
    (0x757E472, "4280bc021606000014750f", "rdx+r8", 0x757E48C),
    (0x757E704, "4280bc0a1606000014750f", "rdx+r9", 0x757E71E),
    (0x758012B, "4280bc0216060000140f859e000000", "rdx+r8", 0x75801D8),
    (0x75E7344, "80bdf805000014750f", "rax", 0x75E735C),
    (0x75E7AC4, "4280bc021606000014750f", "rdx+r8", 0x75E7ADE),
    (0x75E8653, "4280bc0a1606000014750f", "rdx+r9", 0x75E866D),
    (0x7627B2E, "80bc021606000014750d", "rdx+rax", 0x7627B45),
)
CRANE_CAMERA_MODE_WRITE_SITES = (0x757E4A9, 0x75801FA)


def _camera_crane_identity(record):
    # These sites live inside native functions, where only R10/R11 are
    # disposable. Scan the numbered ID forwards without a third register.
    prefix, suffix = b"runtime-spawn-", b"-liebherr-ltm1050"
    fixed = len(prefix) + len(suffix)
    checks = [
        "\n".join(f"cmp byte ptr [r11+{i}], {byte}\njne stock"
                  for i, byte in enumerate(text))
        for text in (prefix, suffix)
    ]
    return f"""
        mov r10, qword ptr [{record}+0x10]
        sub r10, {fixed}
        cmp r10, 1
        jb stock
        cmp r10, 20
        ja stock
        mov r11, qword ptr [{record}+8]
        test r11, r11
        jz stock
        {checks[0]}
        add r11, {len(prefix)}
    digits:
        cmp byte ptr [r11], '0'
        jb stock
        cmp byte ptr [r11], '9'
        ja stock
        inc r11
        dec r10
        jnz digits
        {checks[1]}
    """


def install_crane_camera_modes(base, thunk, patch, rel):
    entries = {}
    for site, signature, record, full_modes in CRANE_CAMERA_MODE_SITES:
        expected = bytes.fromhex(signature)
        drill_modes = site + len(expected)
        code = f"""
            cmp byte ptr [{record}+0x616], 20
            jne {base + full_modes}
            {_camera_crane_identity(record)}
            jmp {base + full_modes}
        stock:
            jmp {base + drill_modes}
        """
        address = thunk(code, hook_inside=site)
        patch(site, expected, rel(b"\xe9", site, address).ljust(len(expected), b"\x90"))
        entries[f"crane-camera-modes-{site:x}"] = address
    for site in CRANE_CAMERA_MODE_WRITE_SITES:
        expected = bytes.fromhex("80b816060000140f45ca")
        # The stock comparison and conditional move discard Cabin again
        # when remembering a just-selected mode for this specific machine.
        code = f"""
            cmp byte ptr [rax+0x616], 20
            jne remember_mode
            {_camera_crane_identity("rax")}
        remember_mode:
            mov ecx, edx
        stock:
            jmp {base + site + len(expected)}
        """
        address = thunk(code, hook_inside=site)
        patch(site, expected, rel(b"\xe9", site, address).ljust(len(expected), b"\x90"))
        entries[f"crane-camera-mode-write-{site:x}"] = address
    return entries


def install(base, thunk, patch, rel, literal, match_numbered, *,
            cab_rig=DEFAULT_CAB_RIG, ec530_rig=None, ec950_rig=None, crane_eye=None, jd50g=False, ewr=False):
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
    if crane_eye is not None:
        entries.update(install_crane_camera_modes(base, thunk, patch, rel))
    for site, signature, lookup, select, destination in sites:
        camera = lookup == CAMERA
        placements = []
        if cab_rig is not None:
            placements.append(("scania", 18, b"-scania-xt-6x4",
                               cab_rig.eye if camera else cab_rig.seat_trim))
        if jd50g:
            placements.append(("jd50g", 13, b"-johndeere50g",
                               JD50G_EYE if camera else JD50G_SEAT_TRIM))
        if camera and ewr:
            placements.append(("ewr", 0, b"-volvo-ewr130e", (.733, 1.491, .139)))
        if camera and crane_eye is not None:
            placements.append(("crane", 20, b"-liebherr-ltm1050", crane_eye))
        if camera and ec530_rig is not None and ec530_rig.cabin_camera_m is not None:
            x, y, z = ec530_rig.cabin_camera_m
            placements.append(("ec530", 25, b"-volvo-ec530el",
                               (x, y - EX76_CAMERA_PIVOT_Y, z)))
        crawlers = fw30x.rigs() or ({fw30x.X96: ec950_rig} if ec950_rig else {})
        for key, rig in crawlers.items():
            if camera:
                x, y, z = rig["cameras"]["cabin"]
                point = (x, y - EX76_CAMERA_PIVOT_Y, z)
            else:
                point = rig.get("driver_seat_trim")
            if point is not None:
                label = "ec950" if key == fw30x.X96 else fw30x.MODELS[key]
                placements.append((label, 25, ("-" + key).encode("ascii"), point))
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
