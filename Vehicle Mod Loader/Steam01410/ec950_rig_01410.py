"""Bind the EC950EL's packaged rig in the checked Steam 0.1.4.10 excavator constructor."""
import fw30x

import json
from math import tau
from struct import pack, unpack

from EC530EL.lift_pins import DESCRIPTORS, HALF_SPACING, MARKER as EC530_MARKER, STOCK
from excavator_rig import BUCKET_LINK_PINS, EC950_SLEW_DEFAULTS
from scania_wheel_binding_01410 import mark_model


MARKER = "!GWS_VOLVO_950EL"
RIG_ASSET = "assets/rigs/v0950.rig.ron"
REQUIRED_NODES = ("track_1", "track_2", "chassis", "body", "cabin", "door", "p1", "p2", "p3",
                  "a1", "a2", "a3", "h1", "h2", "ex-76_wheel_0", "ex-76_wheel_25")
RAMS = {"lift_left": 0x850, "lift_right": 0x880, "stick": 0x8b0, "bucket": 0x8e0}
PIVOT_SWEEPS = (
    (0x739f38a, "48b900000000e8a30c3f", "r15", "rcx", "rsp+0xc8", 0x739f42a),
    (0x7544a29, "48b900000000e8a30c3f", "rsi", "rcx", "rsp+0xc8", 0x7544ac9),
    (0x7544d50, "48b800000000e8a30c3f", "rsi", "rax", "rbx", 0x7544dce),
)
BUCKET_WIDTH_LOADS = (
    (0x739f48d, "f20f10051b58ec03", "r15", "xmm0"),
    (0x7544b20, "f20f10058801d203", "rsi", "xmm0"),
    (0x7544d2a, "f2440f10357dffd103", "rsi", "xmm14"),
)
BUCKET_CONTOUR_LOADS = (
    (0x739f42a, "488d05db350104", "r15"),
    (0x7544ac9, "488d053cdfe603", "rsi"),
    (0x7544dce, "488d0537dce603", "rsi"),
)
STOCK_BUCKET_CONTOUR = 0xb3b2a0c
STOCK_BUCKET_WIDTH = 0xb264cb0
EC950_GEOMETRY_PROC = 0x208


X96 = "volvo-ec950el"
MODELS = {
    X96: ("v0950", MARKER),
    fw30x.ID: ("fw30x", "!GWS_FELLWARD_30"),
    fw30x.LARGE: ("fw46x", "!GWS_FELLWARD_46"),
}


def tag_excavator(model, mod_id=X96):
    return mark_model(model, MODELS[mod_id][1])


def ron_number(number):
    return repr(float(number))


def ron_vector(vector):
    return "(" + ", ".join(map(ron_number, vector)) + ")"


def ron_named(values, formatter):
    return "{" + ", ".join(f"{json.dumps(name)}: {formatter(values[name])}" for name in sorted(values)) + "}"


def rig_ron(rig, mod_id=None):
    """Encode the authored rig in the native RigManifest asset schema."""
    undercarriage, = rig["collision_proxies"]
    extents = ron_vector(undercarriage["half_extents"])
    centre = ron_vector(undercarriage["center"])
    lines = [
        "(", f"  id: {json.dumps(rig['id'])},", f'  asset: "models/{MODELS[mod_id or rig["id"]][0]}.glb",',
        "  source_scale_metres: 1.0,", f"  required_nodes: {json.dumps(REQUIRED_NODES)},",
        "  optional_nodes: [],", "  node_aliases: {},",
    ]
    for field in ("pivots", "linkage_measurements", "attachment_points", "cameras"):
        formatter = ron_number if field == "linkage_measurements" else ron_vector
        lines.append(f"  {field}: {ron_named(rig[field], formatter)},")
    lines.extend(("  material_overrides: {},",
                  f'  collision_proxies: [(name: "undercarriage", center: {centre}, half_extents: {extents})],',
                  ")", ""))
    return "\n".join(lines).encode("utf-8")


def float_store(offset, value, target="rbp"):
    immediate, = unpack("<I", pack("<f", value))
    return f"mov dword ptr [{target}+{offset:#x}],{immediate:#x}"


def load_pair(register, first, second):
    immediate, = unpack("<Q", pack("<2f", first, second))
    return f"mov r10,{immediate:#x}\nmovq {register},r10"


