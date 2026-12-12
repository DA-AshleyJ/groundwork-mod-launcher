#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#include <math.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#include "crane_mechanics_01410.h"

int GroundworkCraneReadPose(const void *world, const void *record, CranePose *pose);

enum {
    ON_FOOT = 0x100c, FLEET = 0x2e50, COUNT = 0x2e58, FRAME = 0x3168, CAMERA_MODE = 0x31b3,
    RECORD_BYTES = 0x620, RECORD_KIND = 0x616, DR64 = 20, NATIVE_CABIN = 2,
};

typedef struct {
    float chassis_rotation[4];
    CranePoint eye;
    float view_rotation[4];
} CraneOperatorView;

_Static_assert(offsetof(CraneOperatorView, eye) == 16, "Camera eye ABI changed");
_Static_assert(offsetof(CraneOperatorView, view_rotation) == 28, "Camera rotation ABI changed");

typedef struct {
    uint64_t slot;
    uint64_t id;
    uint64_t frame;
} CraneCabSelection;

/* Donor operator eye in stowed model metres. The front driver still uses the
   existing native Cabin placement. */
static const CranePoint operator_eye = {.84807f, 3.45793f, -1.75032f};
static SRWLOCK selection_lock = SRWLOCK_INIT;
static CraneCabSelection selected;

static uint64_t u64(const unsigned char *address)
{
    uint64_t value;
    memcpy(&value, address, sizeof(value));
    return value;
}

static int read_identity(const unsigned char *world, const unsigned char *record,
                         CraneCabSelection *identity)
{
    static const char prefix[] = "runtime-spawn-";
    static const char suffix[] = "-liebherr-ltm1050";
    const unsigned head = sizeof(prefix) - 1, tail = sizeof(suffix) - 1;
    if (world == NULL || record == NULL || world[ON_FOOT] != 0)
        return 0;
    const uintptr_t fleet = (uintptr_t)u64(world + FLEET);
    const uintptr_t address = (uintptr_t)record;
    if (fleet == 0 || address < fleet || (address - fleet) % RECORD_BYTES != 0)
        return 0;
    const uint64_t slot = (address - fleet) / RECORD_BYTES;
    if (slot >= u64(world + COUNT) || record[RECORD_KIND] != DR64)
        return 0;

    const unsigned char *name = (const unsigned char *)(uintptr_t)u64(record + 8);
    const uint64_t length = u64(record + 0x10);
    if (name == NULL || length <= head + tail || length > head + tail + 20 ||
        memcmp(name, prefix, head) != 0 || memcmp(name + length - tail, suffix, tail) != 0)
        return 0;
    uint64_t identity_hash = 0xcbf29ce484222325;
    for (uint64_t i = 0; i < length; ++i) {
        if (i >= head && i < length - tail && (name[i] < '0' || name[i] > '9'))
            return 0;
        identity_hash = (identity_hash ^ name[i]) * UINT64_C(0x100000001b3);
    }
    *identity = (CraneCabSelection){slot, identity_hash, u64(world + FRAME)};
    return 1;
}

static int is_selected(const CraneCabSelection *identity)
{
    /* The sim and render snapshots can differ by a few frames. Only a
       genuine backwards session restart invalidates this in-memory view. */
    return selected.slot == identity->slot && selected.id == identity->id &&
           (identity->frame >= selected.frame || selected.frame - identity->frame <= 8);
}

__declspec(dllexport) int GroundworkCraneCycleOperatorCab(const void *world, const void *record,
                                                         uint32_t current_mode)
{
    CraneCabSelection identity;
    if (!read_identity(world, record, &identity))
        return 0;
    AcquireSRWLockExclusive(&selection_lock);
    const int enter = current_mode == NATIVE_CABIN && !is_selected(&identity);
    selected = enter ? identity : (CraneCabSelection){0};
    ReleaseSRWLockExclusive(&selection_lock);
    return enter;
}

