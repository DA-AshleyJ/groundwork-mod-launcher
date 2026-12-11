#include "crane_rigging_01410.h"

#include <math.h>
#include <string.h>

#include "crane_mechanics_01410.h"

int GroundworkCraneReadPose(const void *world, const void *record, CranePose *pose);

/* Donor LTM1050.i3d hookNode (node 450) in stowed glTF model metres. This
   is the anchor in the curved saddle, below the rotating sheave block. */
static const CranePoint hook_saddle = {.0039630f, 1.1450768f, 5.6951289f};

enum {
    RIGGING_STATE = 0x1208,
    LIFT_TARGET_PRESENT = 0x00, LIFT_TARGET = 0x08,
    ROPE_OWNER_PRESENT = 0x20, ROPE_OWNER = 0x28,
    ROPE_SPAN = 0x1fc, SLING_SPAN = 0x238,
    ROPE_DEPLOYED = 0x25c, LIFT_DIRECT = 0x25e, ROPE_OWNER_KIND = 0x25f,
    VEHICLE_LIST = 0x2e50, VEHICLE_COUNT = 0x2e58, WORLD_FRAME = 0x3168,
    VEHICLE_STRIDE = 0x620,
    CRANE_CARRIER_KIND = 20,
};

typedef struct {
    const unsigned char *state;
    uint64_t owner;
    float span;
} OwnedLift;

typedef struct {
    const unsigned char *state;
    uint64_t owner, target, frame;
    float initial_sling, initial_span, current_sling;
} DirectSling;

static __declspec(thread) OwnedLift owned_lift;
static __declspec(thread) DirectSling direct_sling;

static uint64_t read_u64(const unsigned char *address)
{
    uint64_t value;
    memcpy(&value, address, sizeof(value));
    return value;
}

static int transform_point(CranePoint point, const float rotation[4], CranePoint translation,
                           CranePoint *result)
{
    const float squared = rotation[0] * rotation[0] + rotation[1] * rotation[1] +
                          rotation[2] * rotation[2] + rotation[3] * rotation[3];
    if (!(squared > 0.0f) || !isfinite(squared))
        return 0;

    const float scale = 1.0f / sqrtf(squared);
    const float qx = rotation[0] * scale, qy = rotation[1] * scale;
    const float qz = rotation[2] * scale, qw = rotation[3] * scale;
    const float tx = 2.0f * (qy * point.z - qz * point.y);
    const float ty = 2.0f * (qz * point.x - qx * point.z);
    const float tz = 2.0f * (qx * point.y - qy * point.x);
    *result = (CranePoint){
        point.x + qw * tx + qy * tz - qz * ty + translation.x,
        point.y + qw * ty + qz * tx - qx * tz + translation.y,
        point.z + qw * tz + qx * ty - qy * tx + translation.z,
    };
    return isfinite(result->x) && isfinite(result->y) && isfinite(result->z);
}

static int saddle_position(const CranePose *pose, CranePoint *result)
{
    return transform_point(hook_saddle, pose->hook.rotation, pose->hook.translation, result);
}

static int read_anchor(const void *world, const void *record, TaggedPoint *out,
                       NativeCarrierPose carrier_pose, int hook)
{
    CranePose pose;
    if (out == NULL || carrier_pose == NULL || !GroundworkCraneReadPose(world, record, &pose))
        return 0;

    CranePoint point = pose.boom_tip;
    if (hook && !saddle_position(&pose, &point))
        return 0;

    _Alignas(16) float carrier[8] = {0};
    carrier_pose(carrier, record);
    CranePoint anchor;
    if (!transform_point(point, carrier, (CranePoint){carrier[4], carrier[5], carrier[6]}, &anchor))
        return 0;
    *out = (TaggedPoint){1, anchor.x, anchor.y, anchor.z};
    return 1;
}

__declspec(dllexport) int GroundworkCraneReadLiftTip(const void *world, const void *record,
                                                    TaggedPoint *out, NativeCarrierPose carrier_pose)
{
    return read_anchor(world, record, out, carrier_pose, 0);
}

__declspec(dllexport) int GroundworkCraneReadLiftHook(const void *world, const void *record,
                                                     TaggedPoint *out, NativeCarrierPose carrier_pose)
{
    return read_anchor(world, record, out, carrier_pose, 1);
}

static float span_length(CranePoint tip, CranePoint block)
{
    const float x = tip.x - block.x, y = tip.y - block.y, z = tip.z - block.z;
    return sqrtf(x * x + y * y + z * z);
}