def hook(thunk, patch, rel, site, original, code):
    branch = thunk(code, hook_inside=site)
    patch(site, original, rel(b"\xe9", site, branch).ljust(len(original), b"\x90"))
    return branch


def model_key(root, height):
    return f"""
        mov r10,{root}
        mov r11,{height}
        cmp r11,8
        ja resume
    leftmost:
        test r10,r10
        jz resume
        test r11,r11
        jz leaf
        mov r10,[r10+0x170]
        dec r11
        jmp leftmost
    leaf:
        cmp word ptr [r10+0x16a],0
        je resume
        cmp qword ptr [r10+0x18],16
        jne resume
        mov r10,[r10+0x10]
        test r10,r10
        jz resume
    """


def marker_check(marker, miss):
    first, second = unpack("<QQ", marker.encode("ascii"))
    return f"""
        mov r11,{first:#x}
        cmp [r10],r11
        jne {miss}
        mov r11,{second:#x}
        cmp [r10+8],r11
        jne {miss}
    """


def select_model(root, height, stock, *, marker=MARKER):
    return model_key(root, height) + marker_check(marker, stock)


def model_routes(root, height, rigs, emit):
    # The constructor owns a Name tree before the numbered record exists.
    code = model_key(root, height)
    for i, (key, rig) in enumerate(rigs.items()):
        code += marker_check(MODELS[key][1], f"next_model_{i}")
        code += f"{emit(rig)}\njmp resume\nnext_model_{i}:\n"
    return code


def machine_routes(record, rigs, emit, *, fallback="stock", length="rax"):
    """Validate runtime-spawn-N once, then select the exact 14-byte suffix."""
    # All three EX-76 packages have equally long slugs. Validate the entire
    # identifier including its decimal component, with the usual 20 digit cap.
    prefix = b"runtime-spawn-"
    def compare14(pointer, value, miss):
        a, b, c, d = unpack("<IIIH", value)
        return f"""
            cmp dword ptr [{pointer}],{a:#x}
            jne {miss}
            cmp dword ptr [{pointer}+4],{b:#x}
            jne {miss}
            cmp dword ptr [{pointer}+8],{c:#x}
            jne {miss}
            cmp word ptr [{pointer}+12],{d:#x}
            jne {miss}
        """
    code = f"""
        mov {length},[{record}+0x10]
        cmp {length},29
        jb {fallback}
        cmp {length},48
        ja {fallback}
        mov r10,[{record}+8]
        test r10,r10
        jz {fallback}
        {compare14("r10", prefix, fallback)}
        lea r11,[r10+{length}-14]
        add r10,14
    digits:
        cmp byte ptr [r10],48
        jb {fallback}
        cmp byte ptr [r10],57
        ja {fallback}
        inc r10
        cmp r10,r11
        jb digits
    """
    for i,(key,rig) in enumerate(rigs.items()):
        code += compare14("r11", b"-" + key.encode("ascii"), f"next_rig_{i}")
        code += f"{emit(key, rig)}\njmp selected_rig\nnext_rig_{i}:\n"
    return code + f"jmp {fallback}\nselected_rig:\n"


def ram_stores(rig):
    spacing = rig["lift_ram_half_spacing_m"]
    cylinders = rig.get("hydraulics", {})
    # Name the sides in the native descriptor's coordinate order. On the donor
    # cab, positive X points left when viewed forwards from the seat.
    if "lift_left" in cylinders and "lift_right" in cylinders:
        left, right = sorted((cylinders["lift_left"], cylinders["lift_right"]),
                             key=lambda cylinder: cylinder["base"][0])
        cylinders = {**cylinders, "lift_left": left, "lift_right": right}
    stores = []
    for index, (name, offset) in enumerate(RAMS.items()):
        cylinder = cylinders.get(name)
        if cylinder:
            if rig["id"] == fw30x.LARGE:
                # Direct meshes supply both halves. Keep a positive procedural radius.
                stores.append(float_store(offset + 28, .00001))
            endpoints = cylinder["base"] + cylinder["rod"]
            stores.extend(float_store(offset + axis * 4, value) for axis, value in enumerate(endpoints))
        elif index < 2:
            x = (-spacing, spacing)[index]
            stores.extend((float_store(offset, x), float_store(offset + 12, x)))
    # The next constructor call passes this pin triple to the native four-bar
    # solver that drives the h1/h2 linkage meshes and the bucket rod joint.
    if links := rig.get("bucket_linkage"):
        for index, name in enumerate(BUCKET_LINK_PINS):
            stores.extend(float_store(0x370 + index * 12 + axis * 4, value)
                          for axis, value in enumerate(links[name]))
    return "\n".join(stores)


