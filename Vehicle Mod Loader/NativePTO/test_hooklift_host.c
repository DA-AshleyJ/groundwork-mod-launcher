#include <assert.h>
#include <stdio.h>

#include "hooklift_host.h"

struct FixtureContainer {
    uint64_t id;
    uint64_t truck;
    uint64_t revision;
    float cargo_m3;
    float mass_kg;
    bool locked;
};

/* Model the authoritative compare-and-commit boundary without a game process. */
static bool apply(struct FixtureContainer *container, struct HookliftTransferRequest request) {
    if (request.container_id != container->id ||
        request.expected_revision != container->revision ||
        request.expected_owner_truck_id != container->truck ||
        request.expected_locked != container->locked)
        return false;

    if (request.action == HOOKLIFT_RELEASE_CONTAINER && container->truck == request.truck_id &&
        !container->locked)
        container->truck = 0;
    else if (request.action == HOOKLIFT_COUPLE_CONTAINER && !container->truck)
        container->truck = request.truck_id;
    else if (request.action == HOOKLIFT_UNLOCK_TRANSPORT && container->truck == request.truck_id &&
             container->locked)
        container->locked = false;
    else if (request.action == HOOKLIFT_LOCK_TRANSPORT && container->truck == request.truck_id &&
             !container->locked)
        container->locked = true;
    else
        return false;
    ++container->revision;
    return true;
}

static struct HookliftTransferRequest tick(
    struct HookliftMotion *motion, struct FixtureContainer container,
    enum HookliftCommand command, bool supported, bool aligned, bool seated
) {
    const struct HookliftHostSnapshot snapshot = {
        .truck_id = 42,
        .container_id = container.id,
        .owner_truck_id = container.truck,
        .revision = container.revision,
        .parked = true,
        .supported = supported,
        .aligned = aligned,
        .seated = seated,
        .locked = container.locked,
    };
    return hooklift_host_tick(motion, snapshot, command, 8.f);
}

