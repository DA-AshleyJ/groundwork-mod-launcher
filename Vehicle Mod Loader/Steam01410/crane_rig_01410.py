"""Bind the Liebherr LTM 1050's packaged rig on the DR-64 constructor.

The crane carries its own rig entry (``assets/rigs/lcran.rig.ron``, asset
``models/lcran.glb``) rather than reusing the stock DR-64 manifest. Node
binding follows the stock DR-64 required-node contract; authored pivots and
measurements below are in glTF model metres (Y up, front +Z).

Live finding (2026-12-10): the DR-64 constructor discards authored
wheel/deck node translations (visual binds store the negated spec, or a
zero spec for chassis/deck) and hardcodes the mast joint record, so the
model must be authored in model space under the stock joint frames and
wheel centres must be supplied by a marker-gated hook (see
``groundwork-vehicle-porting`` skill, DR-64 section). Mast/head travel
sites are still to be pinned.
"""

import json
from math import cos, radians, sin
from struct import pack, unpack, unpack_from

REQUIRED_NODES = (
    "US_Drill_Truck_Chassis",
    "US_Drill_Truck_Wheels_L1", "US_Drill_Truck_Wheels_R1",
    "US_Drill_Truck_Wheels_L2", "US_Drill_Truck_Wheels_R2",
    "US_Drill_Truck_Wheels_L3", "US_Drill_Truck_Wheels_R3",
    "Drill_Rig_Deck", "Drill_Rig_Mast_Pivot", "Drill_Rig_Mast",
    "Drill_Rig_Feed_Chain_Down", "Drill_Rig_Feed_Chain_Return", "Drill_Rig_Feed_Chain_Upper_Wrap",
    "Drill_Rig_Rotary_Head", "Drill_Rig_Drill_Shaft", "US_Drill_Truck_Authored_Drill_Pipe",
    "Drill_Rig_Drill_Bit",
    "Drill_Rig_Foot_FL", "Drill_Rig_Foot_FR", "Drill_Rig_Foot_RL", "Drill_Rig_Foot_RR",
    "Drill_Rig_Ram_FL", "Drill_Rig_Ram_FR", "Drill_Rig_Ram_RL", "Drill_Rig_Ram_RR",
)

RIG_ASSET = "assets/rigs/lcran.rig.ron"
# Donor indoorCameraFront in glTF model coordinates (Y up, front +Z).
DRIVER_EYE = (0.676, 2.403, 2.900)


def _ron_number(number):
    return repr(float(number))


def _ron_vector(vector):
    return "(" + ", ".join(map(_ron_number, vector)) + ")"


def _ron_named(values, formatter):
    return "{" + ", ".join(f"{json.dumps(name)}: {formatter(values[name])}" for name in sorted(values)) + "}"


def rig_ron(rig):
    """Encode the authored crane rig in the native RigManifest asset schema."""
    lines = [
        "(", f"  id: {json.dumps(rig['id'])},", f"  asset: {json.dumps(rig['asset'])},",
        "  source_scale_metres: 1.0,", f"  required_nodes: {json.dumps(REQUIRED_NODES)},",
        "  optional_nodes: [],", "  node_aliases: {},",
    ]
    for field in ("pivots", "linkage_measurements", "attachment_points", "cameras"):
        formatter = _ron_number if field == "linkage_measurements" else _ron_vector
        lines.append(f"  {field}: {_ron_named(rig[field], formatter)},")
    lines.append("  material_overrides: {},")
    proxies = ", ".join(
        "(name: %s, center: %s, half_extents: %s)"
        % (json.dumps(p["name"]), _ron_vector(p["center"]), _ron_vector(p["half_extents"]))
        for p in rig["collision_proxies"])
    lines.extend((f"  collision_proxies: [{proxies}],", ")", ""))
    return "\n".join(lines).encode("utf-8")


MARKER = "!GWS_CRANE_DR64!"
assert len(MARKER) == 16

# DR-64 wheel-centre store in the shared machine constructor. The stock
# sequence writes the pivot position to the frame record
# at [rbp+0x950] before registering the us_drill_truck_wheel_pivot joint.
# The second coordinate is the spin centre height in the model. The crane
# rig's effective rolling radius is separate and controls ground contact.
CENTRE_STORE = 0x4810029
STOCK_STORE = bytes.fromhex(
    "f30f11b550090000"      # movss [rbp+0x950], xmm6
    "c785540900001058293f"  # mov dword [rbp+0x954], 0x3f295810 (0.6615)
    "f30f11bd58090000")     # movss [rbp+0x958], xmm7
