"""Build the 0.1.4.10 model-routing probe for the copied Playthrough."""
import fw30x
import argparse
import json
from pathlib import Path
from struct import iter_unpack, pack, pack_into, unpack_from
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import pefile
from keystone import KS_ARCH_X86, KS_MODE_64, Ks

from authored_bodies import body_model, mounted_fit
import legacy_dock
import preserve_mod_hitches
import preserve_mod_restraints as restraints
from runtime.steam_01410_layout import GAME_SHA256, isolate_profile
from uk_tipper_dealer_01410 import CARGO_BODIES, MAN_DRAWBAR, MAN_FLATBED, MAN_TIPPER, UK

MODEL_RESOLVER = 0x4ab6890
RESOLVER_STOCK = bytes.fromhex('4157415641554154')
MACHINE_CONTEXT = bytes.fromhex('488b82582e00004939c00f836d020000488b82502e00004d69c020060000')
MACHINE_POINTER = 0x2e50
MACHINE_COUNT = 0x2e58
STRIDE = 0x620
STOCK_ENQUEUE = 0x4489900
TRAILER_QUEUES = ((0x3b2187f, 'rsi', 0), (0x43283d5, 'rdi', -0x238))
TAG_SITE, TAG_STOCK = 0x4489936, bytes.fromhex('44888d6d010000410fb6d9')
TRAILER_PATH, TRAILER_STOCK = 0x4489bb0, bytes.fromhex('488d0509b2da054d8b0404')
MOUNTED_DECK, DECK_STOCK = 0x3ae18e9, bytes.fromhex('4c8b442438440f288c24a00000000f28b42480000000')
INDEX_SITES = (0x5945d65, 0x5945e5b, 0x64d1b50, 0x64d1dcc, 0x64d3588)
INDEX_NATIVE = 0x64d2fb0
DECODE_SITE = 0x3154d62
DECODE_NATIVE = 0x64d34f0
MEMCPY = 0x9474850
EC530EL_MODEL = b"models/v0530.glb"
EC530EL_CARD = b"ui/store-cards/gwm04.png"
EC950EL_MODEL = b"models/v0950.glb"
EC950EL_CARD = b"ui/store-cards/gwm08.png"
CRANE_MODEL = b"models/lcran.glb"
CRANE_CARD = b"ui/store-cards/gwm09.png"
JD50G_MODEL = b"models/jd50g.glb"
JD50G_CARD = b"ui/store-cards/gwm11.png"
EWR_MODEL = b"models/ew130.glb"
EWR_CARD = b"ui/store-cards/gwm17.png"
Q52_MODEL = b"models/dunq520.glb"
Q52_CARD = b"ui/store-cards/gwm18.png"
MACHINES = (
    (b"runtime-spawn-0-man8", 9, b"models/manhl.glb", b"models/dt-88.glb"),
    (b"runtime-spawn-14-volvo-l120h", 15, b"models/l120h.glb", b"models/wl-19.glb"),
    (b"runtime-spawn-0-scania-xt-6x4", 18, b"models/sg500.glb", b"models/tt-64.glb"),
    (b"runtime-spawn-0-volvo-ec530el", 25, EC530EL_MODEL, b"models/ex-76.glb"),
    (b"runtime-spawn-0-volvo-ec950el", 25, EC950EL_MODEL, b"models/ex-76.glb"),
    (b"runtime-spawn-0-liebherr-ltm1050", 20, CRANE_MODEL, b"models/dr-64.glb"),
    (b"runtime-spawn-0-johndeere50g", 13, JD50G_MODEL, b"models/ex-76.glb"),
    (b"runtime-spawn-0-volvo-ewr130e", 0, EWR_MODEL, b"models/ex-25.glb"),
    (b"runtime-spawn-0-dunfell-q52", 29, Q52_MODEL, b"models/cat980c.glb"),
)
TRAILERS = (
    (b"runtime-platform-trailer-3", 1, 0xC1, b"models/man-drawbar-drag.glb", b"models/platform-trailer.glb"),
    (b"runtime-aggregate-tipper-0", 1, 0x81, b"models/aggregate-tipper.glb", b"models/platform-trailer.glb"),
    (b"runtime-low-loader-0", 0, 0xC2, b"models/man-tipper.glb", b"models/low-loader.glb"),
    (b"runtime-low-loader-1", 0, 0xC3, b"models/man-flatbd.glb", b"models/low-loader.glb"),
    *((offer.prefix+b"0",0,0xC4+i,b"models/man-"+short+b".glb",b"models/low-loader.glb")
      for i,(offer,short) in enumerate(zip(CARGO_BODIES,(b"dropsd",b"cagebd",b"bolstr"),strict=True))),
)
from uk_tipper_dealer_01410 import DADA
DADA_CARD = b"ui/store-cards/gwm16.png"
DADA_KEY = b"models/dada-lowloader03.glb"
TRAILERS += ((DADA.prefix+b"0",1,0xC8,DADA_KEY,b"models/platform-trailer.glb"),)
DEALER_CARDS = {
    b"ui/store-cards/gwm00.png": "man-hooklift-dealer.png",
    b"ui/store-cards/gwm01.png": "volvo-l120h-dealer.png",
    b"ui/store-cards/gwm02.png": "uk-aggregate-tipper-dealer.png",
    b"ui/store-cards/gwm05.png": "man-tipper-dealer.png",
    b"ui/store-cards/gwm06.png": "man-flatbed-dealer.png",
    b"ui/store-cards/gwm07.png": "man-drawbar-dealer.png",
    **{b"ui/store-cards/"+body.preview+b".png": "man-"+body.slug.split(b"-")[-1].decode()+"-dealer.png"
       for body in CARGO_BODIES},
}
STOCK_CARD = b"ui/store-cards/wl-19.png"
SCANIA_CARD = b"ui/store-cards/gwm03.png"
FALLBACK_UNWIND = bytes.fromhex('0108040008c006d004e002f0')
DECODE_UNWIND = bytes.fromhex('0104010004c20000')


def check_bytes(image, rva, expected):
    found = image.get_data(rva, len(expected))
    if found != expected:
        raise ValueError(f"Unexpected stock bytes at {rva:#x}: {found.hex()} != {expected.hex()}")


