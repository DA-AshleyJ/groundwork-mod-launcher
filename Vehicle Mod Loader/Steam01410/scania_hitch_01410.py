"""Select the Scania plate in the native low-loader hitch and pose calculations."""
import json
from math import isfinite
from struct import pack, unpack_from

STOCK_PLATE = (1.219, -3.279)
SCANIA_PLATE = (1.340, -1.430)
WORLD_SITE = 0x79182B4
FOLLOW_SITE = 0x791BA71
WORLD_BYTES = bytes.fromhex("f20f100534559503440f28053c559503f30f103d841a5802f30f102d6cd89403")
FOLLOW_BYTES = bytes.fromhex("b823db51c0f30f1015d2e25702")
PLATE_KEY = "groundwork_scania_fifth_wheel_yz_m"


def model_plate(glb):
    length = unpack_from("<I", glb, 12)[0]
    document = json.loads(glb[20:20+length])
    extras = document.get("extras")
    if not isinstance(extras, dict) or PLATE_KEY not in extras:
        return SCANIA_PLATE
    pair = extras[PLATE_KEY]
    if (not isinstance(pair, list) or len(pair) != 2
            or any(type(value) not in (float, int) or not isfinite(value) for value in pair)):
        raise ValueError("The Rookden fifth wheel needs finite height and longitudinal coordinates.")
    y, z = pair
    if not 0.8 <= y <= 1.7 or not -2.4 <= z <= -1.05:
        raise ValueError("The Rookden fifth wheel must be above the rear tandem.")
    return y, z


def install(base, thunk, patch, rel, literal, match_numbered, *, plate=SCANIA_PLATE):
    addresses = {}
    for site, expected, group in ((WORLD_SITE, WORLD_BYTES, "world"),
                                  (FOLLOW_SITE, FOLLOW_BYTES, "follow")):
        matcher = match_numbered("rdi", 8, 0x10, b"runtime-spawn-", b"-scania-xt-6x4",
                                 "check_serial", "stock_plate")
        if site == WORLD_SITE:
            # Native world-pose math consumes multiple copies of Y/Z in
            # different SIMD lanes while rotating the plate with the chassis.
            load = """
                movsd xmm0, [r10]
                movups xmm8, [r10]
                movss xmm7, [r10]
                movss xmm5, [r10+4]
            """
        else:
            # The trailer follow pose consumes longitudinal Z through EAX.
            load = "mov eax, [r10+4]\nmovss xmm2, [r10]"
        def packed(plate):
            y, z = plate
            return pack("<4f", y, z, z, 0)
        code = f"""
            {matcher}
            lea r10,[rip+scania]
            jmp place
        stock_plate:
            lea r10,[rip+stock]
        place:
            {load}
            jmp {base+site+len(expected)}
            {literal("scania", packed(plate))}
            {literal("stock", packed(STOCK_PLATE))}
        """
        address = thunk(code, hook_inside=site)
        patch(site, expected, rel(b"\xe9", site, address).ljust(len(expected),b"\x90"))
        addresses[f"scania-hitch-{group}"] = address
    return addresses