# Loop order is L1, R1, L2, R2, L3, R3 (records at [rbp+0x380], stride 0x18).
# At the store, R8 has been overwritten with the axle-Z table pointer
# (0x4810014), so the side bit cannot be read from R8B; the loop counter
# R13-1 (incremented at 0x480FF9B) is the reliable index, as in the Scania
# hook. Left is +X, right is -X in glTF model space.
WHEEL_CENTRES = (
    (0.994, 0.81, 1.348), (-0.983, 0.81, 1.348),    # front axle L/R
    (0.994, 0.81, -1.697), (-0.983, 0.81, -1.697),  # mid axle L/R
    (0.994, 0.81, -3.356), (-0.983, 0.81, -3.356),  # rear axle L/R
)


def _bind_crane_visuals(nodes):
    """Attach authored crane visuals to the boom and upper deck."""
    by_name = {node.get("name"): index for index, node in enumerate(nodes)}
    moving_meshes = (
        "Drill_Rig_Rotary_HeadMesh",
        *(name for name in (f"Liebherr_Telescope_{number}Mesh" for number in range(3, 7))
          if name in by_name),
        "US_Drill_Truck_Authored_Drill_PipeMesh",
        "Drill_Rig_Drill_BitMesh",
    )
    mast_index = by_name["Drill_Rig_Mast"]
    mast_pivot_index = by_name["Drill_Rig_Mast_Pivot"]
    # The deck translation is already baked into its vertices. Keep the
    # authored pivot and the corresponding native record in that same frame.
    nodes[mast_pivot_index]["translation"] = list(MAST_LOCAL)
    parents = {child: parent for parent, node in enumerate(nodes)
               for child in node.get("children", ())}
    deck_index = by_name["Drill_Rig_Deck"]
    mast = nodes[mast_index]
    deck_mesh = nodes[by_name["Drill_Rig_DeckMesh"]]
    # The native bind supplies these origins. Both the legacy and the
    # separate-section exports carry their vertices in crane model space.
    nodes[deck_index].pop("translation", None)
    deck_mesh.pop("translation", None)
    for side in ("L", "R"):
        for axle in (1, 2, 3):
            wheel = f"US_Drill_Truck_Wheels_{side}{axle}"
            nodes[by_name[wheel]].pop("translation", None)
            nodes[by_name[wheel + "Mesh"]].pop("translation", None)
    deck_meshes = ("FeedDownMesh", "FeedReturnMesh", "FeedWrapMesh")
    cable_proxy = "Drill_Rig_Drill_Shaft_geometry"

    # The source meshes already carry model-space vertices. Give each the
    # same local offset as the outer boom. The named drill joints remain in
    # the rig for the constructor, but no longer drive these crane meshes.
    for name in (*moving_meshes, *deck_meshes, cable_proxy):
        index = by_name[name]
        node = nodes[index]
        if "mesh" not in node or node.keys() & {"matrix", "rotation", "scale", "skin"}:
            raise ValueError(f"Unsupported crane boom mesh: {name}")
        children = nodes[parents[index]]["children"]
        children.remove(index)
        if not children:
            del nodes[parents[index]]["children"]
        if name == cable_proxy:
            # The donor hook block already includes the reeved wire runs.
            node.pop("mesh")
        elif name in deck_meshes:
            # These meshes are already baked in deck-space at transport pose.
            # The drill's feed drives the wrong position and stroke for them.
            node["translation"] = list(deck_mesh.get("translation", (0.0, 0.0, 0.0)))
            nodes[deck_index]["children"].append(index)
        else:
            node["translation"] = list(mast.get("translation", (0.0, 0.0, 0.0)))

    # FS25 pad collision shapes remain children of the joined visual meshes
    # in older packages. Groundwork already has its own foot contact shapes.
    for name in ("legsfrontL_footCol", "legsfrontR_footCol", "legsBackL_footCol", "legsBackR_footCol"):
        if name in by_name:
            nodes[by_name[name]].pop("mesh", None)

    # At rest the DR-64 pitches its upright mast down by 86 degrees. The
    # crane is authored horizontally, so cancel that pitch on its visuals
    # about the boom foot. The native mast pivot still supplies luff motion.
    meshes = [mast_index, *(by_name[name] for name in moving_meshes)]
    pivot_children = nodes[mast_pivot_index]["children"]
    pivot_children[:] = [index for index in pivot_children if index not in meshes]
    pitch = radians(-86.0)
    pivot_children.append(len(nodes))
    nodes.append({"name": "Liebherr_Travel_Boom", "children": meshes,
                  "rotation": [sin(pitch / 2), 0.0, 0.0, cos(pitch / 2)]})


