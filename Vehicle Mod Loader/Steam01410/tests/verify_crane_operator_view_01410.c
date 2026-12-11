/* Test the DLL view ABI using the native world and fleet layouts. */
#include <assert.h>
#include <math.h>
#include <stdio.h>

#include "../crane_operator_cab_01410.c"

static int pose_ready;
static float luff_degrees;
static const float radians_per_degree = .01745329252f;

int GroundworkCraneReadPose(const void *world, const void *record, CranePose *pose)
{
    (void)world;
    (void)record;
    const float half_yaw = .7071067812f;
    const float s = -sinf(luff_degrees * radians_per_degree * .5f);
    const float c = cosf(luff_degrees * radians_per_degree * .5f);
    *pose = (CranePose){.deck = {{4, 0, -4}, {0, half_yaw, 0, half_yaw}},
                        .boom = {{0, 0, 0}, {half_yaw * s, half_yaw * c,
                                              -half_yaw * s, half_yaw * c}}};
    return pose_ready;
}

static void write64(unsigned char *target, uint64_t value)
{
    memcpy(target, &value, sizeof(value));
}

static void make_record(unsigned char *target, const char *name)
{
    write64(target + 8, (uintptr_t)name);
    write64(target + 0x10, strlen(name));
    target[RECORD_KIND] = DR64;
}

static int close_float(float a, float b)
{
    return fabsf(a - b) < .00001f;
}

static float dot(CranePoint a, CranePoint b)
{
    return a.x * b.x + a.y * b.y + a.z * b.z;
}

static CranePoint rotate_point(const float *q, CranePoint v)
{
    const CranePoint axis = {q[0], q[1], q[2]};
    const CranePoint cross = {axis.y * v.z - axis.z * v.y,
                              axis.z * v.x - axis.x * v.z,
                              axis.x * v.y - axis.y * v.x};
    const float scalar = q[3] * q[3] - dot(axis, axis);
    const float projected = 2 * dot(axis, v);
    return (CranePoint){scalar * v.x + projected * axis.x + 2 * q[3] * cross.x,
                        scalar * v.y + projected * axis.y + 2 * q[3] * cross.y,
                        scalar * v.z + projected * axis.z + 2 * q[3] * cross.z};
}

static void check_pitch(const unsigned char *world, const unsigned char *crane,
                        CraneOperatorView neutral, float luff, float expected)
{
    CraneOperatorView view = neutral;
    luff_degrees = luff;
    assert(GroundworkCraneReadOperatorView(world, crane, &view));
    const CranePoint baseline_eye = rotate_point(neutral.view_rotation, neutral.eye);
    const CranePoint tilted_eye = rotate_point(view.view_rotation, view.eye);
    assert(close_float(baseline_eye.x, tilted_eye.x));
    assert(close_float(baseline_eye.y, tilted_eye.y));
    assert(close_float(baseline_eye.z, tilted_eye.z));

    const CranePoint forward = {0, 0, 1}, up = {0, 1, 0}, right = {1, 0, 0};
    const CranePoint tilted_forward = rotate_point(view.view_rotation, forward);
    assert(close_float(dot(tilted_forward, rotate_point(neutral.view_rotation, forward)),
                       cosf(expected * radians_per_degree)));
    assert(close_float(dot(tilted_forward, rotate_point(neutral.view_rotation, up)),
                       sinf(expected * radians_per_degree)));
    assert(close_float(dot(tilted_forward, rotate_point(neutral.view_rotation, right)), 0));
}

int main(void)
{
    unsigned char world[0x3200] = {0};
    unsigned char fleet[RECORD_BYTES * 3] = {0};
    unsigned char *crane = fleet + RECORD_BYTES;
    unsigned char *other = fleet + RECORD_BYTES * 2;
    make_record(fleet, "legacy-drill");
    make_record(crane, "runtime-spawn-14-liebherr-ltm1050");
    make_record(other, "runtime-spawn-15-liebherr-ltm1050");
    write64(world + FLEET, (uintptr_t)fleet);
    write64(world + COUNT, 3);
    write64(world + FRAME, 120);
    world[CAMERA_MODE] = NATIVE_CABIN;

    CraneOperatorView view = {.chassis_rotation = {.6f, 0, 0, .8f}};
    assert(!GroundworkCraneReadOperatorView(world, crane, &view));
    assert(!GroundworkCraneCycleOperatorCab(world, fleet, NATIVE_CABIN));
    assert(!GroundworkCraneCycleOperatorCab(world, crane, 0));
    assert(!GroundworkCraneCycleOperatorCab(world, crane, 1));
    assert(GroundworkCraneCycleOperatorCab(world, crane, NATIVE_CABIN));
    assert(!GroundworkCraneReadOperatorView(world, other, &view));
    world[CAMERA_MODE] = 1;
    assert(!GroundworkCraneReadOperatorView(world, crane, &view));
    world[CAMERA_MODE] = NATIVE_CABIN;
    assert(GroundworkCraneReadOperatorView(world, crane, &view));
    assert(close_float(view.eye.x, .84807f) && close_float(view.eye.y, 3.45793f));
    assert(close_float(view.eye.z, -1.75032f));
    assert(close_float(view.view_rotation[0], .6f) && close_float(view.view_rotation[3], .8f));

    pose_ready = 1;
    write64(world + FRAME, 130);
    assert(GroundworkCraneReadOperatorView(world, crane, &view));
    assert(close_float(view.eye.x, 4.84807f) && close_float(view.eye.y, 3.45793f));
    assert(close_float(view.eye.z, 2.24968f));
    const float half_yaw = .7071067812f;
    assert(close_float(view.view_rotation[0], .6f * half_yaw));
    assert(close_float(view.view_rotation[1], .8f * half_yaw));
    assert(close_float(view.view_rotation[2], .6f * half_yaw));
    assert(close_float(view.view_rotation[3], .8f * half_yaw));

    check_pitch(world, crane, view, 0, 0);
    check_pitch(world, crane, view, 35, 4);
    check_pitch(world, crane, view, 70, 8);
    check_pitch(world, crane, view, 80, 8);
    check_pitch(world, crane, view, 35, 4);
    check_pitch(world, crane, view, -1, 0);

    assert(!GroundworkCraneCycleOperatorCab(world, crane, NATIVE_CABIN));
    assert(!GroundworkCraneReadOperatorView(world, crane, &view));
    assert(GroundworkCraneCycleOperatorCab(world, crane, NATIVE_CABIN));
    write64(world + FRAME, 3);
    assert(!GroundworkCraneReadOperatorView(world, crane, &view));
    assert(GroundworkCraneCycleOperatorCab(world, crane, NATIVE_CABIN));
    world[ON_FOOT] = 1;
    assert(!GroundworkCraneReadOperatorView(world, crane, &view));

    puts("Operator eye, boom pitch follow, camera cycle and reload isolation passed.");
    return 0;
}