__declspec(dllexport) float GroundworkCraneReadLiftLength(const void *world, const void *record)
{
    CranePose pose;
    CranePoint saddle;
    if (!GroundworkCraneReadPose(world, record, &pose) || !saddle_position(&pose, &saddle))
        return -1.0f;
    /* The native direct-lift constraint ends where the load is attached. */
    const float length = span_length(pose.boom_tip, saddle);
    return isfinite(length) ? length : -1.0f;
}

static int has_deployed_owner(const unsigned char *state)
{
    return state[ROPE_DEPLOYED] == 1 && state[ROPE_OWNER_KIND] == CRANE_CARRIER_KIND &&
           read_u64(state + ROPE_OWNER_PRESENT) == 1;
}

static void update_direct_sling(unsigned char *state, uint64_t owner, uint64_t frame, float span)
{
    if (state[LIFT_DIRECT] != 1 || read_u64(state + LIFT_TARGET_PRESENT) != 1) {
        direct_sling = (DirectSling){0};
        return;
    }

    const uint64_t target = read_u64(state + LIFT_TARGET);
    const int rewound = frame < direct_sling.frame && direct_sling.frame - frame > 8;
    if (direct_sling.initial_sling <= 0 || owner != direct_sling.owner ||
        target != direct_sling.target || rewound) {
        float initial_sling;
        memcpy(&initial_sling, state + SLING_SPAN, sizeof(initial_sling));
        direct_sling = (DirectSling){0};
        if (isfinite(initial_sling) && initial_sling > 0.0f)
            direct_sling = (DirectSling){state, owner, target, frame, initial_sling, span,
                                         initial_sling};
        return;
    }

    if (frame > direct_sling.frame)
        direct_sling.frame = frame;
    direct_sling.state = state;
    const float minimum = fminf(0.05f, direct_sling.initial_sling);
    const float sling = fmaxf(minimum, direct_sling.initial_sling + (span - direct_sling.initial_span));
    if (isfinite(sling)) {
        direct_sling.current_sling = sling;
        memcpy(state + SLING_SPAN, &sling, sizeof(sling));
    }
}

__declspec(dllexport) int GroundworkCraneSolveLiftTip(void *world, const void *record, TaggedPoint *out,
                                                     NativeCarrierPose carrier_pose)
{
    owned_lift = (OwnedLift){0};
    if (world == NULL || !GroundworkCraneReadLiftTip(world, record, out, carrier_pose)) {
        direct_sling = (DirectSling){0};
        return 0;
    }

    unsigned char *bytes = world;
    unsigned char *state = bytes + RIGGING_STATE;
    if (!has_deployed_owner(state)) {
        direct_sling = (DirectSling){0};
        return 1;
    }

    const uint64_t owner = read_u64(state + ROPE_OWNER);
    const uintptr_t fleet = (uintptr_t)read_u64(bytes + VEHICLE_LIST);
    const uintptr_t address = (uintptr_t)record;
    if (owner >= read_u64(bytes + VEHICLE_COUNT) || fleet == 0 || address < fleet ||
        (address - fleet) % VEHICLE_STRIDE != 0 || (address - fleet) / VEHICLE_STRIDE != owner) {
        direct_sling = (DirectSling){0};
        return 1;
    }

    const float span = GroundworkCraneReadLiftLength(world, record);
    if (span >= 0.0f) {
        memcpy(state + ROPE_SPAN, &span, sizeof(span));
        owned_lift = (OwnedLift){state, owner, span};
        update_direct_sling(state, owner, read_u64(bytes + WORLD_FRAME), span);
    } else {
        direct_sling = (DirectSling){0};
    }
    return 1;
}

__declspec(dllexport) float GroundworkCraneOwnedSlingLength(const void *rigging_state)
{
    if (rigging_state == NULL || direct_sling.state != rigging_state ||
        direct_sling.initial_sling <= 0.0f)
        return -1.0f;

    const unsigned char *state = rigging_state;
    if (!has_deployed_owner(state) || state[LIFT_DIRECT] != 1 ||
        read_u64(state + ROPE_OWNER) != direct_sling.owner ||
        read_u64(state + LIFT_TARGET_PRESENT) != 1 ||
        read_u64(state + LIFT_TARGET) != direct_sling.target) {
        direct_sling = (DirectSling){0};
        return -1.0f;
    }
    return direct_sling.current_sling;
}

__declspec(dllexport) float GroundworkCraneOwnedLiftLength(const void *rigging_state)
{
    if (rigging_state == NULL || owned_lift.state != rigging_state)
        return -1.0f;

    const unsigned char *state = rigging_state;
    if (has_deployed_owner(state) && read_u64(state + ROPE_OWNER) == owned_lift.owner)
        return owned_lift.span;

    owned_lift = (OwnedLift){0};
    return -1.0f;
}
