#define GWS_MOD_API_BUILD
#include "groundwork_mod_api.h"
#include "../NativePTO/hooklift_host.h"

#include <stdlib.h>
#include <math.h>

struct GwsHooklift {
    uint64_t truck_id;
    struct HookliftControls controls;
};

_Static_assert(sizeof(GwsHookliftSnapshot) == 72, "snapshot ABI");
_Static_assert(sizeof(GwsHookliftInput) == 20, "input ABI");
_Static_assert(sizeof(GwsHookliftOutput) == 88, "output ABI");

static bool set(uint32_t flags, uint32_t flag) {
    return (flags & flag) != 0;
}

static bool phase_valid(float phase) {
    return isfinite(phase) && phase >= 0.f && phase <= 1.f;
}

uint32_t gws_mod_api_version(void) {
    return GWS_MOD_API_V1;
}

int32_t gws_hooklift_transfer_pose_v1(
    const GwsHookliftTransferSample *samples, uint32_t count, float measured_phase,
    GwsHookliftTransferSample *pose) {
    if (!samples || !pose || count < 2 || count > 4096 || !phase_valid(measured_phase) ||
        samples[0].phase != 0.f || samples[count-1].phase != 1.f)
        return GWS_INVALID_ARGUMENT;
    uint32_t lower = 0, upper = count-1;
    while (upper-lower > 1) {
        const uint32_t i = lower + (upper-lower)/2;
        if (samples[i].phase < measured_phase)
            lower = i;
        else
            upper = i;
    }
    const GwsHookliftTransferSample a = samples[lower], b = samples[upper];
    if (!phase_valid(a.phase) || !phase_valid(b.phase) || a.phase > measured_phase ||
        b.phase < measured_phase || a.phase >= b.phase ||
        !isfinite(a.clip_time_s) || !isfinite(b.clip_time_s) ||
        a.clip_time_s < 0.f || a.clip_time_s >= b.clip_time_s)
        return GWS_INVALID_ARGUMENT;
    const float fraction = (measured_phase-a.phase)/(b.phase-a.phase);
    GwsHookliftTransferSample result = {
        .phase = measured_phase,
        .clip_time_s = a.clip_time_s + (b.clip_time_s-a.clip_time_s)*fraction,
    };
    for (unsigned i=0; i<3; ++i) {
        result.roller_axle.xyz[i] = a.roller_axle.xyz[i] +
            (b.roller_axle.xyz[i]-a.roller_axle.xyz[i])*fraction;
        if (!isfinite(result.roller_axle.xyz[i]))
            return GWS_INVALID_ARGUMENT;
    }
    float dot = 0.f;
    for (unsigned i=0; i<4; ++i)
        dot += a.rotation_xyzw[i]*b.rotation_xyzw[i];
    float magnitude = 0.f;
    for (unsigned i=0; i<4; ++i) {
        const float end = dot < 0.f ? -b.rotation_xyzw[i] : b.rotation_xyzw[i];
        result.rotation_xyzw[i] = a.rotation_xyzw[i] + (end-a.rotation_xyzw[i])*fraction;
        magnitude += result.rotation_xyzw[i]*result.rotation_xyzw[i];
    }
    if (!isfinite(magnitude) || magnitude < .000001f)
        return GWS_INVALID_ARGUMENT;
    const float norm = sqrtf(magnitude);
    for (unsigned i=0; i<4; ++i)
        result.rotation_xyzw[i] /= norm;
    *pose = result;
    return GWS_OK;
}

int32_t gws_tipper_ram_pose_v1(
    const GwsPoint3 *hinge, const GwsPoint3 *lower_eye,
    const GwsPoint3 *stowed_upper_eye, float angle_rad, float stage_length_m,
    float minimum_overlap_m, GwsTipperRamPose *output) {
    if (!hinge || !lower_eye || !stowed_upper_eye || !output ||
        !isfinite(angle_rad) || !isfinite(stage_length_m) ||
        !isfinite(minimum_overlap_m) || minimum_overlap_m <= 0.f ||
        stage_length_m <= minimum_overlap_m)
        return GWS_INVALID_ARGUMENT;

    const float y = stowed_upper_eye->xyz[1] - hinge->xyz[1];
    const float z = stowed_upper_eye->xyz[2] - hinge->xyz[2];
    const float c = cosf(angle_rad);
    const float s = sinf(angle_rad);
    GwsTipperRamPose pose = {
        .lower_eye = *lower_eye,
        .upper_eye = {{stowed_upper_eye->xyz[0], hinge->xyz[1] + c*y - s*z,
                       hinge->xyz[2] + s*y + c*z}},
        .stage_length_m = stage_length_m,
    };
    float squared_length = 0.f;
    for (unsigned i = 0; i < 3; ++i) {
        pose.axis.xyz[i] = pose.upper_eye.xyz[i] - pose.lower_eye.xyz[i];
        squared_length += pose.axis.xyz[i] * pose.axis.xyz[i];
    }
    const float length = sqrtf(squared_length);
    const float extension = (length - stage_length_m) / 3.f;
    if (!isfinite(length) || extension < 0.f ||
        extension > stage_length_m - minimum_overlap_m)
        return GWS_INVALID_ARGUMENT;

    for (unsigned i = 0; i < 3; ++i)
        pose.axis.xyz[i] /= length;
    for (unsigned i = 1; i < 4; ++i)
        pose.stage_start_m[i] = extension * (float)i;
    *output = pose;
    return GWS_OK;
}

