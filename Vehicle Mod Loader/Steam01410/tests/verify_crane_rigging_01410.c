#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#include <assert.h>
#include <math.h>
#include <string.h>

#include "../crane_mechanics_01410.h"
#include "../crane_rigging_01410.h"

static const unsigned char crane_world = 1, crane_record = 2, other_record = 3;
static unsigned char rigging_world[0x4000], rigging_mirror[0x4000], other_world[0x4000];
static unsigned char rigging_fleet[2 * 0x620];
static CranePose live_pose = {
    .boom_tip = {2.0f, 3.0f, 4.0f},
    .hook_block = {-1.0f, 1.0f, 5.0f},
    .hook = {.rotation = {0.0f, 0.0f, 0.0f, 1.0f}},
    .sheaves = {{3.0f, 1.0f, 2.0f}, {1.0f, -1.0f, 0.0f}},
    .block_sheaves = {{0.0f, 1.0f, 2.0f}, {1.0f, 2.0f, 4.0f}},
};
static float carrier[8] = {0.0f, 0.0f, 0.0f, 1.0f};
static unsigned carrier_reads;

int GroundworkCraneReadPose(const void *world, const void *record, CranePose *pose)
{
    if (!((world == &crane_world && record == &crane_record) ||
          ((world == rigging_world || world == rigging_mirror) && record == rigging_fleet)))
        return 0;
    *pose = live_pose;
    return 1;
}

static void carrier_pose(float out[8], const void *record)
{
    assert(record == &crane_record || record == rigging_fleet);
    assert((uintptr_t)out % 16 == 0);
    ++carrier_reads;
    memcpy(out, carrier, sizeof(carrier));
}

static int nearly_equal(float actual, float expected)
{
    return fabsf(actual - expected) < .00001f;
}

static void check_point(TaggedPoint actual, CranePoint expected)
{
    assert(actual.tag == 1);
    assert(nearly_equal(actual.x, expected.x));
    assert(nearly_equal(actual.y, expected.y));
    assert(nearly_equal(actual.z, expected.z));
}

static void put_u64(unsigned char *address, uint64_t value)
{
    memcpy(address, &value, sizeof(value));
}

static float rope_span(void)
{
    float value;
    memcpy(&value, rigging_world + 0x1404, sizeof(value));
    return value;
}

static void put_sling(unsigned char *world, float length)
{
    memcpy(world + 0x1440, &length, sizeof(length));
}

static float sling_span(const unsigned char *world)
{
    float value;
    memcpy(&value, world + 0x1440, sizeof(value));
    return value;
}

static DWORD WINAPI check_thread_pin(void *state)
{
    return GroundworkCraneOwnedLiftLength(state) == -1.0f ? 0 : 1;
}

