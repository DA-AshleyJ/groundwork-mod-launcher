#ifndef HOOKLIFT_HOST_H
#define HOOKLIFT_HOST_H

#include <math.h>
#include <stdint.h>
#include "hooklift_motion.h"

/* Centre-to-centre jib length in the authored truck, not cylinder stroke. */
#define HOOKLIFT_JIB_MIN_M 1.85f
#define HOOKLIFT_JIB_MAX_M 3.62f

/* The host publishes a collision-checked interval at the current arm pose.
   Its rate can reflect available hydraulic pressure and load. */
struct HookliftTelescopeSnapshot {
    float length_m;
    float clear_min_m;
    float clear_max_m;
    float available_rate_mps;
    bool pto_enabled;
    bool pressure_available;
    bool manual_motion_allowed;
    bool automatic_motion_active;
    bool move_pending;
    bool off_automatic_path;
};

enum HookliftBodyKind {
    HOOKLIFT_BODY_UNKNOWN,
    HOOKLIFT_BODY_BULK_TIPPER,
    HOOKLIFT_BODY_FLATBED
};

enum HookliftBodyFeature {
    HOOKLIFT_FEATURE_TIP = 1 << 0,
    HOOKLIFT_FEATURE_TAILGATE = 1 << 1,
    HOOKLIFT_FEATURE_LOAD_SECUREMENT = 1 << 2
};

/* Ids identify save records. Zero owner means the container is on the ground.
   The host sets supported/aligned from the physics snapshot for this container. */
struct HookliftHostSnapshot {
    uint64_t truck_id;
    uint64_t container_id;
    uint64_t owner_truck_id;
    uint64_t revision;
    bool parked;
    bool supported;
    bool aligned;
    bool seated;
    bool locked;
    enum HookliftBodyKind body_kind;
    bool tailgate_open;
    bool load_secured;
    struct HookliftTelescopeSnapshot telescope;
};

struct HookliftTransferRequest {
    enum HookliftAction action;
    uint64_t truck_id;
    uint64_t container_id;
    uint64_t expected_owner_truck_id;
    uint64_t expected_revision;
    bool expected_locked;
    enum HookliftBodyKind expected_body_kind;
    bool body_extra_enabled;
    float expected_telescope_length_m;
    float telescope_target_m;
};

/* Recompute from the current mounted identity each tick. A nearby or
   partially picked-up body must not expose controls on this truck. */
static inline unsigned hooklift_body_features(struct HookliftHostSnapshot snapshot) {
    if (!snapshot.truck_id || !snapshot.container_id ||
        snapshot.owner_truck_id != snapshot.truck_id || !snapshot.seated || !snapshot.locked)
        return 0;
    switch (snapshot.body_kind) {
        case HOOKLIFT_BODY_BULK_TIPPER:
            return HOOKLIFT_FEATURE_TIP | HOOKLIFT_FEATURE_TAILGATE;
        case HOOKLIFT_BODY_FLATBED:
            return HOOKLIFT_FEATURE_LOAD_SECUREMENT;
        default:
            return 0;
    }
}

/* Manual controls are hold-to-move. Conflicting input cancels movement. */
static inline enum HookliftCommand hooklift_telescope_command(bool extend, bool retract) {
    if (extend == retract)
        return HOOKLIFT_HOLD;
    return extend ? HOOKLIFT_TELESCOPE_EXTEND : HOOKLIFT_TELESCOPE_RETRACT;
}

static inline struct HookliftHostState hooklift_host_state(struct HookliftHostSnapshot snapshot) {
    const bool has_container = snapshot.container_id != 0;
    const bool coupled = has_container && snapshot.owner_truck_id == snapshot.truck_id;
    const struct HookliftHostState state = {
        .truck_parked = snapshot.parked,
        .container_coupled = coupled,
        .container_supported = coupled && snapshot.supported,
        .pickup_aligned = has_container && !snapshot.owner_truck_id &&
                          snapshot.aligned && snapshot.supported,
        .container_locked = coupled && snapshot.locked,
        .container_seated = coupled && snapshot.seated,
        .telescope_blocks_automatic = snapshot.telescope.move_pending ||
                                     snapshot.telescope.off_automatic_path,
    };
    return state;
}

