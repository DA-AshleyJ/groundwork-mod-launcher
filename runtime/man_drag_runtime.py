"""Install the shared MAN drawbar controls in a checked Groundwork runtime."""

from struct import pack_into

from runtime.man_drag_body import build_drag_body_toggle, patch_drag_body_retention
from runtime.man_drag_cargo import patch_drag_cargo, patch_drag_cargo_follow
from runtime.man_drag_equipment import patch_drag_equipment, patch_rigid_hitch_request
from runtime.man_drag_hooklift import (
    hold_truck_on_transfer, native_track_tables, patch_control_target, render_trailer_hooklift,
)
from runtime.man_drag_steering import patch_drag_steering
from runtime.man_drag_terrain import patch_drag_terrain
from runtime.man_wagon_drag import (
    patch_man_drag_flatbed_transport, patch_man_drawbar_socket, patch_man_wagon_drag,
)


CONTROL_STATE_RVA = 0xC8F3FF0
CONTROL_STATE_SIZE = 16
DECK_OFFSET = 5.278 - 8.05
DRAWBAR_CALIBRATION = {
    0x08: 1.13, 0x0C: DECK_OFFSET - .14, 0x10: 1.327,
    0x24: 3600.0, 0x28: 14000.0, 0x34: .69, 0x38: 5.278,
    0x3C: 1.327, 0x44: 5.3, 0x48: DECK_OFFSET + 2.65,
    0x4C: 2.48, 0x50: 8.39,
    0x60: DECK_OFFSET + 3.52, 0x64: DECK_OFFSET + 2.885, 0x68: DECK_OFFSET + 2.25,
    0x6C: -1.02, 0x70: 1.02, 0x74: .485,
}


def reserve_drag_control_state(pe, image):
    """Reserve the checked writable alignment gap for the trailer control view."""
    data = next(part for part in pe.sections if part.Name.rstrip(b"\0") == b".data")
    if (data.VirtualAddress + data.Misc_VirtualSize != CONTROL_STATE_RVA
            or not data.IMAGE_SCN_MEM_WRITE
            or not any(part.VirtualAddress == CONTROL_STATE_RVA + CONTROL_STATE_SIZE
                       for part in pe.sections)):
        raise ValueError("No writable space for the drawbar control view")
    pack_into("<I", image, data.get_field_absolute_offset("Misc_VirtualSize"),
              data.Misc_VirtualSize + CONTROL_STATE_SIZE)
    return CONTROL_STATE_RVA


def install_drag_controls(jump, stub, compare, embed, read, *,
                          drawbar_id, track, control_state, gameplay_view, iat):
    """Share the native control routes between slot QA and the launcher."""
    body_pending = gameplay_view + 21
    rigid_hitch = gameplay_view + 23
    render, cargo = native_track_tables(track)
    patch_man_wagon_drag(jump, stub, compare, drawbar_id=drawbar_id, require_stowed=True,
                        rigid_hitch=rigid_hitch)
    patch_man_drawbar_socket(jump, stub, compare)
    render_trailer_hooklift(jump, stub, compare, track=track, drawbar_id=drawbar_id,
                            table=embed(render))
    body_toggle = build_drag_body_toggle(stub, compare, drawbar_id=drawbar_id, track=track)
    patch_drag_body_retention(jump, stub, compare, drawbar_id=drawbar_id, track=track)
    patch_control_target(jump, stub, compare, drawbar_id=drawbar_id, state=control_state,
                         iat=iat, cargo=embed(cargo), gameplay_view=gameplay_view,
                         body_toggle=body_toggle, body_pending=body_pending,
                         cargo_translation=0x30, cargo_rotation=0x1c)
    hold_truck_on_transfer(jump, stub, compare, drawbar_id=drawbar_id)
    patch_drag_cargo(jump, stub, compare, drawbar_id=drawbar_id, control_state=control_state)
    patch_drag_cargo_follow(jump, stub, compare, drawbar_id=drawbar_id)
    patch_drag_steering(jump, stub, compare, drawbar_id=drawbar_id, control_state=control_state,
                        steering_state=gameplay_view + 24, winch_state=gameplay_view + 22, read=read)
    patch_drag_terrain(jump, stub, compare, drawbar_id=drawbar_id)
    patch_drag_equipment(jump, stub, compare, drawbar_id=drawbar_id, control_state=control_state,
                         body_pending=body_pending)
    patch_rigid_hitch_request(jump, stub, compare, drawbar_id=drawbar_id, rigid_hitch=rigid_hitch)
    patch_man_drag_flatbed_transport(jump, stub, compare, drawbar_id=drawbar_id)