def _bind_render_parts(nodes):
    """Bind the mechanically driven parts in the carrier frame."""
    by_name = {node.get("name"): index for index, node in enumerate(nodes)}
    if "cable1" in by_name:
        nodes[by_name["cable1"]].pop("mesh", None)
    chassis = nodes[by_name["US_Drill_Truck_Chassis"]]
    frame_index = len(nodes)
    frame = {"name": "Liebherr_Visual_Root", "children": []}
    nodes.append(frame)
    chassis["children"].append(frame_index)
    parents = {child: parent for parent, node in enumerate(nodes)
               for child in node.get("children", ())}
    parts = (
        "Drill_Rig_DeckMesh", "Drill_Rig_Mast", "FeedDownMesh", "FeedReturnMesh", "FeedWrapMesh",
        "Drill_Rig_Rotary_HeadMesh", *(f"Liebherr_Telescope_{i}Mesh" for i in range(3, 7)),
        "US_Drill_Truck_Authored_Drill_PipeMesh", "Drill_Rig_Drill_BitMesh",
        *(f"{name}{leg}Mesh" for leg in ("FL", "FR", "RL", "RR")
          for name in ("Drill_Rig_Ram_", "Liebherr_Jack_", "Drill_Rig_Foot_")),
    )
    ropes = ("Liebherr_Hoist_Rope_1", "Liebherr_Hoist_Rope_2")
    for name in (*parts, *ropes):
        index = by_name[name]
        node = nodes[index]
        parent = nodes[parents[index]]
        parent["children"].remove(index)
        if not parent["children"]:
            del parent["children"]
        if name not in ropes:
            node.pop("translation", None)
            node.pop("rotation", None)
            node.pop("scale", None)
        frame["children"].append(index)


def bind_model(data, marker=MARKER, *, render_parts=None):
    """Bind the crane's visible boom and tag its model for the rig hooks."""
    size = unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20:20 + size])
    nodes = doc["nodes"]
    if any(node.get("name") == marker for node in nodes):
        return data
    _bind_crane_visuals(nodes)
    if render_parts is None:
        render_parts = any(node.get("name") == "Liebherr_Hoist_Rope_1" for node in nodes)
    if render_parts:
        _bind_render_parts(nodes)
    scene = doc["scenes"][doc.get("scene", 0)]
    scene["nodes"].append(len(nodes))
    nodes.append({"name": marker})
    encoded = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode()
    encoded += b" " * (-len(encoded) % 4)
    tail = data[20 + size:]
    return pack("<4sIIII", b"glTF", 2, 20 + len(encoded) + len(tail),
                len(encoded), 0x4E4F534A) + encoded + tail


def _gate_walk(stock):
    """Walk the name B-tree to its leftmost key and compare the marker.

    Scania-exact bounded walk: descend at most the height budget, stopping
    at the leaf without dereferencing past it. (A null-terminated variant
    crashed at crane construction with 0xC0000409: past-leaf +0x170 fields
    are not null child pointers in this tree. Verified by bisection
    2026-12-10.) Falls through on match, jumps to ``stock`` otherwise.
    Clobbers R10/R11 only.
    """
    first, second = unpack("<QQ", MARKER.encode("ascii"))
    return f"""
        mov r10, [rbp+0x9c0]
        mov r11, [rbp+0x9b0]
        cmp r11, 8
        ja {stock}
    leftmost:
        test r10, r10
        jz {stock}
        test r11, r11
        jz leaf
        mov r10, [r10+0x170]
        dec r11
        jmp leftmost
    leaf:
        cmp word ptr [r10+0x16a], 0
        je {stock}
        cmp qword ptr [r10+0x18], 16
        jne {stock}
        mov r10, [r10+0x10]
        test r10, r10
        jz {stock}
        mov r11, {first:#x}
        cmp [r10], r11
        jne {stock}
        mov r11, {second:#x}
        cmp [r10+8], r11
        jne {stock}
    """


