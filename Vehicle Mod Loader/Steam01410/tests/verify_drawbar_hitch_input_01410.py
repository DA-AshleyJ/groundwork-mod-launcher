"""Exercise the native hitch binding against the published drawbar candidate."""
from struct import pack, unpack

from man_drag_equipment_01410 import OFFER_FRAME, OFFER_VEHICLE, OFFER_WORLD
from man_drawbar_01410 import (
    DRAWBAR_ID, HITCH_FUNCTION, LEGACY_ID, NATIVE_HITCH_ACTION, OFFER_HITCH_RECORD, SELECTED_VEC,
)
from verify_dealer_01410 import BASE, RBP, RCX, RDX, R8, R9, frame, identifier, run, world
from verify_man_pto_01410 import actor, body, state, world_writes


def hitch_binding(identity, *, age=0, powered=False, expected=True):
    request_vector = frame + 0x1800
    candidate = body + 0x238
    values = world_writes() + [
        (frame+0xd20, pack("<Q", world)),
        (world+0x2a00, pack("<Q", 2)),
        (world+0x3168, pack("<Q", 128)),
        (state+OFFER_WORLD, pack("<Q", world)),
        (state+OFFER_VEHICLE, pack("<Q", 3)),
        (state+OFFER_FRAME, pack("<Q", 128-age)),
        (state+OFFER_HITCH_RECORD, pack("<Q", candidate)),
        (state+0x80, bytes((powered,))),
        (candidate+0x230, b"\x01"),
        (candidate+0x48, pack("<QQ", identifier+0x400, len(identity))),
        (identifier+0x400, identity),
    ]
    cpu, _ = run(NATIVE_HITCH_ACTION, [BASE+HITCH_FUNCTION],
                 {RBP: frame, RCX: request_vector, RDX: 2, R8: actor-2*0x620, R9: 3},
                 values)
    address = cpu.reg_read(RCX)
    selected = unpack("<Q", cpu.mem_read(state+SELECTED_VEC, 8))[0]
    if expected:
        assert unpack("<QQQ", cpu.mem_read(address, 24)) == (1, candidate, 1)
        assert selected == address
    else:
        assert address == request_vector and selected == 0
    assert cpu.reg_read(RDX) == 2


hitch_binding(DRAWBAR_ID)
hitch_binding(LEGACY_ID)
hitch_binding(LEGACY_ID, age=2, expected=False)
hitch_binding(LEGACY_ID, powered=True, expected=False)
hitch_binding(b"stock-platform-trailer", expected=False)
print("The native hitch binding uses current MAN drawbars and preserves other hitch calls")