def align(size, alignment):
    return -(-size // alignment) * alignment


def check_glb(data):
    if len(data) < 28 or unpack_from("<4sII", data) != (b'glTF', 2, len(data)):
        raise ValueError("Invalid vehicle GLB")
    size, chunk = unpack_from("<I4s", data, 12)
    if chunk != b'JSON' or size + 20 > len(data):
        raise ValueError("Invalid vehicle GLB metadata")
    if not json.loads(data[20:20 + size]).get("nodes"):
        raise ValueError("Empty vehicle GLB")
    return data


def unpack_model(data):
    if len(data) < 16 or unpack_from("<8sII", data) != (b'VOLVO001', 16, len(data) - 16):
        raise ValueError("Invalid private vehicle asset")
    return check_glb(data[16:])


def read_payloads(mods, uk_pack, previews=None, *, rigged_man=False, scania=None):
    with ZipFile(mods / 'man-hooklift.gwsmod') as man:
        carrier = unpack_model(man.read('assets/man-carrier.pak'))
        drawbar = check_glb(man.read('drawbar/model.glb'))
        both_bodies = unpack_model(man.read('assets/volvo-assets.pak'))
        drawbar_art = man.read('drawbar/dealer.png')
    with ZipFile(mods / 'volvo-l120h.gwsvehicle') as volvo:
        loader = check_glb(volvo.read('model.glb'))
    aggregate = unpack_model(uk_pack.read_bytes())
    return fleet_payloads(carrier, drawbar, both_bodies, loader, aggregate, previews,
                          rigged_man=rigged_man, scania=scania, drawbar_art=drawbar_art)


def fleet_payloads(carrier, drawbar, both_bodies, loader, aggregate, previews, *, rigged_man,
                   scania=None, ec530el=None, ec950el=None, crane=None, jd50g=None, ewr=None, q52=None,
                   drawbar_art=None, loader_art=None):
    from uk_tipper_mask import ensure_soil_mask
    payloads = {
        MACHINES[1][2]: loader,
        TRAILERS[0][3]: drawbar,
        TRAILERS[1][3]: ensure_soil_mask(aggregate) if aggregate else None,
    }
    payloads = {key: data for key, data in payloads.items() if data is not None}
    if ec530el:
        payloads[EC530EL_MODEL] = check_glb(ec530el.model)
        payloads[EC530EL_CARD] = ec530el.thumbnail
    if ec950el:
        payloads[fw30x.model() if fw30x.active() else EC950EL_MODEL] = check_glb(ec950el.model)
        payloads[EC950EL_CARD] = ec950el.thumbnail
    if jd50g:
        payloads[JD50G_MODEL] = check_glb(jd50g.model)
        payloads[JD50G_CARD] = jd50g.thumbnail
    if ewr:
        from ewr_wheels import validate
        validate(ewr)
        payloads[EWR_MODEL] = check_glb(ewr.model)
        payloads[EWR_CARD] = ewr.thumbnail
    if q52:
        if q52.mod_id != "dunfell-q52" or not q52.thumbnail:
            raise ValueError("Expected a Dunfell Q52 model and dealer thumbnail")
        payloads[Q52_MODEL] = check_glb(q52.model)
        payloads[Q52_CARD] = q52.thumbnail
    if crane:
        if crane.runtime != "dr64-crane" or not crane.thumbnail:
            raise ValueError("The Cragmere C54 package requires a DR-64 crane model and a dealer thumbnail.")
        payloads[CRANE_MODEL] = check_glb(crane.model)
        payloads[CRANE_CARD] = crane.thumbnail
    if scania:
        from scania_speed_display import set_live_speed
        from scania_model_fit import fit_model

        if scania.runtime != "tt64-tractor" or not scania.thumbnail:
            raise ValueError("The Rookden R48 package requires a TT-64 tractor model and a dealer thumbnail.")
        payloads[MACHINES[2][2]] = set_live_speed(fit_model(check_glb(scania.model)), enabled=True)
        payloads[SCANIA_CARD] = scania.thumbnail
    if carrier is not None:
        if rigged_man:
            from man_tipper_asset_01410 import parked_hook_asset, rigged_body_model

            carrier = parked_hook_asset(carrier)
            man_tipper = rigged_body_model(both_bodies)
        else:
            man_tipper = body_model(both_bodies, range(10, 21))
        payloads.update({
            MACHINES[0][2]: carrier,
            TRAILERS[2][3]: check_glb(man_tipper),
            TRAILERS[3][3]: check_glb(body_model(both_bodies, (21,))),
        })
        from man_cargo_bodies import cargo_body
        for index, offer in enumerate(CARGO_BODIES,4):
            style = offer.slug.split(b"-")[-1].decode()
            payloads[TRAILERS[index][3]] = check_glb(cargo_body(payloads[TRAILERS[3][3]],style))
    if previews is not None:
        routes = (MACHINES[0][2], MACHINES[1][2], TRAILERS[1][3], TRAILERS[2][3],
                  TRAILERS[3][3], TRAILERS[0][3], *(t[3] for t in TRAILERS[4:4+len(CARGO_BODIES)]))
        for (key, name), route in zip(DEALER_CARDS.items(), routes, strict=True):
            if route not in payloads:
                continue
            png = drawbar_art if name == "man-drawbar-dealer.png" and drawbar_art else (previews / name).read_bytes()
            if route == MACHINES[1][2] and loader_art:
                png = loader_art
            if (len(png) < 45 or png[:16] != b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR"
                    or not all(0 < value <= 4096 for value in unpack_from(">II", png, 16))
                    or png[-12:] != bytes.fromhex("0000000049454e44ae426082")):
                raise ValueError(f"Invalid authored dealer preview {name}")
            payloads[key] = png
    return payloads


def compare(reg, data, fallback):
    return "\n".join(f"cmp byte ptr [{reg}+{i}], {value}\njne {fallback}"
                     for i, value in enumerate(data))


def literal(label, data):
    return f"{label}: .byte {','.join(map(str, data))}\n"


def match_identity(record, pointer_offset, length_offset, register, ident, fallback):
    return f"""
        cmp qword ptr [{record}+{length_offset}], {len(ident)}
        jne {fallback}
        mov {register}, qword ptr [{record}+{pointer_offset}]
        test {register}, {register}
        jz {fallback}
        {compare(register, ident, fallback)}
    """


def match_numbered(record, pointer_offset, length_offset, prefix, suffix, label, fallback):
    lo = len(prefix) + len(suffix) + 1
    hi = lo + 19
    return f"""
        mov rax, qword ptr [{record}+{length_offset}]
        cmp rax, {lo}
        jb {fallback}
        cmp rax, {hi}
        ja {fallback}
        mov r10, qword ptr [{record}+{pointer_offset}]
        test r10, r10
        jz {fallback}
        {compare('r10', prefix, fallback)}
        lea r11, [r10+rax-{len(suffix)}]
        {compare('r11', suffix, fallback)}
        add r10, {len(prefix)}
        {label}:
        cmp byte ptr [r10], '0'
        jb {fallback}
        cmp byte ptr [r10], '9'
        ja {fallback}
        inc r10
        cmp r10, r11
        jb {label}
    """


def build(stock, output, profile, payloads, *, legacy_parked_qa=False, preserve_hitches=False,
          preserve_restraints=False, man_lights=None, volvo_lights=False, drawbar_track=None,
          volvo_dash=False, ec530_rig=None, ec950_rig=None, scania_cab_rig=None, l120h_audio=None, jd50g_audio=None,
          scania_audio=None, truck_mixer=False, ewr_tyre=None):
    # This both verifies the original Steam build hash and keeps the game in
    # the caller-selected test profile.
    with TemporaryDirectory(dir=output.parent) as tmp:
        isolated = Path(tmp) / "isolated.exe"
        isolate_profile(stock, isolated, profile)
        image = bytearray(isolated.read_bytes())

    pe = pefile.PE(data=image, fast_load=True)
    pe.parse_data_directories(directories=[1])
    base = pe.OPTIONAL_HEADER.ImageBase
    opt = pe.OPTIONAL_HEADER
    exception = opt.DATA_DIRECTORY[3]
    exceptions = list(iter_unpack("<III", pe.get_data(exception.VirtualAddress, exception.Size)))
    stock_unwind = tuple(exceptions)
    end = align(max(s.VirtualAddress + max(s.Misc_VirtualSize, s.SizeOfRawData)
                    for s in pe.sections), opt.SectionAlignment)
    raw_end = max(s.PointerToRawData + s.SizeOfRawData for s in pe.sections)
    raw_offset = align(raw_end, opt.FileAlignment)
    sec_file = pe.sections[-1].get_file_offset() + 40
    excavator = EC530EL_MODEL in payloads
    excavator_model = fw30x.model() if fw30x.active() else EC950EL_MODEL
    ec950el = excavator_model in payloads
    crane = CRANE_MODEL in payloads
    q52 = Q52_MODEL in payloads
    ewr = EWR_MODEL in payloads
    if ewr != (ewr_tyre is not None):
        raise ValueError("W14 wheel model and tyre recording must be staged together")
    if ec950el != (ec950_rig is not None):
        raise ValueError("The X96 model and authored rig must be staged together")
    if ec530_rig is not None and not excavator:
        raise ValueError("The X54 rig requires its model")
    scania_cab = {"cab_rig": scania_cab_rig} if scania_cab_rig is not None else {}
    ec950_display = ec950_rig.get("cabin_display") if ec950_rig else None
    excavator_display = excavator or ec950_display is not None or q52
    section_count = 1 + int(volvo_dash or excavator_display or truck_mixer or ewr)
    header_end = sec_file + 40 * section_count
    if header_end > min(s.PointerToRawData for s in pe.sections) or any(image[sec_file:header_end]):
        raise ValueError("No unallocated PE section row")
    state_image = b""
    if volvo_dash or excavator_display or truck_mixer or ewr:
        state_rva = end
        state = bytearray()
        if volvo_dash:
            from volvo_dash_01410 import initial_state as loader_state
            state.extend(loader_state())
        if excavator_display or truck_mixer:
            from EC530EL.runtime_live import initial_state as excavator_state
            state.extend(bytes(-len(state) % 16))
            excavator_rva = state_rva + len(state)
            state.extend(excavator_state(ec950=ec950_display is not None, q52=q52))
        if fw30x.active():
            state.extend(bytes(-len(state) % 8))
            flex_cache = state_rva + len(state)
            state.extend(bytes(32))
        if ewr:
            state.extend(bytes(-len(state) % 8))
            ewr_cache = state_rva + len(state)
            state.extend(bytes(32))
        state_size = align(len(state), opt.FileAlignment)
        state_image = state.ljust(state_size, b"\0")
        pack_into("<8sIIIIIIHHI", image, sec_file, b".voldash", len(state), state_rva, state_size,
                  raw_offset, 0, 0, 0, 0, 0xc0000040)
        pack_into("<I", image, opt.get_field_absolute_offset("SizeOfInitializedData"),
                  opt.SizeOfInitializedData + state_size)
        sec_file += 40
        end += align(len(state), opt.SectionAlignment)
        raw_offset += state_size
    asm = Ks(KS_ARCH_X86, KS_MODE_64)
    imports = {entry.name: entry.address for module in pe.DIRECTORY_ENTRY_IMPORT
               for entry in module.imports if entry.name}
    body = bytearray()
    witness = {}

    def embed(data, padding=16):
        body.extend(bytes(-len(body) % padding))
        rva = end + len(body)
        body.extend(data)
        return rva

    def patch(rva, original, replacement):
        check_bytes(pe, rva, original)
        if len(original) != len(replacement):
            raise ValueError("Model patch changes the native instruction footprint")
        at = pe.get_offset_from_rva(rva)
        image[at:at+len(original)] = replacement

    def rel(op, source, target):
        return op + pack("<i", target - source - 5)

    def add_unwind(start, finish, unwind=None, hook_inside=None):
        if hook_inside is not None:
            parent = next(item for item in stock_unwind if item[0] <= hook_inside < item[1])
            frame_reg = pe.get_data(parent[2], 4)[3:4]
            unwind = b"\x21\x00\x00" + frame_reg + pack("<III", *parent)
        if unwind:
            exceptions.append((start, finish, embed(unwind, 4)))

    def thunk(code, hook_inside=None, unwind=None, refs=None):
        start = end + align(len(body), 16)
        markers = {name: pack("<Q", 0xA6351602458CC000 + i)
                   for i, name in enumerate(refs or {})}
        code += "\n" + "\n".join(literal(name, data) for name, data in markers.items())
        assembled = bytearray(asm.asm(code, base + start)[0])
        for name, target in (refs or {}).items():
            marker = assembled.index(markers[name])
            sites = [i for i in range(marker - 6)
                     if assembled[i] >> 4 == 4 and assembled[i+1] == 0x8d
                     and assembled[i+2] & 0xc7 == 5
                     and i+7+unpack_from("<i", assembled, i+3)[0] == marker]
            if len(sites) != 1:
                raise ValueError(f"Expected one asset relocation for {name}")
            i = sites[0]
            pack_into("<i", assembled, i+3, target-start-i-7)
        if embed(assembled) != start:
            raise ValueError("Model code placement changed")
        add_unwind(start, start + len(assembled), unwind, hook_inside)
        return start

    if ewr:
        from ewr_wheels import install
        witness.update(install(base, thunk, patch, rel, embed, imports, stock_unwind, pe.get_data, ewr_cache, match_numbered))

    # Geometry-specific contacts and lamp positions apply only to the fitted
    # model. A re-export using the same vehicle ID can supply a different rig.
    from Steam01410.jd50g_fit import MARKER as jd50g_marker
    deere = payloads.get(JD50G_MODEL)
    fitted_deere = False
    if deere:
        size, = unpack_from("<I", deere, 12)
        fitted_deere = any(node.get("name") == jd50g_marker
                           for node in json.loads(deere[20:20 + size])["nodes"])
    if fitted_deere:
        from jd50g_hydraulics import install as fit_deere_rams

        witness.update(fit_deere_rams(base, thunk, patch, rel, match_numbered))
        if not ec950el:
            from ec950_rig_01410 import install_slew_motor

            witness["jd50g-slew-motor"] = install_slew_motor(
                base, thunk, patch, rel, None, match_numbered, jd50g=True)
    if volvo_dash:
        from volvo_dash_01410 import install as loader_display
        witness.update(loader_display(base, state_rva, embed, patch, add_unwind,
                                      shared_display=excavator_display, scania=MACHINES[2][2] in payloads))
    if excavator:
        from EC530EL.lift_pins import HALF_SPACING, install as fit_lift_pins

        lift_spacing = ec530_rig.lift_ram_half_spacing_m if ec530_rig is not None else HALF_SPACING
    if ec950el:
        if fw30x.active():
            from fw_lines import install as install_lines
            witness.update(install_lines(base, thunk, patch, rel, embed, imports, stock_unwind,
                                         pe.get_data, flex_cache, match_numbered))
        from ec950_rig_01410 import install as install_ec950el

        if ec950_rig.get("bucket_linkage"):
            from ec950_bucket_ram import install as fit_bucket_ram
            from ec950_bucket_frame import install as fit_bucket_frame
            from ec950_payload_width import install as fit_payload_width, install_contents
            from ec950_heap import install as fit_heap
            witness["ec950el-soil-surface"] = fit_heap(base, thunk, patch, rel)
            witness.update(install_contents(base, thunk, patch, rel, ec950_rig, match_numbered))
            witness["ec950el-payload-width"] = fit_payload_width(
                base, thunk, patch, rel, ec950_rig["linkage_measurements"], match_numbered)
            witness["ec950el-bucket-frame"] = fit_bucket_frame(
                base, thunk, patch, rel, ec950_rig["pivots"], match_numbered)
            witness["ec950el-bucket-ram"] = fit_bucket_ram(
                base, thunk, patch, rel, ec950_rig["bucket_linkage"], match_numbered)
        witness.update(install_ec950el(
            base, thunk, patch, rel, rig=ec950_rig, with_ec530el=excavator,
            match_numbered=match_numbered,
            excavator_state=excavator_rva if excavator_display else None, jd50g=fitted_deere,
            **({"ec530_half_spacing": lift_spacing} if excavator else {}),
        ))
    elif excavator:
        witness["ec530_lift_pins"] = fit_lift_pins(base, thunk, patch, rel, half_spacing=lift_spacing)
    if excavator_display or truck_mixer:
        from EC530EL.runtime_live import controller, display

        live = controller(base, excavator_rva, imports, embed, thunk, patch, rel, rig=ec530_rig,
                          ec530=excavator, ec950=ec950_display, ec950_rig=ec950_rig, q52=q52)
        if excavator:
            witness["ec530_controller"] = live
        if ec950_display:
            witness["ec950_camera_controller"] = live
        if q52:
            witness["q52_camera_controller"] = live
        if excavator_display:
            witness.update(display(base, excavator_rva, embed, patch, add_unwind,
                                   loader_display=witness if volvo_dash else None,
                                   ec530=excavator, ec950=ec950_display, q52=q52))
        from volvo_audio_cues_01410 import install as install_volvo_audio_cues

        witness.update(install_volvo_audio_cues(base, thunk, patch, rel, excavator_rva + 0x210,
                                               truck_mixer=truck_mixer, match_numbered=match_numbered, q52=q52))

    routes = list(MACHINES)
    if fw30x.active():
        index = next(i for i, route in enumerate(routes) if route[2] == EC950EL_MODEL)
        routes[index] = (b"runtime-spawn-0" + fw30x.suffix(), 25, fw30x.model(), b"models/ex-76.glb")
    machine_routes = [(index, route) for index, route in enumerate(routes) if route[2] in payloads]
    trailer_routes = [(index, route) for index, route in enumerate(TRAILERS) if route[3] in payloads]

    scania_enabled = MACHINES[2][2] in payloads
    if scania_enabled or ec950el or crane or fitted_deere or ewr or (ec530_rig is not None and ec530_rig.cabin_camera_m is not None):
        if crane:
            from crane_rig_01410 import DRIVER_EYE
        from scania_cab_binding_01410 import DEFAULT_CAB_RIG, install as install_cab_placements

        witness.update(install_cab_placements(
            base, thunk, patch, rel, literal, match_numbered, ec530_rig=ec530_rig,
            ec950_rig=ec950_rig,
            cab_rig=(scania_cab_rig or DEFAULT_CAB_RIG) if scania_enabled else None,
            crane_eye=DRIVER_EYE if crane else None, jd50g=fitted_deere, ewr=ewr,
        ))
    if scania_enabled or ewr or q52:
        from scania_exhaust_01410 import install as install_exhaust
        witness.update(install_exhaust(base, thunk, patch, rel, match_numbered,
                                       scania=scania_enabled, ewr=ewr, q52=q52))
    if scania_enabled:
        from scania_cab_binding_01410 import install_steering
        from scania_hitch_01410 import install as install_scania_hitch, model_plate
        from scania_wheelbase_01410 import install as install_scania_wheelbase
        from scania_wheel_binding_01410 import half_track, install as install_scania_wheels

        from scania_axle_physics_01410 import install as install_scania_contacts
        from scania_shaft_binding_01410 import install as install_scania_shafts

        model = payloads[MACHINES[2][2]]
        from scania_plate_01410 import install as install_scania_plate
        witness.update(install_scania_plate(base, thunk, patch, rel, literal, match_numbered))
        track = half_track(model)
        plate = model_plate(model)
        witness["scania-wheel-centres"] = install_scania_wheels(
            base, thunk, patch, rel, literal, wheel_half_track=track,
        )
        witness.update(install_scania_contacts(
            base, pe.get_data, embed, thunk, patch, rel, match_numbered, wheel_half_track=track,
            plate_z=plate[1],
        ))
        shaft_binding = install_scania_shafts(base, thunk, patch, rel, literal, model)
        if shaft_binding is not None:
            witness["scania-shaft-mounts"] = shaft_binding
        witness["scania-steering-column"] = install_steering(base, thunk, patch, rel, literal, **scania_cab)
        witness.update(install_scania_hitch(base, thunk, patch, rel, literal, match_numbered,
                                           plate=plate))
        witness.update(install_scania_wheelbase(base, thunk, patch, rel, literal, match_numbered, wheel_half_track=track))

    if crane:
        from crane_controls_01410 import install as install_crane_controls
        from crane_rig_01410 import install as install_crane_rig

        witness.update(install_crane_rig(base, thunk, patch, rel))
        witness.update(install_crane_controls(base, thunk, patch, rel, match_numbered))

    from fleet_bucket import install as install_buckets
    witness.update(install_buckets(base, pe, machine_routes, match_numbered, thunk, patch, rel, embed))
    if machine_routes:
        fallback = thunk(f".byte {','.join(map(str, RESOLVER_STOCK))}\n"
                         f"jmp {base+MODEL_RESOLVER+len(RESOLVER_STOCK)}", unwind=FALLBACK_UNWIND)
        check_bytes(pe, MODEL_RESOLVER + 0x15, MACHINE_CONTEXT)
        select, names = [], []
        for n, (identity, kind, key, _) in machine_routes:
            label = f"machine_{n+1}"
            if n == 0:
                match = match_identity("r9", 8, 0x10, "r10", identity, label)
            else:
                slug = identity.split(b"-", 3)[3]
                match = match_numbered("r9", 8, 0x10, b"runtime-spawn-", b"-" + slug,
                                       f"machine_{n}_id_digit", label)
            select.append(f"""
                cmp byte ptr [r9+0x616], {kind}
                jne {label}
                {match}
                lea rax, [rip+machine_key_{n}]
                mov [rcx], rax
                mov qword ptr [rcx+8], {len(key)}
                mov dword ptr [rcx+16], 0x3f800000
                ret
                {label}:
            """)
            names.append(literal(f"machine_key_{n}", key))
        resolver = thunk(f"""
            cmp r8, qword ptr [rdx+{MACHINE_COUNT}]
            jae stock
            mov r9, qword ptr [rdx+{MACHINE_POINTER}]
            test r9, r9
            jz stock
            imul r10, r8, {STRIDE}
            add r9, r10
            {"".join(select)}
            stock: jmp {base+fallback}
            {" ".join(names)}
        """)
        patch(MODEL_RESOLVER, RESOLVER_STOCK, rel(b"\xe9", MODEL_RESOLVER, resolver).ljust(8, b"\x90"))
        witness["resolver"] = resolver
    if trailer_routes:
        for site, record, off in TRAILER_QUEUES:
            original = rel(b"\xe8", site, STOCK_ENQUEUE)
            tail = f"jmp {base+STOCK_ENQUEUE}"
            select = []
            for n, (identity, kind, tag, _, _) in trailer_routes:
                label = f"trailer_{n+1}"
                offer = (MAN_DRAWBAR, UK, MAN_TIPPER, MAN_FLATBED, *CARGO_BODIES, DADA)[n]
                aliases = "".join(
                    match_identity(record, off+0x48, off+0x50, "rax", alias, f"alias_{n}_{i}")
                    + f"\njmp trailer_selected_{n}\nalias_{n}_{i}:"
                    for i, alias in enumerate(offer.legacy)
                )
                match = aliases + match_numbered(record, off+0x48, off+0x50, offer.prefix,
                                                  b"", f"trailer_id_digit_{n}", label)
                match += f"\ntrailer_selected_{n}:"
                select.append(f"""
                    cmp r9b, {kind}
                    jne {label}
                    {match}
                    mov r9b, {tag}
                    {tail}
                    {label}:
                """)
            entry = thunk(f"{''.join(select)}\n{tail}")
            # This is a callee replacement, so the original call frame and return
            # address are left intact, including the native stack alignment.
            patch(site, original, rel(b"\xe8", site, entry))
            witness[f"queue-{site:x}"] = entry

        tags = "".join(f"""
            cmp r9b, {tag}
            jne tag_{n + 1}
            mov byte ptr [rbp+0x16d], r9b
            mov ebx, {kind}
            jmp {base+TAG_SITE+len(TAG_STOCK)}
            tag_{n + 1}:
        """ for n, (_, kind, tag, _, _) in trailer_routes)
        tag_entry = thunk(f"""
            {tags}
            .byte {','.join(map(str, TAG_STOCK))}
            jmp {base+TAG_SITE+len(TAG_STOCK)}
        """, hook_inside=TAG_SITE)
        patch(TAG_SITE, TAG_STOCK, rel(b"\xe9", TAG_SITE, tag_entry).ljust(len(TAG_STOCK), b"\x90"))
        path_labels = []
        tags = []
        for n, (_, kind, tag, key, _) in trailer_routes:
            tags.append(f"""
                cmp byte ptr [rbp+0x16d], {tag}
                jne next_{n}
                mov byte ptr [rbp+0x16d], {kind}
                lea r8, [rip+trailer_key_{n}]
                mov r9d, {len(key)}
                jmp {base+TRAILER_PATH+len(TRAILER_STOCK)}
                next_{n}:
            """)
            path_labels.append(literal(f"trailer_key_{n}", key))
        stock_table = TRAILER_PATH + 7 + unpack_from("<i", TRAILER_STOCK, 3)[0]
        path_entry = thunk(f"""
            {"".join(tags)}
            lea rax, [rip+native_paths]
            mov r8, qword ptr [r12+rax]
            jmp {base+TRAILER_PATH+len(TRAILER_STOCK)}
            {" ".join(path_labels)}
        """, hook_inside=TRAILER_PATH, refs={"native_paths": stock_table})
        patch(TRAILER_PATH, TRAILER_STOCK, rel(b"\xe9", TRAILER_PATH, path_entry).ljust(len(TRAILER_STOCK), b"\x90"))

    if TRAILERS[2][3] in payloads:
        # The named native root is otherwise drawn relative to the stock low-loader
        # origin, roughly 9.8 m aft of the carrier. Rebind only the closed tub while
        # the verified MAN owns it in coupled-travel mode. The detached rig keeps
        # its authored parked pose and the native collision and save data are untouched.
        identity, _, _, _, _ = TRAILERS[2]
        quat, translation = mounted_fit()
        if legacy_parked_qa:
            if profile != "gws-map-e1410a0002af":
                raise ValueError("The legacy visual fix is only calibrated for the copied QA profile")
            check_bytes(pe, legacy_dock.STOCK_OWNER_POSE, legacy_dock.OWNER_POSE_BYTES)
            legacy_entry = thunk(legacy_dock.solve(base, literal), unwind=legacy_dock.LEGACY_UNWIND)
            orphan_route = f"""
                cmp qword ptr [rsi], 0
                jne root_done
                cmp byte ptr [rsi+0x232], 0
                jne root_done
                cmp dword ptr [rsi+0x1e4], 0
                jne root_done
                {legacy_dock.gate("root_done")}
                call {base + legacy_entry}
                jmp root_done
            """
            orphan_literals = legacy_dock.gate_literals(literal)
            witness["legacy-qa-body"] = legacy_entry
        else:
            orphan_route = "jmp root_done"
            orphan_literals = ""
        deck_entry = thunk(f"""
            .byte {','.join(map(str, DECK_STOCK))}
            cmp qword ptr [rsp+0xd8], 14
            jne root_done
            mov rax, qword ptr [rsp+0x60]
            test rax, rax
            jz root_done
            {compare('rax', b'Lowboy_Trailer', 'root_done')}
            cmp byte ptr [rsi+0x230], 0
            jne root_done
            {match_identity('rsi', 0x48, 0x50, 'rax', identity, 'root_done')}
            mov r10, qword ptr [rsp+0x58]
            test r10, r10
            jz root_done
            mov rax, qword ptr [rsi+8]
            cmp rax, qword ptr [r10+{MACHINE_COUNT}]
            jae root_done
            mov r10, qword ptr [r10+{MACHINE_POINTER}]
            test r10, r10
            jz root_done
            imul rax, rax, {STRIDE}
            add rax, r10
            cmp byte ptr [rax+0x616], 9
            jne root_done
            bt qword ptr [rax], 63
            jc root_done
            {match_identity('rax', 8, 0x10, 'r10', MACHINES[0][0], 'root_done')}
            cmp qword ptr [rsi], 1
            jne orphaned_deck
            cmp byte ptr [rsi+0x232], 2
            jne root_done
            movups xmm12, xmmword ptr [rip+deck_quaternion]
            movsd xmm6, qword ptr [rip+deck_translation_xy]
            movss xmm9, dword ptr [rip+deck_translation_z]
            jmp root_done
            orphaned_deck:
            {orphan_route}
            root_done:
            jmp {base+MOUNTED_DECK+len(DECK_STOCK)}
            {literal('deck_quaternion', pack('<4f', *quat))}
            {literal('deck_translation_xy', pack('<2f', *translation[:2]))}
            {literal('deck_translation_z', pack('<f', translation[2]))}
            {orphan_literals}
        """, hook_inside=MOUNTED_DECK)
        patch(MOUNTED_DECK, DECK_STOCK, rel(b"\xe9", MOUNTED_DECK, deck_entry).ljust(len(DECK_STOCK), b"\x90"))
        witness["mounted-body"] = deck_entry
    if preserve_hitches:
        for site in preserve_mod_hitches.SITES:
            entry = thunk(preserve_mod_hitches.code(site, base, match_identity, MACHINES[0][0],
                                                   TRAILERS[2][0], TRAILERS[0][0]),
                          hook_inside=site.address)
            patch(site.address, site.original,
                  rel(b"\xe9", site.address, entry).ljust(len(site.original), b"\x90"))
            witness[f"keep-hitch-{site.address:x}"] = entry
    if preserve_restraints:
        check_bytes(pe, restraints.LOOKUP_OWNER_CALL,
                    rel(b"\xe8", restraints.LOOKUP_OWNER_CALL, restraints.LOOKUP_OWNER))
        lookup = thunk(restraints.lookup(base, match_identity, compare), hook_inside=restraints.LOOKUP_SITE,
                       refs={"expected_caller": restraints.LOOKUP_OWNER_CALL+5})
        patch(restraints.LOOKUP_SITE, restraints.LOOKUP_STOCK,
              rel(b"\xe9", restraints.LOOKUP_SITE, lookup).ljust(len(restraints.LOOKUP_STOCK), b"\x90"))
        bounds = thunk(restraints.bounds(base, match_identity, literal), hook_inside=restraints.BOUNDS_SITE)
        patch(restraints.BOUNDS_SITE, restraints.BOUNDS_STOCK,
              rel(b"\xe9", restraints.BOUNDS_SITE, bounds).ljust(len(restraints.BOUNDS_STOCK), b"\x90"))
        witness["keep-flatbed-restraint"] = lookup
        witness["flatbed-restraint-bounds"] = bounds
    jd50g_lamps = None
    if fitted_deere:
        from jd50g_lights_01410 import fixture_records as jd50g_records

        jd50g_lamps = (JD50G_MODEL, jd50g_records())
    ec950el_beacon = b""
    if ec950el:
        from excavator_beacons_01410 import beacon_record

        ec950el_beacon = beacon_record(payloads[excavator_model], ec950_rig["pivots"]["upper"])
    if man_lights is not None or volvo_lights or excavator or ec950el_beacon or jd50g_lamps or scania_enabled or ewr or q52:
        from man_lights_01410 import install as install_vehicle_lights

        volvo = None
        if volvo_lights or excavator or ec950el_beacon or jd50g_lamps or scania_enabled or ewr or q52:
            from volvo_lights_01410 import MOUNT_NAME_VECTOR, STOCK_MOUNTS

            packed = pe.get_data(MOUNT_NAME_VECTOR, len(STOCK_MOUNTS)*16)
            for (address, size), expected in zip(iter_unpack("<QQ", packed), STOCK_MOUNTS, strict=True):
                if size != len(expected):
                    raise ValueError("Unexpected native fixture mount enum")
                check_bytes(pe, address-base, expected)
        if volvo_lights:
            from volvo_lights_01410 import records

            layout = (stock.parent / "assets" / "vehicle-lights.ron").read_bytes()
            key = MACHINES[1][2]
            volvo = (key, records(layout, payloads[key]))
        ec530el_lamps = None
        if excavator:
            from EC530EL.lights import fixture_records
            ec530el_lamps = (EC530EL_MODEL, fixture_records())
        ec950el_lamps = None
        if ec950el_beacon:
            from excavator_beacons_01410 import ec950_work_lights

            ec950el_lamps = (excavator_model, ec950_work_lights() + ec950el_beacon)
        ewr_lamps = None
        if ewr:
            from ewr_wheels import fixture_records as ewr_records
            records = ewr_records()
            witness["ewr-light-fixtures"] = embed(records)
            ewr_lamps = (EWR_MODEL, records, witness["ewr-light-fixtures"])
        q52_lamps = None
        if q52:
            from q52_runtime_01410 import fixture_records as q52_records

            lamps = q52_records()
            witness["q52-light-fixtures"] = embed(lamps)
            q52_lamps = (Q52_MODEL, lamps, witness["q52-light-fixtures"])
        scania_lamps = None
        if scania_enabled:
            from scania_lights_01410 import fixture_records as scania_records

            lamps = scania_records()
            witness["scania-light-fixtures"] = embed(lamps)
            scania_lamps = (MACHINES[2][2], lamps, witness["scania-light-fixtures"])
        man_fixtures, volvo_fixtures, ec530el_fixtures, ec950el_fixtures, jd50g_fixtures = install_vehicle_lights(
            base, man_lights, MACHINES[0][2], MACHINES[0][0], embed, thunk, patch, rel,
            compare, match_identity, volvo=volvo, ec530el=ec530el_lamps, ec950el=ec950el_lamps, jd50g=jd50g_lamps,
            scania=scania_lamps, ewr=ewr_lamps, q52=q52_lamps, match_numbered=match_numbered,
        )
        if man_fixtures is not None:
            witness["man-light-fixtures"] = man_fixtures
        if volvo_fixtures is not None:
            witness["volvo-light-fixtures"] = volvo_fixtures
        if ec530el_fixtures is not None:
            witness["ec530el-light-fixtures"] = ec530el_fixtures
        if ec950el_fixtures is not None:
            witness["ec950el-light-fixtures"] = ec950el_fixtures
        if jd50g_fixtures is not None:
            witness["jd50g-light-fixtures"] = jd50g_fixtures
    if man_lights is not None or TRAILERS[1][3] in payloads or DADA_KEY in payloads:
        from drawbar_lights_01410 import install as install_trailer_lights

        witness["man-trailer-lights" if man_lights is not None else "uk-tipper-lights"] = install_trailer_lights(
            pe, TRAILERS, embed, thunk, patch, rel, literal,
            man=man_lights is not None, aggregate=TRAILERS[1][3] in payloads, dada=DADA_KEY in payloads,
        )

    if drawbar_track is not None:
        from drawbar_motion_01410 import install as install_drawbar_motion

        witness.update(install_drawbar_motion(
            pe, drawbar_track, embed, thunk, patch, rel, compare,
        ))

    aliases = {key: old for _, (_, _, key, old) in machine_routes}
    # Validate stock calls before the shared per-machine dispatcher redirects WORLD_LOOKUP.
    if ewr:
        from ewr_audio_01410 import install as install_ewr_audio
        ewr_audio = install_ewr_audio(pe.get_data, base, embed, thunk, patch, rel,
                                      aliases, payloads, ewr_tyre, ewr_cache + 24, match_numbered)
    if l120h_audio or jd50g_audio or scania_audio or ewr:
        from l120h_audio_01410 import install as install_l120h_audio

        if scania_audio and MACHINES[2][2] not in payloads:
            raise ValueError("Rookden custom cues require the Rookden model")
        if jd50g_audio and JD50G_MODEL not in payloads:
            raise ValueError("F06 custom cues require the F06 model")
        if l120h_audio and MACHINES[1][2] not in payloads:
            raise ValueError("Q19 custom cues require the Q19 model")
        payloads = dict(payloads)
        for alias, stock_key, clip in (*(l120h_audio or {}).values(), *(jd50g_audio or {}).values(),
                                      *(scania_audio or {}).values()):
            if alias in payloads or alias in aliases:
                raise ValueError("Vehicle audio alias collides with existing asset")
            aliases[alias] = stock_key
            payloads[alias] = clip
        lookup = install_l120h_audio(
            pe.get_data, base, embed, thunk, patch, rel, match_numbered, l120h_audio, jd50g_audio, scania_audio,
            ewr=ewr_audio if ewr else None,
        )
        if ewr:
            witness["ewr-audio"] = lookup
        if l120h_audio:
            witness["l120h-audio-lookup"] = lookup
        if jd50g_audio:
            witness["jd50g-audio-lookup"] = lookup
        if scania_audio:
            witness["scania-audio-lookup"] = lookup
    aliases.update({key: old for _, (_, _, _, key, old) in trailer_routes})
    aliases.update({key: STOCK_CARD for key in (*DEALER_CARDS, DADA_CARD, SCANIA_CARD, EC530EL_CARD, EC950EL_CARD, CRANE_CARD, JD50G_CARD, EWR_CARD, Q52_CARD)
                    if key in payloads})
    keys, tests = [], []
    for n, (key, old) in enumerate(aliases.items()):
        if len(key) != len(old):
            raise ValueError("Asset key and native fallback must have the same byte length")
        tests.append(f"""
            cmp r8, {len(key)}
            jne index_{n}
            {compare('rdx', key, f'index_{n}')}
            lea rdx, [rip+index_key_{n}]
            jmp {base+INDEX_NATIVE}
            index_{n}:
        """)
        keys.append(literal(f"index_key_{n}", old))
    index = thunk(f"{''.join(tests)}\njmp {base+INDEX_NATIVE}\n{' '.join(keys)}")
    for site in INDEX_SITES:
        patch(site, rel(b"\xe8", site, INDEX_NATIVE), rel(b"\xe8", site, index))
    witness["index"] = index

    loaders = []
    refs = {api.decode(): imports[api] - base for api in (b"GetProcessHeap", b"HeapAlloc")}
    for n, (key, payload) in enumerate(payloads.items()):
        if key == MACHINES[2][2]:
            from scania_cab_binding_01410 import steering_mesh
            from scania_wheel_binding_01410 import mark_model

            payload = mark_model(steering_mesh(payload, **scania_cab))
        if key == EC530EL_MODEL:
            from EC530EL.lift_pins import tag_excavator
            payload = tag_excavator(payload)
        elif key == excavator_model:
            from ec950_rig_01410 import tag_excavator

            payload = tag_excavator(payload)
        elif key == Q52_MODEL:
            from q52_runtime_01410 import tag_q52_mirrors

            payload = tag_q52_mirrors(payload)
        elif key == CRANE_MODEL:
            from crane_rig_01410 import bind_model

            payload = bind_model(payload)
        prefix = f"model_data_{n}"
        refs[prefix] = embed(payload)
        loaders.append(f"""
            cmp r9, {len(key)}
            jne decoder_{n}
            {compare('r8', key, f'decoder_{n}')}
            lea r10, [rip+{prefix}]
            mov r11d, {len(payload)}
            jmp materialise
            decoder_{n}:
        """)
    dispatch = thunk("".join(loaders) + f"""
        jmp {base+DECODE_NATIVE}
        materialise:
        sub rsp, 0x68
        mov [rsp+0x28], rcx
        mov [rsp+0x30], rdx
        mov [rsp+0x38], r8
        mov [rsp+0x40], r9
        mov [rsp+0x48], r10
        mov [rsp+0x50], r11
        lea rax, [rip+GetProcessHeap]
        call qword ptr [rax]
        mov rcx, rax
        xor edx, edx
        mov r8, [rsp+0x50]
        lea rax, [rip+HeapAlloc]
        call qword ptr [rax]
        test rax, rax
        jz failed
        mov [rsp+0x58], rax
        mov rcx, rax
        mov rdx, [rsp+0x48]
        mov r8, [rsp+0x50]
        call {base+MEMCPY}
        mov rax, [rsp+0x28]
        mov rdx, [rsp+0x58]
        mov rcx, [rsp+0x50]
        mov [rax], rcx
        mov [rax+8], rdx
        mov [rax+16], rcx
        add rsp, 0x68
        ret
        failed:
        mov rcx, [rsp+0x28]
        mov rdx, [rsp+0x30]
        mov r8, [rsp+0x38]
        mov r9, [rsp+0x40]
        add rsp, 0x68
        jmp {base+DECODE_NATIVE}
    """, refs=refs)
    stack = body.index(bytes.fromhex("4883ec68"), dispatch-end)
    decoder_unwind = embed(DECODE_UNWIND, 4)
    exceptions.append((end+stack, decoder_unwind, decoder_unwind))
    patch(DECODE_SITE, rel(b"\xe8", DECODE_SITE, DECODE_NATIVE), rel(b"\xe8", DECODE_SITE, dispatch))
    witness["decoder"] = dispatch

    table = b"".join(pack("<III", *entry) for entry in sorted(exceptions))
    runtime_functions = embed(table, 4)
    size = align(len(body), opt.FileAlignment)
    pack_into("<8sIIIIIIHHI", image, sec_file, b".gwmodel", len(body), end, size,
              raw_offset, 0, 0, 0, 0, 0x60000020)
    pack_into("<H", image, pe.FILE_HEADER.get_field_absolute_offset("NumberOfSections"),
              len(pe.sections) + section_count)
    pack_into("<I", image, opt.get_field_absolute_offset("SizeOfImage"), align(end+len(body), opt.SectionAlignment))
    pack_into("<I", image, opt.get_field_absolute_offset("SizeOfCode"), opt.SizeOfCode+size)
    pack_into("<I", image, opt.get_field_absolute_offset("CheckSum"), 0)
    pack_into("<II", image, exception.get_file_offset(), runtime_functions, len(table))
    pack_into("<II", image, opt.DATA_DIRECTORY[4].get_file_offset(), 0, 0)
    image = image[:raw_end] + bytes(raw_offset - raw_end - len(state_image))
    with output.open("xb") as f:
        f.write(image)
        f.write(state_image)
        f.write(body.ljust(size, b"\0"))
    output.with_suffix(".json").write_text(json.dumps({
        "stock_sha256": GAME_SHA256,
        "profile": profile,
        "asset_routes": {key.decode(): len(data) for key, data in payloads.items()},
        "patch_rvas": witness,
    }, indent=2)+"\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock", type=Path)
    parser.add_argument("mods", type=Path)
    parser.add_argument("uk_pack", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--profile", default="gws-map-e1410a0002af")
    parser.add_argument("--legacy-parked-qa", action="store_true")
    parser.add_argument("--preserve-hitches", action="store_true")
    parser.add_argument("--preserve-restraints", action="store_true")
    parser.add_argument("--rigged-man", action="store_true")
    parser.add_argument("--dealer-previews-dir", type=Path)
    parser.add_argument("--man-lights", type=Path)
    parser.add_argument("--volvo-lights", action="store_true")
    parser.add_argument("--scania-package", type=Path)
    args = parser.parse_args()
    scania = scania_cab_rig = scania_audio = None
    if args.scania_package:
        from scania_cab_binding_01410 import read_cab_rig
        from vehicle_package import read_package
        scania = read_package(args.scania_package)
        if scania.mod_id != "scania-xt-6x4":
            parser.error("--scania-package requires the Scania XT 6x4 package")
        scania_cab_rig = read_cab_rig(scania.rig)
        from l120h_audio_01410 import for_model
        scania_audio = for_model(scania)
    build(args.stock, args.output, args.profile, read_payloads(args.mods, args.uk_pack, args.dealer_previews_dir,
          rigged_man=args.rigged_man, scania=scania),
          legacy_parked_qa=args.legacy_parked_qa, preserve_hitches=args.preserve_hitches,
          preserve_restraints=args.preserve_restraints,
          man_lights=args.man_lights.read_bytes() if args.man_lights else None,
          volvo_lights=args.volvo_lights, scania_cab_rig=scania_cab_rig, scania_audio=scania_audio)