static void test_telescope(void) {
    struct HookliftMotion motion = {.transfer = HOOKLIFT_GROUND_PHASE};
    struct HookliftHostSnapshot host = {
        .truck_id = 42,
        .container_id = 17,
        .revision = 7,
        .parked = true,
        .telescope = {
            .length_m = 2.20f,
            .clear_min_m = 2.05f,
            .clear_max_m = 2.50f,
            .available_rate_mps = .4f,
            .pto_enabled = true,
            .pressure_available = true,
            .manual_motion_allowed = true,
        },
    };
    assert(hooklift_telescope_command(false, false) == HOOKLIFT_HOLD);
    assert(hooklift_telescope_command(true, true) == HOOKLIFT_HOLD);
    const enum HookliftCommand extend = hooklift_telescope_command(true, false);
    const enum HookliftCommand retract = hooklift_telescope_command(false, true);
    assert(extend == HOOKLIFT_TELESCOPE_EXTEND && retract == HOOKLIFT_TELESCOPE_RETRACT);

    struct HookliftTransferRequest movement = hooklift_host_tick(&motion, host, extend, .25f);
    assert(movement.action == HOOKLIFT_MOVE_TELESCOPE);
    assert(movement.truck_id == 42 && movement.container_id == 17 && movement.expected_revision == 7);
    assert(movement.expected_telescope_length_m == 2.20f && fabsf(movement.telescope_target_m-2.30f) < .0001f);
    assert(motion.transfer == HOOKLIFT_GROUND_PHASE && motion.tip == 0.f && host.telescope.length_m == 2.20f);

    /* Host acknowledgement updates the measured length. Its swept interval
       limits both directions before the authored hardware limits. */
    host.telescope.length_m = movement.telescope_target_m;
    ++host.revision;
    movement = hooklift_host_tick(&motion, host, extend, 10.f);
    assert(movement.action == HOOKLIFT_MOVE_TELESCOPE && movement.telescope_target_m == 2.50f);
    movement = hooklift_host_tick(&motion, host, retract, 10.f);
    assert(movement.action == HOOKLIFT_MOVE_TELESCOPE && movement.telescope_target_m == 2.05f);
    host.telescope.clear_min_m = 0.f;
    host.telescope.clear_max_m = 5.f;
    assert(hooklift_host_tick(&motion, host, extend, 10.f).telescope_target_m == HOOKLIFT_JIB_MAX_M);
    assert(hooklift_host_tick(&motion, host, retract, 10.f).telescope_target_m == HOOKLIFT_JIB_MIN_M);
    host.telescope.length_m = HOOKLIFT_JIB_MAX_M;
    assert(hooklift_host_tick(&motion, host, extend, 10.f).action == HOOKLIFT_NO_ACTION);

    host.telescope.pto_enabled = false;
    assert(hooklift_host_tick(&motion, host, retract, 1.f).action == HOOKLIFT_NO_ACTION);
    host.telescope.pto_enabled = true;
    host.telescope.pressure_available = false;
    assert(hooklift_host_tick(&motion, host, retract, 1.f).action == HOOKLIFT_NO_ACTION);
    host.telescope.pressure_available = true;
    host.telescope.manual_motion_allowed = false;
    assert(hooklift_host_tick(&motion, host, retract, 1.f).action == HOOKLIFT_NO_ACTION);
    host.telescope.manual_motion_allowed = true;
    host.telescope.automatic_motion_active = true;
    assert(hooklift_host_tick(&motion, host, retract, 1.f).action == HOOKLIFT_NO_ACTION);
    host.telescope.automatic_motion_active = false;
    host.telescope.move_pending = true;
    assert(hooklift_host_tick(&motion, host, retract, 1.f).action == HOOKLIFT_NO_ACTION);
    host.telescope.move_pending = false;
    host.parked = false;
    assert(hooklift_host_tick(&motion, host, retract, 1.f).action == HOOKLIFT_NO_ACTION);
    host.parked = true;
    host.locked = true;
    assert(hooklift_host_tick(&motion, host, retract, 1.f).action == HOOKLIFT_NO_ACTION);
    host.locked = false;
    host.owner_truck_id = 42;
    assert(hooklift_host_tick(&motion, host, retract, 1.f).action == HOOKLIFT_NO_ACTION);
    host.supported = true;
    assert(hooklift_host_tick(&motion, host, retract, 1.f).action == HOOKLIFT_MOVE_TELESCOPE);
    assert(hooklift_host_tick(&motion, host, retract, NAN).action == HOOKLIFT_NO_ACTION);
    host.telescope.clear_max_m = NAN;
    assert(hooklift_host_tick(&motion, host, retract, 1.f).action == HOOKLIFT_NO_ACTION);
    host.telescope.clear_max_m = 5.f;
    motion.tip = .2f;
    assert(hooklift_host_tick(&motion, host, retract, 1.f).action == HOOKLIFT_NO_ACTION);
    motion.tip = 0.f;

    host.telescope.off_automatic_path = true;
    assert(hooklift_host_tick(&motion, host, HOOKLIFT_PICK_UP, 8.f).action == HOOKLIFT_NO_ACTION);
    assert(motion.transfer == HOOKLIFT_GROUND_PHASE);
    motion.transfer = 0.f;
    host.owner_truck_id = 0;
    assert(!hooklift_can_drive(motion, hooklift_host_state(host)));
    host.telescope.off_automatic_path = false;
    assert(hooklift_can_drive(motion, hooklift_host_state(host)));

    struct HookliftControls controls = {0};
    struct HookliftControlInput input = {
        .has_focus = true, .select_mode = true, .requested_mode = HOOKLIFT_CONTROL_HOOKLIFT,
    };
    assert(hooklift_controls_tick(&controls, &motion, host, input, .1f).request_drive_input_diversion);
    input.select_mode = false;
    input.drive_input_diverted = true;
    assert(hooklift_controls_tick(&controls, &motion, host, input, .1f).hydraulics_armed);
    input.left = true;
    movement = hooklift_controls_tick(&controls, &motion, host, input, .25f).request;
    assert(movement.action == HOOKLIFT_MOVE_TELESCOPE && movement.telescope_target_m < host.telescope.length_m);
    host.telescope.length_m = movement.telescope_target_m;
    host.telescope.off_automatic_path = true;
    input.left = false;
    input.right = true;
    movement = hooklift_controls_tick(&controls, &motion, host, input, .25f).request;
    assert(movement.action == HOOKLIFT_MOVE_TELESCOPE && movement.telescope_target_m > host.telescope.length_m);
    input.right = false;
    input.select_mode = true;
    input.requested_mode = HOOKLIFT_CONTROL_DRIVE;
    assert(hooklift_controls_tick(&controls, &motion, host, input, .1f).mode == HOOKLIFT_CONTROL_HOOKLIFT);
}

