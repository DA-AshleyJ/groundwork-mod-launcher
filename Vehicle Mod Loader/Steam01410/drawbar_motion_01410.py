"""Play the authored drawbar curve in the Steam 0.1.4.10 native trailer renderer."""

from json import loads
from math import isfinite
from struct import pack, unpack_from

from man_drag_geometry import sample_bind_pose_assembly
from man_drag_hooklift import RENDER_STEPS, native_track_tables
from man_drawbar_01410 import DRAWBAR_PREFIX, matching

PLATFORM_TABLE = 0xA249668
PLATFORM_ENTRY = PLATFORM_TABLE + 4
PLATFORM_STOCK = 0x3AE1967
PREPARE_MOVING_PART = 0x3AE14A9
PREPARE_STOCK = bytes.fromhex("4983c1ed4983f9050f8732040000")
SAMPLE_SITE = 0x3AE16DC
SAMPLE_STOCK = bytes.fromhex("488d0d957f7606")
COMPOSE_BIND_POSE = 0x3AE20A4
COMPOSE_STOCK = bytes.fromhex("f20f105814f30f106810")
PHASE_OFFSET = 0x1E4
DRAWBAR_IDS = (b"man-hooklift-drag-0", b"runtime-platform-trailer-3")


def checked_track(track, drawbar_model):
    prefix = track["name_prefix"].encode("ascii")
    count = len(track["part_names"])
    if len(prefix) != 22 or count != 8:
        raise ValueError("Unexpected drawbar arm track names")
    poses = track["samples"]
    if (len(poses) != RENDER_STEPS + 1
            or any(row["phase"] != i / RENDER_STEPS or len(row["parts"]) != count
                   for i, row in enumerate(poses))):
        raise ValueError("Unexpected drawbar hydraulic phase grid")
    if any(len(part["translation"]) != 3 or len(part["rotation"]) != 4
           or not all(isfinite(v) for v in (*part["translation"], *part["rotation"]))
           or abs(sum(v*v for v in part["rotation"]) - 1) > 1e-4
           for row in poses for part in row["parts"]):
        raise ValueError("Invalid drawbar hydraulic transform")
    json_size = unpack_from("<I", drawbar_model, 12)[0]
    document = loads(drawbar_model[20:20 + json_size])
    roots = document["scenes"][document.get("scene", 0)]["nodes"]
    moving_nodes = [node for idx in roots if (node := document["nodes"][idx])["name"].startswith(
        prefix.decode("ascii"))]
    expected = {prefix.decode("ascii") + f"{i:02}" for i in range(count)}
    if (len(moving_nodes) != count or {node["name"] for node in moving_nodes} != expected
            or any("mesh" not in node or any(field in node for field in ("rotation", "translation", "matrix"))
                   for node in moving_nodes)):
        raise ValueError("The installed drawbar GLB does not expose the calibrated linkage meshes")
    render_table, _ = native_track_tables(track)
    return prefix, count, render_table


def install(image, track, embed, thunk, patch, rel, compare):
    prefix, count, data = track
    base = image.OPTIONAL_HEADER.ImageBase
    for address, expected in ((PREPARE_MOVING_PART, PREPARE_STOCK), (COMPOSE_BIND_POSE, COMPOSE_STOCK)):
        found = image.get_data(address, len(expected))
        if found != expected:
            raise ValueError(f"Unexpected native drawbar pose renderer at {address:#x}: {found.hex()}")
    table = embed(data)

    def gates(fallback):
        return f"""
            cmp byte ptr [rsi+0x230], 1
            jne {fallback}
            {matching(compare, 'rsi', 0x48, 0x50, 'rax', (*DRAWBAR_IDS, DRAWBAR_PREFIX),
                      'match_node', fallback, 'drawbar_model_id')}
            match_node:
            mov rax, qword ptr [rsp+0x60]
            test rax, rax
            jz {fallback}
            {compare('rax', prefix, fallback)}
            cmp byte ptr [rax+22], '0'
            jne {fallback}
            movzx eax, byte ptr [rax+23]
            sub eax, '0'
            cmp eax, {count-1}
            ja {fallback}
        """

    platform = thunk(f"""
        cmp r9, {len(prefix)+2}
        jne platform_stock
        {gates("platform_stock")}
        jmp {base+PREPARE_MOVING_PART}
        platform_stock:
        jmp {base+PLATFORM_STOCK}
    """, hook_inside=PLATFORM_STOCK)
    patch(PLATFORM_ENTRY, pack("<i", PLATFORM_STOCK - PLATFORM_TABLE),
          pack("<i", platform - PLATFORM_TABLE))

    sampler = sample_bind_pose_assembly(steps=RENDER_STEPS, compose_bind_pose=base+COMPOSE_BIND_POSE)
    native_cases = SAMPLE_SITE + len(SAMPLE_STOCK) + unpack_from("<i", SAMPLE_STOCK, 3)[0]
    sample = thunk(f"""
        cmp r9, 5
        jne stock_dispatch
        {gates("stock_dispatch")}
        mov ecx, eax
        movss xmm3, dword ptr [rsi+{PHASE_OFFSET}]
        {sampler}
        stock_dispatch:
        lea rcx, [rip+stock_nodes]
        jmp {base+SAMPLE_SITE+len(SAMPLE_STOCK)}
        phase_end: .float 1.0
        phase_scale: .float {RENDER_STEPS}.0
    """, hook_inside=SAMPLE_SITE, refs={"stock_nodes": native_cases, "table": table})
    patch(SAMPLE_SITE, SAMPLE_STOCK, rel(b"\xe9", SAMPLE_SITE, sample).ljust(len(SAMPLE_STOCK), b"\x90"))
    return {"drawbar-platform-dispatch": platform, "drawbar-motion-sampler": sample, "drawbar-motion": table}