def install_rams(base, thunk, patch, rel, rigs, with_ec530el, ec530_half_spacing):
    code = model_routes('[rbp+0x750]', '[rbp+0x758]', rigs, ram_stores)
    if with_ec530el:
        code += marker_check(EC530_MARKER, "resume")
        code += "\n".join(float_store(offset, direction * ec530_half_spacing)
                          for direction, start in ((-1, 0x850), (1, 0x880))
                          for offset in (start, start + 12))
    return hook(thunk, patch, rel, DESCRIPTORS, STOCK, f"""
        {code}
    resume:
        lea rax,[rbp+0x840]
        jmp {base + DESCRIPTORS + len(STOCK):#x}
    """)


def install_render_pivots(base, thunk, patch, rel, rigs):
    def pivot_values(rig):
        return (rig["pivots"][name] for name in ("upper", "boom", "stick", "tool"))

    def constructor(rig):
        upper, boom, stick, tool = pivot_values(rig)
        return f"""
        {load_pair('xmm9', *stick[:2])}
        {load_pair('xmm10', *boom[:2])}
        {load_pair('xmm6', *tool[:2])}
        {load_pair('xmm8', *upper[1:])}
        {load_pair('xmm13', *boom[1:])}
        xorps xmm14,xmm14
        {load_pair('xmm12', boom[2], 0)}
        {load_pair('xmm7', tool[2], 0)}
        {load_pair('xmm11', stick[2], 0)}
        jmp {base + 0x47940ed:#x}
        """

    def live(key, rig):
        upper, boom, stick, tool = pivot_values(rig)
        return f"""
        {load_pair('xmm0', *tool[1:])}
        movaps [rsp+0x80],xmm0
        {load_pair('xmm0', *stick[1:])}
        movaps [rsp+0x90],xmm0
        {load_pair('xmm14', *tool[:2])}
        {load_pair('xmm0', *stick[:2])}
        movaps [rsp+0xa0],xmm0
        {load_pair('xmm0', *boom[1:])}
        movaps [rsp+0xb0],xmm0
        {load_pair('xmm12', *boom[:2])}
        {load_pair('xmm15', upper[1], 0)}
        {float_store(0x4c, boom[2], 'rsp')}
        {load_pair('xmm6', tool[2], 0)}
        {load_pair('xmm0', stick[2], 0)}
        jmp {base + 0x47922e9:#x}
        """

    site = 0x4793e34
    build = hook(thunk, patch, rel, site, bytes.fromhex("f2440f100d63937005"), f"""
        {model_routes('[rbp+0x210]', '[rbp+0x410]', rigs, constructor)}
    resume:
        movsd xmm9,[{base + 0x9e9d1a0:#x}]
        jmp {base + site + 9:#x}
    """)
    site = 0x4791f6d
    active = hook(thunk, patch, rel, site, bytes.fromhex("f20f10051b377005"), f"""
        {machine_routes("rdi", rigs, live)}
    stock:
        movsd xmm0,[{base + 0x9e95690:#x}]
        jmp {base + site + 8:#x}
    """)
    return {"ec950el-render-pivots": build, "ec950el-machine-pivots": active}


def wheel_stores(rig):
    wheels = rig.get("wheel_centres", {})
    radii = rig.get("wheel_radii_m", {})
    stores = []
    for name, position in wheels.items():
        offset = 0x390 + int(name.removeprefix("ex-76_wheel_")) * 0x20
        stores.extend(float_store(offset + axis * 4, value) for axis, value in enumerate(position))
        if name in radii:
            stores.append(float_store(offset + 12, radii[name]))
    return "\n".join(stores)


def install_wheels(base, thunk, patch, rel, rigs):
    site = 0x47fd405
    original = bytes.fromhex("4883bd600a000000")
    return hook(thunk, patch, rel, site, original, f"""
        {model_routes('[rbp+0xa50]', '[rbp+0x9e0]', rigs, wheel_stores)}
    resume:
        cmp qword ptr [rbp+0xa60],0
        jmp {base + site + len(original):#x}
    """)


