/* Exercise the same alignment and saddle conversion used by the renderer. */
#include <assert.h>

#include "../crane_lift_visual_01410.h"

enum { OWNER = 1, RECORD_SIZE = 0x620 };

static unsigned char world[0x3200];
static unsigned char fleet[RECORD_SIZE * 2];
static CranePose original;
static int pose_available = 1;
static float carrier[8] = {0, 0.707106781f, 0, 0.707106781f, 100, 20, -70, 0};

static void write_u64(size_t offset, uint64_t value)
{
    memcpy(world + offset, &value, sizeof(value));
}

static void stock_carrier_pose(float out[8], const void *record)
{
    assert(record == fleet + OWNER * RECORD_SIZE);
    memcpy(out, carrier, sizeof(carrier));
}

int GroundworkCraneReadPose(const void *simulation, const void *record, CranePose *pose)
{
    if (!pose_available || simulation != world || record != fleet + OWNER * RECORD_SIZE)
        return 0;
    *pose = original;
    return 1;
}

static void close_point(CranePoint actual, CranePoint expected)
{
    assert(fabsf(actual.x - expected.x) < 0.00003f);
    assert(fabsf(actual.y - expected.y) < 0.00003f);
    assert(fabsf(actual.z - expected.z) < 0.00003f);
}

static void untouched(const void *record, NativeCarrierPose carrier_pose)
{
    CranePose copy = original;
    assert(!lift_visual_direct_sling(world, record, carrier_pose, &copy));
    assert(memcmp(&copy, &original, sizeof(copy)) == 0);
}

int main(void)
{
    const void *record = fleet + OWNER * RECORD_SIZE;
    fleet[0x616] = 20;
    fleet[OWNER * RECORD_SIZE + 0x616] = 20;
    write_u64(0x1208, 1);
    write_u64(0x1228, 1);
    write_u64(0x1230, OWNER);
    write_u64(0x2e50, (uintptr_t)fleet);
    write_u64(0x2e58, 2);
    world[0x1464] = 1;
    world[0x1466] = 1;
    world[0x1467] = 20;
    world[0x1468] = 4;
    world[0x1469] = 0x92; /* Next status byte is not part of the lug count. */
    original.hook.rotation[3] = 1;
    original.hook.translation = (CranePoint){0.4f, -0.2f, 0.3f};
    original.hook_block = (CranePoint){0.1f, 2.0f, 6.0f};
    original.block_sheaves[0] = (CranePoint){-0.05f, 2.0f, 6.0f};
    original.block_sheaves[1] = (CranePoint){0.25f, 2.0f, 6.0f};
    original.sheaves[0] = (CranePoint){-0.05f, 3.0f, 6.0f};
    original.sheaves[1] = (CranePoint){0.25f, 3.0f, 6.0f};
    original.boom_tip = (CranePoint){0.1f, 3.0f, 6.0f};

    TaggedPoint saddle;
    assert(GroundworkCraneReadLiftHook(world, record, &saddle, stock_carrier_pose));
    const CranePoint centre = {saddle.x + 0.75f, saddle.y - 0.5f, saddle.z - 0.25f};
    const CranePoint lugs[4] = {
        {centre.x - 0.45f, centre.y, centre.z - 0.45f},
        {centre.x + 0.45f, centre.y, centre.z - 0.45f},
        {centre.x - 0.45f, centre.y, centre.z + 0.45f},
        {centre.x + 0.45f, centre.y, centre.z + 0.45f},
    };
    memcpy(world + 0x13d0, lugs, sizeof(lugs));
    unsigned char before[sizeof(world)];
    memcpy(before, world, sizeof(before));

    CranePose copy = original;
    assert(lift_visual_direct_sling(world, record, stock_carrier_pose, &copy));
    close_point(copy.hook.translation, (CranePoint){0.65f, -0.7f, 1.05f});
    close_point(copy.hook_block, (CranePoint){0.35f, 1.5f, 6.75f});
    close_point(copy.block_sheaves[0], (CranePoint){0.2f, 1.5f, 6.75f});
    close_point(copy.block_sheaves[1], (CranePoint){0.5f, 1.5f, 6.75f});
    close_point(copy.sheaves[0], original.sheaves[0]);
    close_point(copy.sheaves[1], original.sheaves[1]);
    close_point(copy.boom_tip, original.boom_tip);
    assert(memcmp(copy.hook.rotation, original.hook.rotation, sizeof(copy.hook.rotation)) == 0);
    assert(memcmp(before, world, sizeof(before)) == 0);

    world[0x1468] = 1;
    memcpy(world + 0x13d0, &centre, sizeof(centre));
    copy = original;
    assert(lift_visual_direct_sling(world, record, stock_carrier_pose, &copy));
    close_point(copy.hook.translation, (CranePoint){0.65f, -0.7f, 1.05f});
    memcpy(world, before, sizeof(before));

    untouched(fleet, stock_carrier_pose);
    untouched(fleet + 1, stock_carrier_pose);
    untouched(record, NULL);
    for (unsigned i = 0; i < 3; ++i) {
        const size_t offsets[] = {0x1464, 0x1466, 0x1467};
        world[offsets[i]] = 0;
        untouched(record, stock_carrier_pose);
        memcpy(world, before, sizeof(before));
    }
    write_u64(0x1208, 0);
    untouched(record, stock_carrier_pose);
    memcpy(world, before, sizeof(before));
    write_u64(0x1228, 0);
    untouched(record, stock_carrier_pose);
    memcpy(world, before, sizeof(before));
    world[0x1468] = 0;
    untouched(record, stock_carrier_pose);
    world[0x1468] = 5;
    untouched(record, stock_carrier_pose);
    world[0x1468] = 4;
    const float invalid = NAN;
    memcpy(world + 0x13d0 + 3 * sizeof(CranePoint), &invalid, sizeof(invalid));
    untouched(record, stock_carrier_pose);
    memcpy(world, before, sizeof(before));
    pose_available = 0;
    untouched(record, stock_carrier_pose);
    pose_available = 1;
    memset(carrier, 0, sizeof(carrier));
    untouched(record, stock_carrier_pose);
    return 0;
}