static void check_native_rope_owner(void)
{
    const float initial_span = 8.0f;
    memcpy(carrier, (float[8]){0.0f, 0.0f, 0.0f, 1.0f}, sizeof(carrier));
    memcpy(rigging_world + 0x1404, &initial_span, sizeof(initial_span));
    put_u64(rigging_world + 0x2e50, (uintptr_t)rigging_fleet);
    put_u64(rigging_world + 0x2e58, 2);
    put_u64(rigging_world + 0x1228, 1);
    put_u64(rigging_world + 0x1230, 0);
    unsigned char *state = rigging_world + 0x1208;
    TaggedPoint out;

    rigging_world[0x1467] = 20;
    assert(GroundworkCraneSolveLiftTip(rigging_world, rigging_fleet, &out, carrier_pose));
    check_point(out, live_pose.boom_tip);
    assert(rope_span() == initial_span); /* The rope is not deployed. */

    rigging_world[0x1464] = 1;
    rigging_world[0x1467] = 9;
    assert(GroundworkCraneSolveLiftTip(rigging_world, rigging_fleet, &out, carrier_pose));
    assert(rope_span() == initial_span); /* Another equipment kind owns the rope. */

    rigging_world[0x1467] = 20;
    put_u64(rigging_world + 0x1228, 0);
    assert(GroundworkCraneSolveLiftTip(rigging_world, rigging_fleet, &out, carrier_pose));
    assert(rope_span() == initial_span);
    put_u64(rigging_world + 0x1228, 1);
    put_u64(rigging_world + 0x1230, 1);
    assert(GroundworkCraneSolveLiftTip(rigging_world, rigging_fleet, &out, carrier_pose));
    assert(rope_span() == initial_span); /* A different record owns the rope. */
    put_u64(rigging_world + 0x1230, UINT64_MAX);
    assert(GroundworkCraneSolveLiftTip(rigging_world, rigging_fleet, &out, carrier_pose));
    assert(rope_span() == initial_span);

    put_u64(rigging_world + 0x1230, 0);
    assert(GroundworkCraneReadLiftHook(rigging_world, rigging_fleet, &out, carrier_pose));
    assert(rope_span() == initial_span); /* The selector never mutates the rope. */
    const float authored_span = GroundworkCraneReadLiftLength(rigging_world, rigging_fleet);
    assert(authored_span > 0.0f);
    assert(GroundworkCraneSolveLiftTip(rigging_world, rigging_fleet, &out, carrier_pose));
    assert(rope_span() == authored_span);
    assert(GroundworkCraneOwnedLiftLength(state) == authored_span);
    assert(GroundworkCraneOwnedLiftLength(other_world + 0x1208) == -1.0f);
    assert(GroundworkCraneOwnedLiftLength(state) == authored_span);

    HANDLE thread = CreateThread(NULL, 0, check_thread_pin, state, 0, NULL);
    assert(thread != NULL);
    assert(WaitForSingleObject(thread, 5000) == WAIT_OBJECT_0);
    DWORD status;
    assert(GetExitCodeThread(thread, &status) && status == 0);
    CloseHandle(thread);

    put_u64(rigging_world + 0x1230, 1);
    assert(GroundworkCraneOwnedLiftLength(state) == -1.0f);
    put_u64(rigging_world + 0x1230, 0);
    assert(GroundworkCraneOwnedLiftLength(state) == -1.0f);
    assert(GroundworkCraneSolveLiftTip(rigging_world, rigging_fleet, &out, carrier_pose));
    rigging_world[0x1464] = 0;
    assert(GroundworkCraneOwnedLiftLength(state) == -1.0f);
    rigging_world[0x1464] = 1;
    assert(GroundworkCraneSolveLiftTip(rigging_world, rigging_fleet, &out, carrier_pose));
    assert(!GroundworkCraneSolveLiftTip(other_world, rigging_fleet, &out, carrier_pose));
    assert(GroundworkCraneOwnedLiftLength(state) == -1.0f);
}

static void check_direct_saddle_length(void)
{
    const CranePose original = live_pose;
    live_pose.boom_tip = (CranePoint){.054f, 2.738f, 5.751f};
    live_pose.hook = (CraneNodePose){.rotation = {0.0f, 0.0f, 0.0f, 1.0f}};
    assert(nearly_equal(GroundworkCraneReadLiftLength(&crane_world, &crane_record), 1.5946879f));

    /* Swing the saddle 15 degrees around the stowed hook-block pivot. */
    const float cosine = .9659258263f, sine = .2588190451f;
    const float pivot_y = 1.8814f, pivot_z = 5.5557f;
    live_pose.hook.rotation[0] = .1305261922f;
    live_pose.hook.rotation[3] = .9914448614f;
    live_pose.hook.translation.y = pivot_y - cosine * pivot_y + sine * pivot_z;
    live_pose.hook.translation.z = pivot_z - sine * pivot_y - cosine * pivot_z;
    assert(nearly_equal(GroundworkCraneReadLiftLength(&crane_world, &crane_record), 1.6242427f));
    live_pose = original;
}

