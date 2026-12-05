#ifndef GROUNDWORK_MOD_API_H
#define GROUNDWORK_MOD_API_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#if defined(_WIN32) && defined(GWS_MOD_API_BUILD)
#define GWS_MOD_API __declspec(dllexport)
#elif defined(_WIN32)
#define GWS_MOD_API __declspec(dllimport)
#else
#define GWS_MOD_API
#endif

#define GWS_MOD_API_V1 1u

enum GwsResult {
    GWS_OK = 0, GWS_INVALID_ARGUMENT = -1, GWS_ABI_MISMATCH = -2,
    GWS_ATTACHMENT_CONFLICT = -3
};
enum GwsMode { GWS_DRIVE, GWS_HOOKLIFT, GWS_BODY, GWS_KEEP_MODE = 0xff };
enum GwsBody { GWS_BODY_UNKNOWN, GWS_BULK_TIPPER, GWS_FLATBED };

enum GwsHookliftStateFlag {
    GWS_PARKED = 1u << 0,
    GWS_SUPPORTED = 1u << 1,
    GWS_ALIGNED = 1u << 2,
    GWS_SEATED = 1u << 3,
    GWS_LOCKED = 1u << 4,
    GWS_TAILGATE_OPEN = 1u << 5,
    GWS_LOAD_SECURED = 1u << 6,
    GWS_PTO_ON = 1u << 7,
    GWS_PRESSURISED = 1u << 8,
    GWS_JIB_MANUAL = 1u << 9,
    GWS_AUTO_ACTIVE = 1u << 10,
    GWS_JIB_PENDING = 1u << 11,
    GWS_JIB_OFF_PATH = 1u << 12
};

enum GwsHookliftInputFlag {
    GWS_FOCUSED = 1u << 0,
    GWS_DRIVE_DIVERTED = 1u << 1,
    GWS_COMMAND_PENDING = 1u << 2,
    GWS_FORWARD = 1u << 3,
    GWS_REVERSE = 1u << 4,
    GWS_LEFT = 1u << 5,
    GWS_RIGHT = 1u << 6
};

enum GwsHookliftOutputFlag {
    GWS_WANT_DRIVE_DIVERSION = 1u << 0,
    GWS_ALLOW_DRIVE = 1u << 1,
    GWS_HYDRAULICS_ARMED = 1u << 2
};

enum GwsBodyFeature { GWS_CAN_TIP = 1u, GWS_HAS_TAILGATE = 2u, GWS_CAN_SECURE_LOAD = 4u };
enum GwsEquipmentProfile {
    GWS_PROFILE_DRIVE = 1u << 0,
    GWS_PROFILE_HOOKLIFT = 1u << 1,
    GWS_PROFILE_BULK_TIPPER = 1u << 2,
    GWS_PROFILE_FLATBED = 1u << 3
};
enum GwsJointTarget { GWS_ARM_TARGET = 1u, GWS_TIP_TARGET = 2u, GWS_JIB_TARGET = 4u };
enum GwsBodyAction {
    GWS_NO_ACTION,
    GWS_RELEASE_BODY,
    GWS_COUPLE_BODY,
    GWS_UNLOCK_BODY,
    GWS_LOCK_BODY,
    GWS_MOVE_JIB,
    GWS_SET_TAILGATE,
    GWS_SET_LOAD_SECUREMENT
};

typedef struct GwsHooklift GwsHooklift;

/* All IDs and measured state come from the adapter. A zero owner means an
   unattached body. A zero body means no body selected or mounted. */
#pragma pack(push, 8)
typedef struct {
    uint32_t size;
    uint32_t abi_version;
    uint64_t truck_id;
    uint64_t body_id;
    uint64_t owner_id;
    uint64_t revision;
    uint32_t body_kind;
    uint32_t state_flags;
    float lift_phase;
    float tip_phase;
    float jib_m;
    float safe_jib_min_m;
    float safe_jib_max_m;
    float jib_rate_mps;
} GwsHookliftSnapshot;

typedef struct {
    uint32_t size;
    uint32_t abi_version;
    uint32_t requested_mode;
    uint32_t flags;
    float elapsed_seconds;
} GwsHookliftInput;