GwsHooklift *gws_hooklift_create_v1(uint64_t truck_id) {
    if (!truck_id)
        return NULL;
    GwsHooklift *context = calloc(1, sizeof *context);
    if (context)
        context->truck_id = truck_id;
    return context;
}

void gws_hooklift_destroy_v1(GwsHooklift *context) {
    free(context);
}

static uint32_t api_mode(enum HookliftControlMode mode) {
    switch (mode) {
        case HOOKLIFT_CONTROL_HOOKLIFT: return GWS_HOOKLIFT;
        case HOOKLIFT_CONTROL_BODY: return GWS_BODY;
        default: return GWS_DRIVE;
    }
}

static uint32_t api_action(enum HookliftAction action) {
    switch (action) {
        case HOOKLIFT_RELEASE_CONTAINER: return GWS_RELEASE_BODY;
        case HOOKLIFT_COUPLE_CONTAINER: return GWS_COUPLE_BODY;
        case HOOKLIFT_UNLOCK_TRANSPORT: return GWS_UNLOCK_BODY;
        case HOOKLIFT_LOCK_TRANSPORT: return GWS_LOCK_BODY;
        case HOOKLIFT_MOVE_TELESCOPE: return GWS_MOVE_JIB;
        case HOOKLIFT_SET_TAILGATE: return GWS_SET_TAILGATE;
        case HOOKLIFT_SET_LOAD_SECUREMENT: return GWS_SET_LOAD_SECUREMENT;
        default: return GWS_NO_ACTION;
    }
}

static bool snapshot_valid(const GwsHookliftSnapshot *s) {
    const uint32_t state_mask = (GWS_JIB_OFF_PATH << 1) - 1u;
    return s->truck_id &&
        (s->body_id || (!s->owner_id && s->body_kind == GWS_BODY_UNKNOWN)) &&
        s->body_kind <= GWS_FLATBED &&
        (!set(s->state_flags, GWS_LOCKED) ||
         (s->owner_id && set(s->state_flags, GWS_SEATED))) &&
        !(s->state_flags & ~state_mask) &&
        phase_valid(s->lift_phase) && phase_valid(s->tip_phase) &&
        isfinite(s->jib_m) && isfinite(s->safe_jib_min_m) && isfinite(s->safe_jib_max_m) &&
        isfinite(s->jib_rate_mps) && s->jib_rate_mps >= 0.f &&
        (!set(s->state_flags, GWS_JIB_MANUAL) ||
         (s->safe_jib_min_m <= s->jib_m && s->jib_m <= s->safe_jib_max_m));
}

static enum HookliftBodyKind host_body_kind(uint32_t kind) {
    if (kind == GWS_BULK_TIPPER)
        return HOOKLIFT_BODY_BULK_TIPPER;
    if (kind == GWS_FLATBED)
        return HOOKLIFT_BODY_FLATBED;
    return HOOKLIFT_BODY_UNKNOWN;
}

int32_t gws_hooklift_profiles_v1(const GwsHookliftSnapshot *s, uint32_t *profiles) {
    if (!profiles)
        return GWS_INVALID_ARGUMENT;
    *profiles = 0;
    if (!s)
        return GWS_INVALID_ARGUMENT;
    if (s->size != sizeof *s || s->abi_version != GWS_MOD_API_V1)
        return GWS_ABI_MISMATCH;
    if (!snapshot_valid(s))
        return GWS_INVALID_ARGUMENT;

    const struct HookliftHostSnapshot body = {
        .truck_id = s->truck_id, .container_id = s->body_id,
        .owner_truck_id = s->owner_id, .body_kind = host_body_kind(s->body_kind),
        .seated = set(s->state_flags, GWS_SEATED), .locked = set(s->state_flags, GWS_LOCKED),
    };
    const unsigned features = hooklift_body_features(body);
    *profiles = GWS_PROFILE_DRIVE | GWS_PROFILE_HOOKLIFT |
        ((features & HOOKLIFT_FEATURE_TIP) ? GWS_PROFILE_BULK_TIPPER : 0u) |
        ((features & HOOKLIFT_FEATURE_LOAD_SECUREMENT) ? GWS_PROFILE_FLATBED : 0u);
    return GWS_OK;
}