static inline bool hooklift_telescope_target(
    struct HookliftMotion motion,
    struct HookliftHostSnapshot snapshot,
    struct HookliftHostState state,
    enum HookliftCommand command,
    float seconds,
    float *target_m
) {
    const struct HookliftTelescopeSnapshot axis = snapshot.telescope;
    if (!snapshot.parked || snapshot.locked || motion.tip != 0.f ||
        !axis.pto_enabled || !axis.pressure_available || !axis.manual_motion_allowed ||
        axis.automatic_motion_active || axis.move_pending ||
        (state.container_coupled && !state.container_supported))
        return false;
    if (!(seconds > 0.f) || !isfinite(seconds) || !isfinite(axis.length_m) ||
        !isfinite(axis.clear_min_m) || !isfinite(axis.clear_max_m) ||
        !(axis.available_rate_mps > 0.f) || !isfinite(axis.available_rate_mps))
        return false;
    const float minimum_m = fmaxf(HOOKLIFT_JIB_MIN_M, axis.clear_min_m);
    const float maximum_m = fminf(HOOKLIFT_JIB_MAX_M, axis.clear_max_m);
    if (axis.length_m < minimum_m || axis.length_m > maximum_m)
        return false;

    const bool extend = command == HOOKLIFT_TELESCOPE_EXTEND;
    const float limit_m = extend ? maximum_m : minimum_m;
    const float distance_m = fminf(seconds * axis.available_rate_mps,
                                  fabsf(limit_m - axis.length_m));
    *target_m = extend ? fminf(axis.length_m + distance_m, limit_m)
                       : fmaxf(axis.length_m - distance_m, limit_m);
    return *target_m != axis.length_m;
}

/* The adapter applies a request only if the authoritative container still has
   the expected owner and revision. Apply body/constraint and ownership changes
   together, preserving the same body, empty mass and cargo under container_id.
   Couple the hook constraint at the live pickup anchor. Unlock by switching
   from transport locks to the hook constraint before moving the arm. Release
   the constraint only after terrain supports the body. Feed back the committed
   snapshot on the next tick before advancing the linkage. A telescope request
   additionally compares the measured length and rechecks its collision
   envelope. Only the host updates length after applying the joint movement.
   Bump the revision when the arm pose or swept envelope changes. Automatic
   movement and driving wait until the joint is back on the automatic path. */
static inline struct HookliftTransferRequest hooklift_host_tick(
    struct HookliftMotion *motion,
    struct HookliftHostSnapshot snapshot,
    enum HookliftCommand command,
    float seconds
) {
    struct HookliftTransferRequest request = {0};
    if (!snapshot.truck_id)
        return request;

    const struct HookliftHostState state = hooklift_host_state(snapshot);
    const unsigned features = hooklift_body_features(snapshot);
    const bool operate_extra = features && snapshot.parked &&
        motion->transfer == 0.f && motion->tip == 0.f &&
        !snapshot.telescope.move_pending && !snapshot.telescope.automatic_motion_active;
    if (command == HOOKLIFT_TELESCOPE_EXTEND || command == HOOKLIFT_TELESCOPE_RETRACT) {
        float target_m;
        if (hooklift_telescope_target(*motion, snapshot, state, command, seconds, &target_m)) {
            request.action = HOOKLIFT_MOVE_TELESCOPE;
            request.expected_telescope_length_m = snapshot.telescope.length_m;
            request.telescope_target_m = target_m;
        }
    } else if (command == HOOKLIFT_OPEN_TAILGATE || command == HOOKLIFT_CLOSE_TAILGATE) {
        const bool open = command == HOOKLIFT_OPEN_TAILGATE;
        if (operate_extra && (features & HOOKLIFT_FEATURE_TAILGATE) && open != snapshot.tailgate_open) {
            request.action = HOOKLIFT_SET_TAILGATE;
            request.body_extra_enabled = open;
        }
    } else if (command == HOOKLIFT_SECURE_FLATBED_LOAD || command == HOOKLIFT_RELEASE_FLATBED_LOAD) {
        const bool secure = command == HOOKLIFT_SECURE_FLATBED_LOAD;
        if (operate_extra && (features & HOOKLIFT_FEATURE_LOAD_SECUREMENT) && secure != snapshot.load_secured) {
            request.action = HOOKLIFT_SET_LOAD_SECUREMENT;
            request.body_extra_enabled = secure;
        }
    } else if ((command != HOOKLIFT_TIP && command != HOOKLIFT_LOWER_TIP) ||
               (features & HOOKLIFT_FEATURE_TIP)) {
        request.action = hooklift_step(motion, state, command, seconds);
    }
    if (request.action != HOOKLIFT_NO_ACTION) {
        request.truck_id = snapshot.truck_id;
        request.container_id = snapshot.container_id;
        request.expected_owner_truck_id = snapshot.owner_truck_id;
        request.expected_revision = snapshot.revision;
        request.expected_locked = snapshot.locked;
        request.expected_body_kind = snapshot.body_kind;
    }
    return request;
}

enum HookliftControlMode {
    HOOKLIFT_CONTROL_DRIVE,
    HOOKLIFT_CONTROL_HOOKLIFT,
    HOOKLIFT_CONTROL_BODY
};

struct HookliftControlInput {
    bool select_mode; /* One tick per cockpit selection or bound control press. */
    enum HookliftControlMode requested_mode;
    bool has_focus;
    bool drive_input_diverted; /* Confirmed by the drivetrain for this truck and tick. */
    bool hydraulic_operation_pending; /* A previous request has yet to settle. */
    bool forward;
    bool reverse;
    bool left;
    bool right;
};