static void test_body_detection(void) {
    struct HookliftMotion motion = {0};
    struct HookliftHostSnapshot installed = {
        .truck_id = 42, .container_id = 17, .owner_truck_id = 42, .revision = 8,
        .parked = true, .seated = true, .locked = true, .body_kind = HOOKLIFT_BODY_BULK_TIPPER,
    };
    assert(hooklift_body_features(installed) == (HOOKLIFT_FEATURE_TIP | HOOKLIFT_FEATURE_TAILGATE));
    const struct HookliftTransferRequest tailgate = hooklift_host_tick(&motion, installed, HOOKLIFT_OPEN_TAILGATE, .1f);
    assert(tailgate.action == HOOKLIFT_SET_TAILGATE && tailgate.body_extra_enabled && tailgate.container_id == 17);
    assert(tailgate.expected_body_kind == HOOKLIFT_BODY_BULK_TIPPER && tailgate.expected_revision == 8);
    assert(hooklift_host_tick(&motion, installed, HOOKLIFT_SECURE_FLATBED_LOAD, .1f).action == HOOKLIFT_NO_ACTION);
    installed.owner_truck_id = 0;
    assert(hooklift_body_features(installed) == 0);
    assert(hooklift_host_tick(&motion, installed, HOOKLIFT_OPEN_TAILGATE, .1f).action == HOOKLIFT_NO_ACTION);

    installed.container_id = 27;
    installed.owner_truck_id = 42;
    installed.revision = 12;
    installed.body_kind = HOOKLIFT_BODY_FLATBED;
    assert(hooklift_body_features(installed) == HOOKLIFT_FEATURE_LOAD_SECUREMENT);
    assert(hooklift_host_tick(&motion, installed, HOOKLIFT_OPEN_TAILGATE, .1f).action == HOOKLIFT_NO_ACTION);
    assert(hooklift_host_tick(&motion, installed, HOOKLIFT_TIP, 8.f).action == HOOKLIFT_NO_ACTION);
    assert(motion.tip == 0.f);
    const struct HookliftTransferRequest secure = hooklift_host_tick(&motion, installed, HOOKLIFT_SECURE_FLATBED_LOAD, .1f);
    assert(secure.action == HOOKLIFT_SET_LOAD_SECUREMENT && secure.body_extra_enabled && secure.container_id == 27);
    installed.body_kind = HOOKLIFT_BODY_UNKNOWN;
    assert(hooklift_body_features(installed) == 0);
    assert(hooklift_host_tick(&motion, installed, HOOKLIFT_SECURE_FLATBED_LOAD, .1f).action == HOOKLIFT_NO_ACTION);
    puts("PASS: mounted body detection and isolated tipper/flatbed controls");
}