def install_sweeps(base, thunk, patch, rel, rigs):
    result = {}
    for site, signature, record, stock_register, target, resume in PIVOT_SWEEPS:
        original = bytes.fromhex(signature)
        def stores(key, rig):
            pivots = (rig["pivots"][name] for name in ("tool", "stick", "boom", "upper"))
            return "\n".join(float_store(index * 12 + axis * 4, value, target)
                              for index, pivot in enumerate(pivots) for axis, value in enumerate(pivot))
        result[f"ec950el-collision-pivots-{site:x}"] = hook(thunk, patch, rel, site, original, f"""
            {machine_routes(record, rigs, stores)}
            jmp {base + resume:#x}
        stock:
            mov {stock_register},0x3f0ca3e800000000
            {f'lea rax,[{target}]' if target.startswith('rsp') else ''}
            jmp {base + site + len(original):#x}
        """)
    return result


def install_bucket_width(base, thunk, patch, rel, rigs):
    result = {}
    for site, signature, record, register in BUCKET_WIDTH_LOADS:
        original = bytes.fromhex(signature)
        result[f"ec950el-bucket-width-{site:x}"] = hook(thunk, patch, rel, site, original, f"""
            {machine_routes(record, rigs, lambda k,r: load_pair(register, r["linkage_measurements"]["bucket_width_m"], 1))}
            jmp resume
        stock:
            movsd {register},[{base + STOCK_BUCKET_WIDTH:#x}]
        resume:
            jmp {base + site + len(original):#x}
        """)
    return result


def install_bucket_contour(base, thunk, patch, rel, rigs):
    # Native readers expect bind XYZ points and extrude to the active width.
    data = []
    def load(key, rig):
        label = "contour_" + MODELS[key][0]
        contour = rig["bucket_linkage"]["collision_contour"]
        packed = b"".join(pack("<3f", *point) for point in contour)
        data.append(label + ": .byte " + ",".join(map(str, packed)))
        return f"lea rax,[rip+{label}]"
    result = {}
    for site, signature, record in BUCKET_CONTOUR_LOADS:
        original = bytes.fromhex(signature)
        data.clear()
        result[f"ec950el-bucket-contour-{site:x}"] = hook(thunk, patch, rel, site, original, f"""
            {machine_routes(record, rigs, load)}
            jmp resume
        stock:
            lea rax,[{base + STOCK_BUCKET_CONTOUR:#x}]
        resume:
            jmp {base + site + len(original):#x}
            {chr(10).join(data)}
        """)
    return result


def contact_rig(linkage, pivots, width):
    tooth = linkage["teeth_contact"]
    values = [*tooth, *pivots["tool"], *pivots["stick"], *pivots["boom"]]
    # The EX-76 has four native tooth probes, a floor, sixteen curved
    # segments and a lip. Store their bind points in order from tip to lip.
    contour = linkage.get("collision_contour", ())
    teeth = linkage.get("cutting_teeth", ())
    if len(contour) == 25 and len(teeth) == 5:
        span = teeth[-1][0] - teeth[0][0]
        values += [span, *[x for i in [19, *range(17, -1, -1), 21] for x in contour[i]], width]
    else:
        values.append(0.)
    return ",".join(map(str, pack(f"<{len(values)}d", *values)))