struct HookliftControls {
    enum HookliftControlMode mode;
    uint64_t truck_id;
    uint64_t container_id;
    enum HookliftBodyKind body_kind;
    bool armed;
};

struct HookliftControlResult {
    enum HookliftControlMode mode;
    bool request_drive_input_diversion;
    bool drive_controls_allowed;
    bool hydraulics_armed;
    struct HookliftTransferRequest request;
};

static inline enum HookliftCommand hooklift_control_command(
    enum HookliftControlMode mode,
    struct HookliftControlInput input,
    struct HookliftHostState host,
    unsigned features
) {
    /* Ignore ambiguous input, including controls on different axes. */
    if (input.forward + input.reverse + input.left + input.right != 1)
        return HOOKLIFT_HOLD;
    if (mode == HOOKLIFT_CONTROL_HOOKLIFT) {
        if (input.forward)
            return HOOKLIFT_SET_DOWN;
        if (input.reverse)
            return host.container_coupled || host.pickup_aligned
                ? HOOKLIFT_PICK_UP : HOOKLIFT_STOW_EMPTY;
        return hooklift_telescope_command(input.right, input.left);
    }
    if (mode != HOOKLIFT_CONTROL_BODY)
        return HOOKLIFT_HOLD;
    if (features & HOOKLIFT_FEATURE_TIP) {
        if (input.forward)
            return HOOKLIFT_TIP;
        if (input.reverse)
            return HOOKLIFT_LOWER_TIP;
        return input.right ? HOOKLIFT_OPEN_TAILGATE : HOOKLIFT_CLOSE_TAILGATE;
    }
    if ((features & HOOKLIFT_FEATURE_LOAD_SECUREMENT) && (input.left || input.right))
        return input.right ? HOOKLIFT_SECURE_FLATBED_LOAD : HOOKLIFT_RELEASE_FLATBED_LOAD;
    return HOOKLIFT_HOLD;
}

/* The adapter enforces drive_controls_allowed before delivering any drive
   controls, including while capture changes hands. Input and snapshot must
   describe the same live truck. A diverted tick may send at most one request
   to the existing host; async adapters report it pending until it settles. */
static inline struct HookliftControlResult hooklift_controls_tick(
    struct HookliftControls *controls,
    struct HookliftMotion *motion,
    struct HookliftHostSnapshot snapshot,
    struct HookliftControlInput input,
    float seconds
) {
    struct HookliftControlResult result = {0};
    const bool truck_changed = controls->truck_id != snapshot.truck_id;
    if (truck_changed) {
        *controls = (struct HookliftControls){.truck_id = snapshot.truck_id};
    }
    if (!snapshot.truck_id)
        return result;

    const struct HookliftHostState host = hooklift_host_state(snapshot);
    const unsigned features = hooklift_body_features(snapshot);
    const bool neutral = !input.forward && !input.reverse && !input.left && !input.right;
    const bool settled = !input.hydraulic_operation_pending &&
                         !snapshot.telescope.automatic_motion_active;
    const bool drive_safe = settled && hooklift_can_drive(*motion, host) &&
                            (!host.container_coupled || host.container_seated);
    const bool target_changed = controls->container_id != snapshot.container_id ||
        (controls->mode == HOOKLIFT_CONTROL_BODY && controls->body_kind != snapshot.body_kind);
    controls->container_id = snapshot.container_id;
    controls->body_kind = snapshot.body_kind;

    if (input.select_mode && input.has_focus &&
        input.requested_mode != controls->mode &&
        ((input.requested_mode == HOOKLIFT_CONTROL_DRIVE && drive_safe) ||
         (snapshot.parked &&
          (input.requested_mode == HOOKLIFT_CONTROL_HOOKLIFT ||
           (input.requested_mode == HOOKLIFT_CONTROL_BODY && features))))) {
        controls->mode = input.requested_mode;
        controls->armed = false;
    }

    result.mode = controls->mode;
    result.request_drive_input_diversion = controls->mode != HOOKLIFT_CONTROL_DRIVE;
    if (!result.request_drive_input_diversion) {
        if (!input.has_focus || !drive_safe || input.drive_input_diverted)
            controls->armed = false;
        else if (neutral)
            controls->armed = true;
        result.drive_controls_allowed = controls->armed;
        return result;
    }

    if (!input.has_focus || !snapshot.parked || !input.drive_input_diverted ||
        (controls->mode == HOOKLIFT_CONTROL_BODY && !features)) {
        controls->armed = false;
        return result;
    }
    if (target_changed)
        controls->armed = false;
    if (!controls->armed) {
        controls->armed = neutral;
        result.hydraulics_armed = controls->armed;
        return result;
    }
    result.hydraulics_armed = true;
    if (settled && seconds > 0.f && isfinite(seconds))
        result.request = hooklift_host_tick(motion, snapshot,
            hooklift_control_command(controls->mode, input, host, features), seconds);
    return result;
}

#endif