static void test_control_capture(void) {
    struct HookliftControls controls = {0};
    struct HookliftMotion motion = {0};
    struct HookliftHostSnapshot host = {
        .truck_id = 42, .container_id = 17, .owner_truck_id = 42,
        .seated = true, .locked = true,
    };
    struct HookliftControlInput input = {
        .has_focus = true, .select_mode = true, .requested_mode = HOOKLIFT_CONTROL_HOOKLIFT,
    };
    struct HookliftControlResult result = hooklift_controls_tick(&controls, &motion, host, input, 1.f);
    assert(result.mode == HOOKLIFT_CONTROL_DRIVE && result.drive_controls_allowed);
    assert(!result.request_drive_input_diversion && !result.hydraulics_armed);

    host.parked = true;
    input.forward = true;
    result = hooklift_controls_tick(&controls, &motion, host, input, 1.f);
    assert(result.mode == HOOKLIFT_CONTROL_HOOKLIFT && result.request_drive_input_diversion);
    assert(!result.drive_controls_allowed && !result.hydraulics_armed && result.request.action == HOOKLIFT_NO_ACTION);
    input.select_mode = false;
    input.drive_input_diverted = true;
    result = hooklift_controls_tick(&controls, &motion, host, input, 1.f);
    assert(!result.hydraulics_armed && result.request.action == HOOKLIFT_NO_ACTION);
    input.forward = false;
    result = hooklift_controls_tick(&controls, &motion, host, input, 1.f);
    assert(result.hydraulics_armed && result.request.action == HOOKLIFT_NO_ACTION);

    input.forward = true;
    result = hooklift_controls_tick(&controls, &motion, host, input, 1.f);
    assert(result.request.action == HOOKLIFT_UNLOCK_TRANSPORT);
    input.hydraulic_operation_pending = true;
    input.select_mode = true;
    input.requested_mode = HOOKLIFT_CONTROL_DRIVE;
    result = hooklift_controls_tick(&controls, &motion, host, input, 1.f);
    assert(result.mode == HOOKLIFT_CONTROL_HOOKLIFT && result.request.action == HOOKLIFT_NO_ACTION);
    input.select_mode = false;
    input.hydraulic_operation_pending = false;
    host.locked = false;
    result = hooklift_controls_tick(&controls, &motion, host, input, 1.f);
    const float moving_phase = motion.transfer;
    assert(moving_phase > 0.f && !result.drive_controls_allowed);

    input.reverse = true;
    hooklift_controls_tick(&controls, &motion, host, input, 1.f);
    assert(motion.transfer == moving_phase);
    input.forward = false;
    input.reverse = false;
    hooklift_controls_tick(&controls, &motion, host, input, 1.f);
    assert(motion.transfer == moving_phase);
    input.forward = true;
    input.has_focus = false;
    result = hooklift_controls_tick(&controls, &motion, host, input, 1.f);
    assert(!result.hydraulics_armed && motion.transfer == moving_phase);
    input.has_focus = true;
    result = hooklift_controls_tick(&controls, &motion, host, input, 1.f);
    assert(!result.hydraulics_armed && motion.transfer == moving_phase);

    input.forward = false;
    hooklift_controls_tick(&controls, &motion, host, input, 1.f);
    input.forward = true;
    host.parked = false;
    result = hooklift_controls_tick(&controls, &motion, host, input, 1.f);
    assert(!result.hydraulics_armed && motion.transfer == moving_phase);
    host.parked = true;
    input.forward = false;
    hooklift_controls_tick(&controls, &motion, host, input, 1.f);
    input.forward = true;
    input.drive_input_diverted = false;
    result = hooklift_controls_tick(&controls, &motion, host, input, 1.f);
    assert(result.request_drive_input_diversion && !result.hydraulics_armed && motion.transfer == moving_phase);
    input.drive_input_diverted = true;
    result = hooklift_controls_tick(&controls, &motion, host, input, 1.f);
    assert(!result.hydraulics_armed && motion.transfer == moving_phase);

    input.select_mode = true;
    input.requested_mode = HOOKLIFT_CONTROL_DRIVE;
    result = hooklift_controls_tick(&controls, &motion, host, input, 1.f);
    assert(result.mode == HOOKLIFT_CONTROL_HOOKLIFT && !result.drive_controls_allowed);
    input.select_mode = false;
    input.forward = false;
    hooklift_controls_tick(&controls, &motion, host, input, 1.f);
    input.reverse = true;
    result = hooklift_controls_tick(&controls, &motion, host, input, 8.f);
    assert(motion.transfer == 0.f && result.request.action == HOOKLIFT_LOCK_TRANSPORT);
    host.locked = true;
    input.select_mode = true;
    result = hooklift_controls_tick(&controls, &motion, host, input, 1.f);
    assert(result.mode == HOOKLIFT_CONTROL_DRIVE && !result.request_drive_input_diversion);
    assert(!result.drive_controls_allowed && !result.hydraulics_armed);
    input.select_mode = false;
    input.drive_input_diverted = false;
    result = hooklift_controls_tick(&controls, &motion, host, input, 1.f);
    assert(!result.drive_controls_allowed);
    input.reverse = false;
    assert(hooklift_controls_tick(&controls, &motion, host, input, 1.f).drive_controls_allowed);
    input.forward = true;
    assert(hooklift_controls_tick(&controls, &motion, host, input, 1.f).drive_controls_allowed);
    host.truck_id = 99;
    assert(!hooklift_controls_tick(&controls, &motion, host, input, 1.f).drive_controls_allowed);
    input.forward = false;
    assert(hooklift_controls_tick(&controls, &motion, host, input, 1.f).drive_controls_allowed);
}