static void check_sling_continuity(void)
{
    const CranePose original = live_pose;
    TaggedPoint out;
    put_u64(rigging_world + 0x3168, 100);
    put_u64(rigging_world + 0x1208, 1);
    put_u64(rigging_world + 0x1210, 65);
    put_sling(rigging_world, 0.5f);
    const float initial_span = GroundworkCraneReadLiftLength(rigging_world, rigging_fleet);
    assert(GroundworkCraneSolveLiftTip(rigging_world, rigging_fleet, &out, carrier_pose));
    assert(sling_span(rigging_world) == 0.5f); /* Stock/slack flag remains authoritative. */

    rigging_world[0x1466] = 1;
    assert(GroundworkCraneSolveLiftTip(rigging_world, rigging_fleet, &out, carrier_pose));
    assert(sling_span(rigging_world) == 0.5f); /* Attachment starts with the native calibration. */
    assert(GroundworkCraneOwnedSlingLength(other_world + 0x1208) == -1.0f);
    assert(nearly_equal(GroundworkCraneOwnedSlingLength(rigging_world + 0x1208), 0.5f));
    live_pose.boom_tip.y += 1.0f;
    put_u64(rigging_world + 0x3168, 101);
    const float raised_span = GroundworkCraneReadLiftLength(rigging_world, rigging_fleet);
    const float raised_sling = 0.5f + (raised_span - initial_span);
    assert(GroundworkCraneSolveLiftTip(rigging_world, rigging_fleet, &out, carrier_pose));
    assert(nearly_equal(sling_span(rigging_world), raised_sling));
    /* The native direct refresh recomputes the sling from lugs, so the same
       payout-adjusted span must be offered to its write site. */
    assert(nearly_equal(GroundworkCraneOwnedSlingLength(rigging_world + 0x1208), raised_sling));

    memcpy(rigging_mirror, rigging_world, sizeof(rigging_world));
    put_u64(rigging_mirror + 0x3168, 100);
    put_sling(rigging_mirror, 7.0f);
    assert(GroundworkCraneSolveLiftTip(rigging_mirror, rigging_fleet, &out, carrier_pose));
    assert(nearly_equal(sling_span(rigging_mirror), raised_sling)); /* Same lift in a rotated buffer. */
    assert(nearly_equal(GroundworkCraneOwnedSlingLength(rigging_mirror + 0x1208), raised_sling));
    assert(GroundworkCraneOwnedSlingLength(rigging_world + 0x1208) == -1.0f);

    assert(GroundworkCraneReadLiftHook(rigging_world, rigging_fleet, &out, carrier_pose));
    live_pose.boom_tip = (CranePoint){out.x, out.y, out.z};
    assert(GroundworkCraneSolveLiftTip(rigging_world, rigging_fleet, &out, carrier_pose));
    assert(nearly_equal(sling_span(rigging_world), .05f));
    live_pose = original;

    put_u64(rigging_world + 0x1210, 66);
    put_sling(rigging_world, 3.0f);
    assert(GroundworkCraneSolveLiftTip(rigging_world, rigging_fleet, &out, carrier_pose));
    assert(sling_span(rigging_world) == 3.0f); /* A different target calibrates again. */
    assert(nearly_equal(GroundworkCraneOwnedSlingLength(rigging_world + 0x1208), 3.0f));
    put_u64(rigging_world + 0x1230, 1);
    put_sling(rigging_world, 9.0f);
    assert(GroundworkCraneSolveLiftTip(rigging_world, rigging_fleet, &out, carrier_pose));
    assert(sling_span(rigging_world) == 9.0f); /* A different owner stays untouched. */
    assert(GroundworkCraneOwnedSlingLength(rigging_world + 0x1208) == -1.0f);
    put_u64(rigging_world + 0x1230, 0);
    assert(GroundworkCraneSolveLiftTip(rigging_world, rigging_fleet, &out, carrier_pose));
    assert(sling_span(rigging_world) == 9.0f);
    assert(nearly_equal(GroundworkCraneOwnedSlingLength(rigging_world + 0x1208), 9.0f));

    put_u64(rigging_world + 0x3168, 1);
    put_sling(rigging_world, 4.0f);
    assert(GroundworkCraneSolveLiftTip(rigging_world, rigging_fleet, &out, carrier_pose));
    assert(sling_span(rigging_world) == 4.0f); /* A rewind must keep a fresh calibration. */
    put_u64(rigging_world + 0x1208, 0);
    assert(GroundworkCraneSolveLiftTip(rigging_world, rigging_fleet, &out, carrier_pose));
    put_u64(rigging_world + 0x1208, 1);
    put_sling(rigging_world, 5.0f);
    assert(GroundworkCraneSolveLiftTip(rigging_world, rigging_fleet, &out, carrier_pose));
    assert(sling_span(rigging_world) == 5.0f);
}