static bool request_valid(const GwsHooklift *context, const GwsHookliftSnapshot *s,
                          const GwsHookliftInput *i) {
    const uint32_t input_mask = (GWS_RIGHT << 1) - 1u;
    return context && context->truck_id == s->truck_id && snapshot_valid(s) &&
        !(i->flags & ~input_mask) &&
        (i->requested_mode <= GWS_BODY || i->requested_mode == GWS_KEEP_MODE) &&
        isfinite(i->elapsed_seconds) && i->elapsed_seconds >= 0.f;
}

int32_t gws_hooklift_commit_attachment_v1(
    const GwsHookliftSnapshot *s, const GwsHookliftOutput *proposal,
    GwsHookliftApplyAttachmentV1 apply, void *world) {
    if (!s || !proposal || !apply)
        return GWS_INVALID_ARGUMENT;
    if (s->size != sizeof *s || s->abi_version != GWS_MOD_API_V1 ||
        proposal->size != sizeof *proposal || proposal->abi_version != GWS_MOD_API_V1)
        return GWS_ABI_MISMATCH;
    if (!snapshot_valid(s))
        return GWS_INVALID_ARGUMENT;

    const bool locked = set(s->state_flags, GWS_LOCKED);
    if (!s->body_id || proposal->truck_id != s->truck_id ||
        proposal->body_id != s->body_id || proposal->expected_owner_id != s->owner_id ||
        proposal->expected_body_kind != s->body_kind ||
        proposal->expected_revision != s->revision || proposal->expected_locked != (uint32_t)locked ||
        (s->owner_id && s->owner_id != s->truck_id) ||
        !set(s->state_flags, GWS_PARKED) || s->tip_phase != 0.f ||
        !set(s->state_flags, GWS_PTO_ON) || !set(s->state_flags, GWS_PRESSURISED) ||
        (s->state_flags & (GWS_JIB_PENDING | GWS_JIB_OFF_PATH)))
        return GWS_ATTACHMENT_CONFLICT;

    const uint32_t constraint = !s->owner_id ? GWS_BODY_FREE :
        (locked ? GWS_BODY_TRANSPORT_LOCKED : GWS_BODY_ON_HOOK);
    GwsHookliftAttachment change = {
        .body_id = s->body_id,
        .expected_owner_id = s->owner_id,
        .next_owner_id = s->truck_id,
        .expected_revision = s->revision,
        .expected_constraint = constraint,
    };
    const bool on_ground = s->lift_phase == HOOKLIFT_GROUND_PHASE &&
                           set(s->state_flags, GWS_SUPPORTED);
    const bool seated = s->lift_phase == 0.f && set(s->state_flags, GWS_SEATED);
    switch (proposal->action) {
        case GWS_RELEASE_BODY:
            if (constraint != GWS_BODY_ON_HOOK || !on_ground)
                return GWS_ATTACHMENT_CONFLICT;
            change.next_owner_id = 0;
            change.next_constraint = GWS_BODY_FREE;
            break;
        case GWS_COUPLE_BODY:
            if (constraint != GWS_BODY_FREE || !on_ground || !set(s->state_flags, GWS_ALIGNED))
                return GWS_ATTACHMENT_CONFLICT;
            change.next_constraint = GWS_BODY_ON_HOOK;
            break;
        case GWS_UNLOCK_BODY:
            if (constraint != GWS_BODY_TRANSPORT_LOCKED || !seated)
                return GWS_ATTACHMENT_CONFLICT;
            change.next_constraint = GWS_BODY_ON_HOOK;
            break;
        case GWS_LOCK_BODY:
            if (constraint != GWS_BODY_ON_HOOK || !seated)
                return GWS_ATTACHMENT_CONFLICT;
            change.next_constraint = GWS_BODY_TRANSPORT_LOCKED;
            break;
        default:
            return GWS_INVALID_ARGUMENT;
    }
    return apply(world, &change);
}