static void test_control_body_mapping(void) {
    struct HookliftControls controls = {0};
    struct HookliftMotion motion = {0};
    struct HookliftHostSnapshot host = {
        .truck_id = 42, .container_id = 17, .owner_truck_id = 42,
        .parked = true, .seated = true, .locked = true, .body_kind = HOOKLIFT_BODY_BULK_TIPPER,
    };
    struct HookliftControlInput input = {
        .has_focus = true, .select_mode = true, .requested_mode = HOOKLIFT_CONTROL_BODY,
    };
    assert(hooklift_controls_tick(&controls, &motion, host, input, 1.f).mode == HOOKLIFT_CONTROL_BODY);
    input.select_mode = false;
    input.drive_input_diverted = true;
    assert(hooklift_controls_tick(&controls, &motion, host, input, 1.f).hydraulics_armed);

    input.right = true;
    struct HookliftControlResult result = hooklift_controls_tick(&controls, &motion, host, input, 1.f);
    assert(result.request.action == HOOKLIFT_SET_TAILGATE && result.request.body_extra_enabled);
    input.right = false;
    input.forward = true;
    hooklift_controls_tick(&controls, &motion, host, input, 1.f);
    const float raised_tip = motion.tip;
    assert(raised_tip > 0.f);
    input.forward = false;
    hooklift_controls_tick(&controls, &motion, host, input, 1.f);
    assert(motion.tip == raised_tip);
    input.reverse = true;
    hooklift_controls_tick(&controls, &motion, host, input, 8.f);
    assert(motion.tip == 0.f);

    input.reverse = false;
    input.right = true;
    host.container_id = 27;
    host.body_kind = HOOKLIFT_BODY_FLATBED;
    result = hooklift_controls_tick(&controls, &motion, host, input, 1.f);
    assert(!result.hydraulics_armed && result.request.action == HOOKLIFT_NO_ACTION);
    input.right = false;
    assert(hooklift_controls_tick(&controls, &motion, host, input, 1.f).hydraulics_armed);
    input.forward = true;
    assert(hooklift_controls_tick(&controls, &motion, host, input, 1.f).request.action == HOOKLIFT_NO_ACTION);
    assert(motion.tip == 0.f);
    input.forward = false;
    input.right = true;
    result = hooklift_controls_tick(&controls, &motion, host, input, 1.f);
    assert(result.request.action == HOOKLIFT_SET_LOAD_SECUREMENT && result.request.body_extra_enabled);
    assert(result.request.container_id == 27 && result.request.expected_body_kind == HOOKLIFT_BODY_FLATBED);
    host.seated = false;
    result = hooklift_controls_tick(&controls, &motion, host, input, 1.f);
    assert(!result.hydraulics_armed && result.request.action == HOOKLIFT_NO_ACTION);
    host.seated = true;
    host.body_kind = HOOKLIFT_BODY_UNKNOWN;
    result = hooklift_controls_tick(&controls, &motion, host, input, 1.f);
    assert(!result.hydraulics_armed && result.request.action == HOOKLIFT_NO_ACTION);
    host.truck_id = 99;
    result = hooklift_controls_tick(&controls, &motion, host, input, 1.f);
    assert(result.mode == HOOKLIFT_CONTROL_DRIVE && !result.request_drive_input_diversion);
    assert(!result.drive_controls_allowed && result.request.action == HOOKLIFT_NO_ACTION);
}