def install_bucket_geometry(base, state, thunk, patch, rel, rigs):
    """Align each native bucket sample before the game constructs its snapshots."""
    # The Win64 home slot for RDX is free throughout 0x784e570. Save the
    # actual record here because hydraulic prediction uses trial poses and
    # the active machine record can still contain the previous tick.
    site = 0x784e5cc
    original = bytes.fromhex("4889ce80ba0a06000000")
    save = hook(thunk, patch, rel, site, original, f"""
        mov [rbp+0x2c8],rdx
        mov rsi,rcx
        cmp byte ptr [rdx+0x60a],0
        jmp {base + site + len(original):#x}
    """)
    # All valid results pass through this common return. The original
    # function still owns its stack frame and outgoing argument space.
    # Ask the same native body transform used by the presented attachment
    # for its quaternion and translation. A track lifted off the ground
    # changes both, even when the saved pitch and roll are zero.
    site = 0x784f193
    original = bytes.fromhex("4889f00f28b500020000")
    data = []
    def point_to_rig(key, rig):
        label = "geometry_" + MODELS[key][0]
        profile = contact_rig(rig["bucket_linkage"], rig["pivots"],
                              rig["linkage_measurements"].get("bucket_inside_width_m", 0.))
        data.append(label + ": .byte " + profile)
        # Above the shadow space and the 28-byte body transform.
        return f"lea rdx,[rip+{label}]"

    code = f"""
        mov r8,[rbp+0x2c8]
        cmp byte ptr [r8+0x616],25
        jne stock
        {machine_routes("r8", rigs, point_to_rig)}
        lea rax,[rip+geometry_proc]
        mov rax,[rax]
        test rax,rax
        jz stock
        mov [rsp+0x40],rdx
        lea rcx,[rsp+0x20]
        mov rdx,r8
        call {base + 0x784d450:#x}
        mov rcx,rsi
        mov rdx,[rsp+0x40]
        mov r8,[rbp+0x2c8]
        lea r9,[rsp+0x20]
        lea rax,[rip+geometry_proc_call]
        call qword ptr [rax]
    stock:
        mov rax,rsi
        movaps xmm6,[rbp+0x200]
        jmp {base + site + len(original):#x}
        {chr(10).join(data)}
    """
    apply = thunk(code, refs={"geometry_proc": state + EC950_GEOMETRY_PROC,
                              "geometry_proc_call": state + EC950_GEOMETRY_PROC}, hook_inside=site)
    patch(site, original, rel(b"\xe9", site, apply).ljust(len(original), b"\x90"))
    return {"ec950el-bucket-pose": save, "ec950el-bucket-geometry": apply}


def install_bucket_travel(base, thunk, patch, rel, rigs):
    # The motion tick clamps the interpolated bucket command here, before
    # committing it to world state and copying it to the current machine.
    # RAX still owns the stock limit table, so use RCX for the slug length.
    site = 0x753bbda
    original = bytes.fromhex("f3440f107840f30f107044410f2ef7")
    def stops(key, rig):
        curl, dump = rig["bucket_linkage"]["travel_rad"]
        return load_pair("xmm15", curl, 0) + "\n" + load_pair("xmm6", dump, 0)

    sweep = hook(thunk, patch, rel, site, original, f"""
        mov rcx,[rbp+0x2bd8]
        cmp rcx,[rdi+0x2e58]
        jae stock
        imul rdx,rcx,0x620
        mov rcx,[rdi+0x2e50]
        test rcx,rcx
        jz stock
        add rdx,rcx
        cmp byte ptr [rdx+0x616],25
        jne stock
        {machine_routes("rdx", rigs, stops, length="rcx")}
        jmp resume
    stock:
        movss xmm15,[rax+0x40]
        movss xmm6,[rax+0x44]
    resume:
        ucomiss xmm6,xmm15
        jmp {base + site + len(original):#x}
    """)
    # The primary joint loop integrates boom, stick and bucket in that order.
    # Apply the authored stop before downstream contact queries read its state.
    site = 0x7465040
    original = bytes.fromhex("904983c60c")
    def clamp(key, rig):
        curl, dump = rig["bucket_linkage"]["travel_rad"]
        return f"""
            movss xmm0,[r8+0x6830]
            {load_pair("xmm1", curl, 0)}
            ucomiss xmm0,xmm1
            jp stock
            jb limit
            {load_pair("xmm1", dump, 0)}
            ucomiss xmm0,xmm1
            jbe stock
        """

    active = hook(thunk, patch, rel, site, original, f"""
        cmp r14d,0x6830
        jne stock
        mov r8,[rbp+0x7d88]
        mov rcx,[r8+0x3178]
        cmp rcx,[r8+0x2e58]
        jae stock
        imul rdx,rcx,0x620
        mov rcx,[r8+0x2e50]
        test rcx,rcx
        jz stock
        add rdx,rcx
        cmp byte ptr [rdx+0x616],25
        jne stock
        {machine_routes("rdx", rigs, clamp)}
    limit:
        movss [r8+0x6830],xmm1
        mov dword ptr [r8+0x6834],0
    stock:
        add r14,0xc
        jmp {base + site + len(original):#x}
    """)
    return {"ec950el-bucket-travel": sweep, "ec950el-active-bucket-travel": active}