int32_t gws_hooklift_tick_v1(GwsHooklift *context, const GwsHookliftSnapshot *s,
                            const GwsHookliftInput *i, GwsHookliftOutput *o) {
    if (!o || !i || !s)
        return GWS_INVALID_ARGUMENT;
    if (o->size != sizeof *o || o->abi_version != GWS_MOD_API_V1)
        return GWS_ABI_MISMATCH;
    *o = (GwsHookliftOutput){ .size = sizeof *o, .abi_version = GWS_MOD_API_V1 };
    if (s->size != sizeof *s || i->size != sizeof *i ||
        s->abi_version != GWS_MOD_API_V1 || i->abi_version != GWS_MOD_API_V1)
        return GWS_ABI_MISMATCH;
    if (!request_valid(context, s, i)) {
        if (context)
            context->controls.armed = false;
        return GWS_INVALID_ARGUMENT;
    }

    const uint32_t state = s->state_flags;
    const uint32_t input = i->flags;
    const struct HookliftHostSnapshot snapshot = {
        .truck_id = s->truck_id, .container_id = s->body_id,
        .owner_truck_id = s->owner_id, .revision = s->revision,
        .body_kind = host_body_kind(s->body_kind),
        .parked = set(state, GWS_PARKED), .supported = set(state, GWS_SUPPORTED),
        .aligned = set(state, GWS_ALIGNED), .seated = set(state, GWS_SEATED),
        .locked = set(state, GWS_LOCKED), .tailgate_open = set(state, GWS_TAILGATE_OPEN),
        .load_secured = set(state, GWS_LOAD_SECURED),
        .telescope = {
            .length_m = s->jib_m, .clear_min_m = s->safe_jib_min_m,
            .clear_max_m = s->safe_jib_max_m, .available_rate_mps = s->jib_rate_mps,
            .pto_enabled = set(state, GWS_PTO_ON), .pressure_available = set(state, GWS_PRESSURISED),
            .manual_motion_allowed = set(state, GWS_JIB_MANUAL),
            .automatic_motion_active = set(state, GWS_AUTO_ACTIVE),
            .move_pending = set(state, GWS_JIB_PENDING), .off_automatic_path = set(state, GWS_JIB_OFF_PATH)
        }
    };
    const struct HookliftControlInput controls = {
        .select_mode = i->requested_mode != GWS_KEEP_MODE,
        .requested_mode = i->requested_mode == GWS_HOOKLIFT ? HOOKLIFT_CONTROL_HOOKLIFT :
            i->requested_mode == GWS_BODY ? HOOKLIFT_CONTROL_BODY : HOOKLIFT_CONTROL_DRIVE,
        .has_focus = set(input, GWS_FOCUSED), .drive_input_diverted = set(input, GWS_DRIVE_DIVERTED),
        .hydraulic_operation_pending = set(input, GWS_COMMAND_PENDING),
        .forward = set(input, GWS_FORWARD), .reverse = set(input, GWS_REVERSE),
        .left = set(input, GWS_LEFT), .right = set(input, GWS_RIGHT)
    };
    /* A lapse in adapter updates must not advance past the last measured pose. */
    const float seconds = i->elapsed_seconds <= .10f ? i->elapsed_seconds : 0.f;
    struct HookliftMotion motion = { .transfer = s->lift_phase, .tip = s->tip_phase };
    const bool power = set(state, GWS_PTO_ON) && set(state, GWS_PRESSURISED);
    const struct HookliftControlResult mode = hooklift_controls_tick(
        &context->controls, &motion, snapshot, controls, power ? seconds : 0.f);
    if (!power && mode.request_drive_input_diversion)
        context->controls.armed = false;
    const unsigned features = hooklift_body_features(snapshot);
    const struct HookliftTransferRequest change = mode.request;
    o->mode = api_mode(mode.mode);
    o->flags = (mode.request_drive_input_diversion ? GWS_WANT_DRIVE_DIVERSION : 0u) |
        (mode.drive_controls_allowed ? GWS_ALLOW_DRIVE : 0u) |
        (mode.hydraulics_armed && power ? GWS_HYDRAULICS_ARMED : 0u);
    o->body_features = ((features & HOOKLIFT_FEATURE_TIP) ? GWS_CAN_TIP : 0u) |
        ((features & HOOKLIFT_FEATURE_TAILGATE) ? GWS_HAS_TAILGATE : 0u) |
        ((features & HOOKLIFT_FEATURE_LOAD_SECUREMENT) ? GWS_CAN_SECURE_LOAD : 0u);
    o->joint_targets = (motion.transfer != s->lift_phase ? GWS_ARM_TARGET : 0u) |
        (motion.tip != s->tip_phase ? GWS_TIP_TARGET : 0u) |
        (change.action == HOOKLIFT_MOVE_TELESCOPE ? GWS_JIB_TARGET : 0u);
    o->action = api_action(change.action);
    o->truck_id = s->truck_id;
    o->body_id = s->body_id;
    o->expected_owner_id = s->owner_id;
    o->expected_revision = s->revision;
    o->expected_body_kind = s->body_kind;
    o->expected_locked = snapshot.locked;
    o->body_extra_enabled = change.body_extra_enabled;
    o->lift_target = motion.transfer;
    o->tip_target = motion.tip;
    o->expected_jib_m = s->jib_m;
    o->jib_target_m = (o->joint_targets & GWS_JIB_TARGET) ? change.telescope_target_m : s->jib_m;
    return GWS_OK;
}