def install_wheels(base, thunk, patch, rel):
    centres = b"".join(pack("<4f", x, y, z, 0) for x, y, z in WHEEL_CENTRES)
    encoded = ",".join(map(str, centres))
    stock = ",".join(str(value) for value in STOCK_STORE)
    site = CENTRE_STORE
    # Mirror the Scania hook: save RAX (live at the store, consumed by
    # `or r8, rax` at 0x4810057), gate on the marker node in the model tree
    # (root [rbp+0x9C0], height [rbp+0x9B0] at this site in the DR-64 branch),
    # then index centres by the loop counter R13-1 and fall through to the
    # untouched stock store otherwise.
    gate = _gate_walk("stock")
    addr = thunk(f"""
        mov [rsp+0x20], rax
        {gate}
        lea r10, [r13-1]
        cmp r10, 5
        ja stock
        shl r10, 4
        lea r11, [rip+crane_centres]
        add r11, r10
        movss xmm6, [r11]
        movss xmm7, [r11+8]
        mov r10d, [r11+4]
        movss [rbp+0x950], xmm6
        mov [rbp+0x954], r10d
        movss [rbp+0x958], xmm7
        jmp resume
    stock:
        .byte {stock}
    resume:
        mov rax, [rsp+0x20]
        jmp {base + site + len(STOCK_STORE):#x}
    crane_centres:
        .byte {encoded}
    """, hook_inside=site)
    patch(site, STOCK_STORE, rel(b"\xe9", site, addr).ljust(len(STOCK_STORE), b"\x90"))
    return {"crane-wheel-centres": addr}


MAST_RECORD = 0x480237E
MAST_STOCK = bytes.fromhex(
    "0f2805abc96905"      # movaps xmm0, [rip+0x569c9ab]  (stock quat)
    "420f11442008"        # movups [rax+r12+8], xmm0
    "f20f1005adc96905"    # movsd xmm0, [rip+0x569c9ad]   (stock pos xy)
    "f2420f11442018"      # movsd [rax+r12+0x18], xmm0
    "42c74420209a9999c0"  # mov dword [rax+r12+0x20], -3.55
)
# The bound deck node is at the model origin, with its offset baked into the
# mesh. Store the full authored boom foot in that frame.
MAST_LOCAL = (0.0, 3.765, -4.786)


def install_mast(base, thunk, patch, rel):
    """Write the crane mast-pivot local into the stock mast scene record."""
    stock = ",".join(str(value) for value in MAST_STOCK)
    ybits, zbits = (unpack("<I", pack("<f", value))[0] for value in MAST_LOCAL[1:])
    gate = _gate_walk("stock")
    addr = thunk(f"""
        mov [rsp+0x20], rax
        {gate}
        mov rax, [rsp+0x20]
        pxor xmm0, xmm0
        movups [rax+r12+8], xmm0
        mov dword ptr [rax+r12+0x14], 0x3f800000
        mov dword ptr [rax+r12+0x18], 0
        mov dword ptr [rax+r12+0x1c], {ybits:#x}
        mov dword ptr [rax+r12+0x20], {zbits:#x}
        jmp resume
    stock:
        mov rax, [rsp+0x20]
        .byte {stock}
    resume:
        jmp {base + MAST_RECORD + len(MAST_STOCK):#x}
    """, hook_inside=MAST_RECORD)
    patch(MAST_RECORD, MAST_STOCK, rel(b"\xe9", MAST_RECORD, addr).ljust(len(MAST_STOCK), b"\x90"))
    return {"crane-mast-local": addr}


def install(base, thunk, patch, rel, *, rig=None, match_numbered=None):
    """Bind authored crane wheel centres in the DR-64 constructor branch."""
    entries = install_wheels(base, thunk, patch, rel)
    entries.update(install_mast(base, thunk, patch, rel))
    return entries