int main(void) {
    test_body_detection();
    test_control_capture();
    test_control_body_mapping();
    struct HookliftMotion motion = {0};
    struct FixtureContainer container = {17, 42, 7, 2.5f, 8250.f, true};

    struct HookliftTransferRequest unlock = tick(&motion, container, HOOKLIFT_SET_DOWN, false, false, true);
    assert(unlock.action == HOOKLIFT_UNLOCK_TRANSPORT && apply(&container, unlock));
    assert(!container.locked && motion.transfer == 0.f);
    assert(tick(&motion, container, HOOKLIFT_SET_DOWN, false, false, false).action == HOOKLIFT_NO_ACTION);
    assert(motion.transfer == HOOKLIFT_GROUND_PHASE && container.truck == 42);
    struct HookliftTransferRequest release = tick(&motion, container, HOOKLIFT_SET_DOWN, true, false, false);
    assert(release.action == HOOKLIFT_RELEASE_CONTAINER && release.container_id == 17);
    ++container.revision;
    assert(!apply(&container, release));
    assert(container.truck == 42 && motion.transfer == HOOKLIFT_GROUND_PHASE);
    release = tick(&motion, container, HOOKLIFT_SET_DOWN, true, false, false);
    assert(apply(&container, release) && !apply(&container, release));
    assert(!container.truck && container.cargo_m3 == 2.5f && container.mass_kg == 8250.f);

    assert(tick(&motion, container, HOOKLIFT_SET_DOWN, true, false, false).action == HOOKLIFT_NO_ACTION);
    assert(motion.transfer == 1.f);
    assert(tick(&motion, container, HOOKLIFT_STOW_EMPTY, true, false, false).action == HOOKLIFT_NO_ACTION);
    assert(motion.transfer == 0.f);

    const struct FixtureContainer another_truck = {17, 99, 45, 2.5f, 8250.f, true};
    assert(tick(&motion, another_truck, HOOKLIFT_PICK_UP, true, true, false).action == HOOKLIFT_NO_ACTION);
    assert(tick(&motion, container, HOOKLIFT_PICK_UP, true, false, false).action == HOOKLIFT_NO_ACTION);
    assert(tick(&motion, container, HOOKLIFT_PICK_UP, false, true, false).action == HOOKLIFT_NO_ACTION);
    struct HookliftTransferRequest pickup = tick(&motion, container, HOOKLIFT_PICK_UP, true, true, false);
    assert(pickup.action == HOOKLIFT_COUPLE_CONTAINER && pickup.container_id == release.container_id);
    assert(apply(&container, pickup));
    assert(container.truck == 42 && container.cargo_m3 == 2.5f && container.mass_kg == 8250.f);
    assert(tick(&motion, container, HOOKLIFT_PICK_UP, false, true, false).action == HOOKLIFT_NO_ACTION);
    assert(motion.transfer == 0.f);
    struct HookliftTransferRequest lock = tick(&motion, container, HOOKLIFT_HOLD, false, false, true);
    assert(lock.action == HOOKLIFT_LOCK_TRANSPORT && apply(&container, lock) && container.locked);
    assert(!apply(&container, lock));

    test_telescope();
    puts("PASS: stable container identity, cargo continuity, stale request rejection and pickup ownership");
    puts("PASS: independent telescope, stroke limits, collision envelope, PTO and transport interlocks");
    puts("PASS: drive and hydraulic capture, neutral rearming, transport re-entry and mounted control routing");
    return 0;
}