def install_slew_motor(base, thunk, patch, rel, motor, match_numbered, *, jd50g=False):
    # One shared call site. Route only exact numbered purchases, even in a mixed fleet.
    # The temporary profile in R8 belongs to this invocation of the native solver.
    site = 0x7465881
    original = bytes.fromhex("488b8d887a0000")
    routes = []
    if jd50g:
        # The 50G has a separate slew circuit. Keep the game's acceleration,
        # braking and contact solver, with a continuous turntable.
        routes.append((13, b"-johndeere50g", 9.0, 0.65, 0.45))
    if motor is not None:
        for key, rig in motor.items():
            spec = rig.get("slew", EC950_SLEW_DEFAULTS)
            routes.append((25, b"-" + key.encode("ascii"), spec["max_rpm"],
                           spec["acceleration_seconds"], spec["brake_seconds"]))
    checks = []
    for i, (kind, suffix, rpm, ramp, brake) in enumerate(routes):
        speed = rpm * tau / 60
        checks.append(f"""
            cmp byte ptr [rdx+0x616],{kind}
            jne next_{i}
            {match_numbered('rdx', 8, 0x10, b"runtime-spawn-", suffix, f"digits_{i}", f"next_{i}")}
            {float_store(8, speed, "r8")}
            {float_store(12, speed, "r8")}
            {float_store(16, ramp, "r8")}
            {float_store(20, brake, "r8")}
            jmp swing
        next_{i}:
        """)
    return hook(thunk, patch, rel, site, original, f"""
        mov rcx,[rbp+0x7d88]
        mov rdx,[rcx+0x3178]
        cmp rdx,[rcx+0x2e58]
        jae stock
        imul rdx,rdx,0x620
        add rdx,[rcx+0x2e50]
        {"".join(checks)}
        jmp stock
    swing:
        mov dword ptr [r8],0xff800000
        mov dword ptr [r8+4],0x7f800000
        mov byte ptr [r8+0x1c],1
        test dword ptr [rsp+0x20],0x7fffffff
        jnz stock
        mov dword ptr [rsp+0x20],0x3f800000
    stock:
        mov rcx,[rbp+0x7a88]
        jmp {base + site + len(original):#x}
    """)


def install_fleet(base, thunk, patch, rel, *, rigs, with_ec530el=False, ec530_half_spacing=HALF_SPACING,
                  match_numbered, excavator_state=None, jd50g=False):
    """Bind a single set of shared EX-76 sites for all installed rig variants."""
    from ec950_bucket_ram import install as fit_bucket_ram
    from ec950_bucket_frame import install as fit_bucket_frame
    from ec950_payload_width import install as fit_payload_width, install_contents
    from ec950_heap import install as fit_heap

    if not rigs or any(key not in MODELS or key != rig["id"] for key, rig in rigs.items()):
        raise ValueError("The active excavator packages and rig IDs must match.")
    # Keep a stable order when multiple package selections are equivalent.
    rigs = {key: rigs[key] for key in MODELS if key in rigs}
    args = base, thunk, patch, rel
    result = {"ec950el-hydraulic-ram-mounts": install_rams(*args, rigs, with_ec530el, ec530_half_spacing)}
    fellwards = {key: rig for key, rig in rigs.items() if key != X96}
    if fellwards:
        from fw_lines import install_exhaust
        result.update(install_exhaust(*args, fellwards, jd50g=jd50g, match_numbered=match_numbered))
    result.update(install_render_pivots(*args, rigs))
    if any(r.get("wheel_centres") for r in rigs.values()):
        result["ec950el-track-wheel-centres"] = install_wheels(*args, rigs)
    result["ec950el-slew-motor"] = install_slew_motor(*args, rigs, match_numbered, jd50g=jd50g)
    result.update(install_sweeps(*args, rigs))
    result.update(install_bucket_width(*args, rigs))
    linked = {key: rig for key, rig in rigs.items() if rig.get("bucket_linkage")}
    if linked:
        result["ec950el-soil-surface"] = fit_heap(*args, linked)
        result.update(install_contents(*args, linked))
        result["ec950el-payload-width"] = fit_payload_width(*args, linked)
        result["ec950el-bucket-frame"] = fit_bucket_frame(*args, linked)
        result["ec950el-bucket-ram"] = fit_bucket_ram(*args, linked)
        travel = {key: r for key, r in linked.items() if r["bucket_linkage"].get("travel_rad")}
        if travel:
            result.update(install_bucket_travel(*args, travel))
        contours = {key: r for key, r in linked.items() if r["bucket_linkage"].get("collision_contour")}
        if contours:
            result.update(install_bucket_contour(*args, contours))
        if excavator_state is not None:
            result.update(install_bucket_geometry(base, excavator_state, thunk, patch, rel, linked))
    return result