int main(void)
{
    TaggedPoint out = {0};
    assert(GroundworkCraneReadLiftTip(&crane_world, &crane_record, &out, carrier_pose));
    check_point(out, live_pose.boom_tip);
    assert(GroundworkCraneReadLiftHook(&crane_world, &crane_record, &out, carrier_pose));
    const CranePoint saddle = {.0039630f, 1.1450768f, 5.6951289f};
    check_point(out, saddle);
    assert(nearly_equal(GroundworkCraneReadLiftLength(&crane_world, &crane_record), 3.2091067f));

    carrier[4] = 7.0f;
    carrier[5] = -2.0f;
    carrier[6] = 11.0f;
    carrier[7] = NAN; /* The native padding lane has no meaning. */
    assert(GroundworkCraneReadLiftTip(&crane_world, &crane_record, &out, carrier_pose));
    check_point(out, (CranePoint){9.0f, 1.0f, 15.0f});

    carrier[1] = 1.0f; /* 90 degrees about world +Y after normalisation. */
    assert(GroundworkCraneReadLiftTip(&crane_world, &crane_record, &out, carrier_pose));
    check_point(out, (CranePoint){11.0f, 1.0f, 9.0f});
    assert(GroundworkCraneReadLiftHook(&crane_world, &crane_record, &out, carrier_pose));
    check_point(out, (CranePoint){7.0f + saddle.z, -2.0f + saddle.y, 11.0f - saddle.x});

    /* The hook's own quarter-turn and translation precede carrier yaw. */
    live_pose.hook.rotation[2] = .7071067812f;
    live_pose.hook.rotation[3] = .7071067812f;
    live_pose.hook.translation = (CranePoint){1.0f, 2.0f, 3.0f};
    assert(GroundworkCraneReadLiftHook(&crane_world, &crane_record, &out, carrier_pose));
    check_point(out, (CranePoint){10.0f + saddle.z, saddle.x, 10.0f + saddle.y});

    carrier[1] = 0.0f;
    carrier[0] = 1.0f; /* 90 degrees about world +X. */
    assert(GroundworkCraneReadLiftTip(&crane_world, &crane_record, &out, carrier_pose));
    check_point(out, (CranePoint){9.0f, -6.0f, 14.0f});

    const TaggedPoint original = out;
    const unsigned reads = carrier_reads;
    assert(!GroundworkCraneReadLiftTip(&crane_world, &other_record, &out, carrier_pose));
    assert(!GroundworkCraneReadLiftHook(NULL, &crane_record, &out, carrier_pose));
    assert(!GroundworkCraneReadLiftTip(&crane_world, &crane_record, NULL, carrier_pose));
    assert(!GroundworkCraneReadLiftHook(&crane_world, &crane_record, &out, NULL));
    assert(carrier_reads == reads);
    assert(GroundworkCraneReadLiftLength(&crane_world, &other_record) == -1.0f);

    carrier[0] = carrier[3] = 0.0f;
    assert(!GroundworkCraneReadLiftHook(&crane_world, &crane_record, &out, carrier_pose));
    carrier[3] = 1.0f;
    carrier[4] = NAN;
    assert(!GroundworkCraneReadLiftTip(&crane_world, &crane_record, &out, carrier_pose));
    check_point(out, (CranePoint){original.x, original.y, original.z});
    check_native_rope_owner();
    check_direct_saddle_length();
    check_sling_continuity();
    live_pose.hook.rotation[3] = NAN;
    assert(GroundworkCraneReadLiftLength(&crane_world, &crane_record) == -1.0f);
    return 0;
}