typedef struct {
    uint32_t size;
    uint32_t abi_version;
    uint32_t mode;
    uint32_t flags;
    uint32_t body_features;
    uint32_t joint_targets;
    uint32_t action;
    uint32_t body_extra_enabled;
    uint64_t truck_id;
    uint64_t body_id;
    uint64_t expected_owner_id;
    uint64_t expected_revision;
    uint32_t expected_body_kind;
    uint32_t expected_locked;
    float lift_target;
    float tip_target;
    float jib_target_m;
    float expected_jib_m;
} GwsHookliftOutput;

enum GwsBodyConstraint { GWS_BODY_FREE, GWS_BODY_ON_HOOK, GWS_BODY_TRANSPORT_LOCKED };
typedef struct {
    uint64_t body_id;
    uint64_t expected_owner_id;
    uint64_t next_owner_id;
    uint64_t expected_revision;
    uint32_t expected_constraint;
    uint32_t next_constraint;
} GwsHookliftAttachment;
#pragma pack(pop)

GWS_MOD_API uint32_t gws_mod_api_version(void);
GWS_MOD_API GwsHooklift *gws_hooklift_create_v1(uint64_t truck_id);
GWS_MOD_API void gws_hooklift_destroy_v1(GwsHooklift *context);

/* Query the control dial from the current authoritative truck snapshot.
   A body profile is available only when this truck owns and locks it.
   Revalidate entity IDs and the revision when committing a selection. */
GWS_MOD_API int32_t gws_hooklift_profiles_v1(const GwsHookliftSnapshot *snapshot,
                                           uint32_t *profiles);

/* One caller per context, once per authoritative simulation tick. Initialise
   each size and ABI field before calling. The output proposes commands. The
   adapter commits them only against the matching snapshot, then reports the
   measured result next tick. It must gate propulsion with GWS_ALLOW_DRIVE. */
GWS_MOD_API int32_t gws_hooklift_tick_v1(GwsHooklift *context,
    const GwsHookliftSnapshot *snapshot, const GwsHookliftInput *input,
    GwsHookliftOutput *output);

/* Called after joint movement is applied. The adapter atomically compares
   the current revision and replaces the physical constraint on body_id.
   The body entity, pose, mass and cargo must stay with that ID. The callback
   returns GWS_OK after commit or GWS_ATTACHMENT_CONFLICT without a change. */
typedef int32_t (*GwsHookliftApplyAttachmentV1)(
    void *world, const GwsHookliftAttachment *change);
GWS_MOD_API int32_t gws_hooklift_commit_attachment_v1(
    const GwsHookliftSnapshot *current, const GwsHookliftOutput *proposal,
    GwsHookliftApplyAttachmentV1 apply, void *world);

/* A barrel plus three moving stages, along axis from stage_start_m[i].
   Use the measured tub angle and the detachable frame's local coordinates. */
typedef struct {
    float xyz[3];
} GwsPoint3;

typedef struct {
    float phase;
    float clip_time_s;
    GwsPoint3 roller_axle;
    float rotation_xyzw[4];
} GwsHookliftTransferSample;

/* All samples use +Y up, +Z forward and the carrier's local origin. Use
   clip_time_s for every coordinated arm track. Apply the roller axle pose
   only while the native hook constraint owns the body. */
GWS_MOD_API int32_t gws_hooklift_transfer_pose_v1(
    const GwsHookliftTransferSample *samples, uint32_t count, float measured_phase,
    GwsHookliftTransferSample *pose);

typedef struct {
    GwsPoint3 lower_eye;
    GwsPoint3 upper_eye;
    GwsPoint3 axis;
    float stage_start_m[4];
    float stage_length_m;
} GwsTipperRamPose;

GWS_MOD_API int32_t gws_tipper_ram_pose_v1(
    const GwsPoint3 *hinge, const GwsPoint3 *lower_eye,
    const GwsPoint3 *stowed_upper_eye, float angle_rad, float stage_length_m,
    float minimum_overlap_m, GwsTipperRamPose *output);

#ifdef __cplusplus
}
#endif
#endif
