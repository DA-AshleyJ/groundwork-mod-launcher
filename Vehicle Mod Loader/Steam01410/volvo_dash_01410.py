"""Feed the Volvo's tagged cab textures from the checked Steam 0.1.4.10 HUD."""
from pathlib import Path
from struct import pack
from zipfile import ZipFile

from volvo_dash_draw import (
    BYTE_COUNT, BYTES_PER_ROW, DASH_TAG, FIELDS, HEIGHT, RESOURCE_READ,
    TAG, WIDTH, dash_panel, make_stub, probe_stub, schedule, tablet_panel,
)


ART = Path(__file__).with_name("volvo-dash-art.zip")
PREPARE = 0x1CCDEC0
PREPARE_SITES = ((0x1E2996A, 0x8D0), (0x1E2A30F, 0x850))
SCHEDULER_SITE = 0x3FAFA3E
HUD_STORES = (
    (0x40036D1, "660f7e8590010000", (("660f7e05", 0),)),
    (0x40029B7, "f3450f1088b4050000", (("f3440f110d", 4),)),
    (0x4BB73DE, "f30f10b0e8050000", (("f30f1135", 8), ("f30f1105", 12))),
)
SNAPSHOT_OFFSET = 0x180
SCANIA_OFFSET = 0x80  # Each texture registration uses bytes 0..107.
DASH_OFFSET = 0x100
CANVAS_OFFSET = 0x200
UNWIND_UPLOAD = bytes.fromhex("0107020007011300")
UNWIND_SCHEDULER = bytes.fromhex("0104010004620000")


def initial_state():
    state = bytearray(CANVAS_OFFSET + BYTE_COUNT)
    state[:8] = b"VOLVOLCD"
    state[SCANIA_OFFSET:SCANIA_OFFSET + 8] = b"SCANIALD"
    state[DASH_OFFSET:DASH_OFFSET + 8] = b"VOLVODSH"
    # Probe state begins with an 8-byte tag. HUD floats live in the gap
    # after the two trace blocks and before the image canvas.
    for start in (0, SCANIA_OFFSET, DASH_OFFSET):
        state[start + 80:start + 108] = pack("<7I", 0, 0xffffffff, 0, 0,
                                             0xffffffff, 0xffffffff, 0xffffffff)
    state[SNAPSHOT_OFFSET:SNAPSHOT_OFFSET + 16] = pack("<4f", *([float("nan")] * 4))
    return state


def install(base, state, embed, patch, add_unwind, art=ART, *, shared_display=False, scania=False):
    """Install separate texture uploads. All entry RVAs are validated at the call sites."""
    def jump(op, site, target):
        return op + pack("<i", target - site - 5)

    def emit(factory):
        address = embed(b"")
        result = embed(factory(base + address))
        if result != address:
            raise ValueError("Dunfell display code alignment changed")
        return address

    def call(site, original, target):
        patch(site, jump(b"\xe8", site, original), jump(b"\xe8", site, target))

    with ZipFile(art) as archive:
        def pixels(name, count):
            data = archive.read(name + ".rgba")
            if len(data) != count:
                raise ValueError("Unexpected Dunfell readout artwork size")
            return data

        dash = DASH_TAG + pixels("dashboard-background", BYTE_COUNT)[len(DASH_TAG):]
        tablet = TAG + pixels("tablet-background", BYTE_COUNT)[len(TAG):]
        tiles = {(w, h): pixels(f"digits-{w}x{h}", w * h * 4 * 11)
                 for w, h in sorted({tuple(field["tile"]) for field in FIELDS.values()})}
    snapshot = state + SNAPSHOT_OFFSET
    for site, before, stores in HUD_STORES:
        native = bytes.fromhex(before)
        def mirror(origin):
            machine = bytearray(native)
            for opcode, offset in stores:
                machine.extend(bytes.fromhex(opcode))
                machine.extend(pack("<i", base + snapshot + offset - origin - len(machine) - 4))
            machine.extend(jump(b"\xe9", origin - base + len(machine), site + len(native)))
            return machine
        hook = emit(mirror)
        add_unwind(hook, embed(b"", 1), hook_inside=site)
        patch(site, native, jump(b"\xe9", site, hook).ljust(len(native), b"\x90"))

    prepare_hooks = []
    for i, (site, image_slot) in enumerate(PREPARE_SITES, 1):
        hook = emit(lambda address: probe_stub(address, base + state, base + PREPARE, image_slot,
                                             i, secondary_tag=DASH_TAG, secondary_offset=DASH_OFFSET))
        if scania:
            from scania_speed_display import TAG as SCANIA_TAG

            following = base + hook
            hook = emit(lambda address: probe_stub(address, base + state + SCANIA_OFFSET, following,
                                                   image_slot, i, primary_tag=SCANIA_TAG))
        prepare_hooks.append(hook)
        if not shared_display:
            call(site, PREPARE, hook)

    descriptor = embed(pack("<Q4I3I", 0, 1, BYTES_PER_ROW, 1, HEIGHT, WIDTH, HEIGHT, 1))
    dash_art, tablet_art = base + embed(dash), base + embed(tablet)
    glyphs = {size: base + embed(tiles[size]) for size in tiles}
    canvas = base + state + CANVAS_OFFSET
    panels = ((DASH_OFFSET, dash_panel(base, canvas, dash_art, glyphs)),
              (0, tablet_panel(base, canvas, tablet_art, glyphs[32, 52], glyphs[13, 22])))
    if scania:
        panels += ((SCANIA_OFFSET, panels[0][1]),)
    upload_rvas = []
    for offset, panel in panels:
        address = emit(lambda source: make_stub(source, base, base + state + offset, base + snapshot,
                                               base + descriptor, base + descriptor + 24, panel, canvas))
        end = embed(b"", 1)
        add_unwind(address, end, UNWIND_UPLOAD)
        upload_rvas.append(address)
    witness = {"telemetry_state": state, "dashboard_upload": upload_rvas[0],
               "tablet_upload": upload_rvas[1]}
    if scania:
        witness["scania_speed_upload"] = upload_rvas[2]
    if shared_display:
        witness["prepare_hooks"] = prepare_hooks
    else:
        scheduler = emit(lambda address: schedule(address, base, *(base + rva for rva in upload_rvas)))
        add_unwind(scheduler, embed(b"", 1), UNWIND_SCHEDULER)
        call(SCHEDULER_SITE, RESOURCE_READ, scheduler)
        witness["display_scheduler"] = scheduler
    return witness