/* The camera editor asks which seat the native view just selected. This
   query must never cycle the camera, change the pose or consume input. */
__declspec(dllexport) int GroundworkCraneOperatorSelected(const void *world, const void *record)
{
    CraneCabSelection identity;
    if (!read_identity(world, record, &identity) ||
        ((const unsigned char *)world)[CAMERA_MODE] != NATIVE_CABIN)
        return 0;
    AcquireSRWLockShared(&selection_lock);
    const int active = is_selected(&identity);
    ReleaseSRWLockShared(&selection_lock);
    return active;
}

__declspec(dllexport) int GroundworkCraneReadOperatorView(const void *world, const void *record,
                                                         CraneOperatorView *view)
{
    CraneCabSelection identity;
    if (view == NULL || !read_identity(world, record, &identity) ||
        ((const unsigned char *)world)[CAMERA_MODE] != NATIVE_CABIN)
        return 0;
    AcquireSRWLockExclusive(&selection_lock);
    const int active = is_selected(&identity);
    if (active && identity.frame > selected.frame)
        selected.frame = identity.frame;
    else if (identity.frame < selected.frame && selected.frame - identity.frame > 8)
        selected = (CraneCabSelection){0};
    ReleaseSRWLockExclusive(&selection_lock);
    if (!active)
        return 0;

    view->eye = operator_eye;
    memcpy(view->view_rotation, view->chassis_rotation, sizeof(view->view_rotation));
    CranePose pose;
    if (!GroundworkCraneReadPose(world, record, &pose))
        return 1;

    const float s = pose.deck.rotation[1], c = pose.deck.rotation[3];
    const float cosine = c * c - s * s, sine = 2 * s * c;
    const CranePoint t = pose.deck.translation;
    /* Native Cabin will rotate this vector by chassis × deck. Pre-rotate
       the deck translation so the final eye is chassis × (deck × eye + t). */
    view->eye.x += cosine * t.x - sine * t.z;
    view->eye.y += t.y;
    view->eye.z += sine * t.x + cosine * t.z;
    const float *q = view->chassis_rotation;
    view->view_rotation[0] = q[0] * c - q[2] * s;
    view->view_rotation[1] = q[1] * c + q[3] * s;
    view->view_rotation[2] = q[2] * c + q[0] * s;
    view->view_rotation[3] = q[3] * c - q[1] * s;

    /* Undo the common deck yaw to read the live luff. Follow 0–70 degrees
       of boom travel with 0–8 degrees of upward cab pitch. */
    const float *boom = pose.boom.rotation;
    const float half_luff = atan2f(s * boom[2] - c * boom[0], c * boom[3] + s * boom[1]);
    const float half_pitch = fminf(.0698131701f, fmaxf(0, half_luff * (8.0f / 70.0f)));
    const float pitch_s = sinf(half_pitch), pitch_c = cosf(half_pitch);
    const float pitch_cosine = pitch_c * pitch_c - pitch_s * pitch_s;
    const float pitch_sine = 2 * pitch_s * pitch_c;

    /* Native Cabin uses the same basis for its eye and for relative look.
       Counter-rotate only the eye to keep it fixed to the operator's seat. */
    const float eye_y = view->eye.y, eye_z = view->eye.z;
    view->eye.y = pitch_cosine * eye_y - pitch_sine * eye_z;
    view->eye.z = pitch_sine * eye_y + pitch_cosine * eye_z;
    const float x = view->view_rotation[0], y = view->view_rotation[1];
    const float z = view->view_rotation[2], w = view->view_rotation[3];
    view->view_rotation[0] = x * pitch_c - w * pitch_s;
    view->view_rotation[1] = y * pitch_c - z * pitch_s;
    view->view_rotation[2] = z * pitch_c + y * pitch_s;
    view->view_rotation[3] = w * pitch_c + x * pitch_s;
    return 1;
}
