#ifndef GWS_CRANE_LIFT_VISUAL_01410_H
#define GWS_CRANE_LIFT_VISUAL_01410_H

#include <float.h>
#include <math.h>
#include <stdint.h>
#include <string.h>

#include "crane_mechanics_01410.h"
#include "crane_rigging_01410.h"

_Static_assert(sizeof(CranePoint) == 12, "Native rigging lug stride changed");

static uint64_t lift_visual_u64(const unsigned char *address)
{
    uint64_t value;
    memcpy(&value, address, sizeof(value));
    return value;
}

static CranePoint lift_visual_translate(CranePoint point, CranePoint delta)
{
    return (CranePoint){point.x + delta.x, point.y + delta.y, point.z + delta.z};
}

static int lift_visual_direct_sling(const unsigned char *world, const void *record,
                                  NativeCarrierPose carrier_pose, CranePose *pose)
{
    enum {
        TARGET_PRESENT = 0x1208, OWNER_PRESENT = 0x1228, OWNER = 0x1230,
        LUGS = 0x13d0, DEPLOYED = 0x1464, DIRECT = 0x1466,
        OWNER_KIND = 0x1467, LUG_COUNT = 0x1468,
        VEHICLE_LIST = 0x2e50, VEHICLE_COUNT = 0x2e58,
        RECORD_SIZE = 0x620, RECORD_KIND = 0x616, CRANE_KIND = 20,
    };
    if (world == NULL || record == NULL || carrier_pose == NULL || pose == NULL ||
        world[DEPLOYED] != 1 || world[DIRECT] != 1 || world[OWNER_KIND] != CRANE_KIND ||
        lift_visual_u64(world + TARGET_PRESENT) != 1 || lift_visual_u64(world + OWNER_PRESENT) != 1)
        return 0;

    const uintptr_t address = (uintptr_t)record;
    const uintptr_t fleet = (uintptr_t)lift_visual_u64(world + VEHICLE_LIST);
    const uint64_t owner = lift_visual_u64(world + OWNER);
    if (fleet == 0 || address < fleet || owner >= lift_visual_u64(world + VEHICLE_COUNT) ||
        (address - fleet) % RECORD_SIZE != 0 || (address - fleet) / RECORD_SIZE != owner ||
        ((const unsigned char *)record)[RECORD_KIND] != CRANE_KIND)
        return 0;

    // Native writes the count byte at 0x78d5a1e and four packed world-space
    // XYZ lugs at state+0x1c8 when refreshing the attachment (0x78d5844).
    const unsigned count = world[LUG_COUNT];
    if (count == 0 || count > 4)
        return 0;
    double x = 0.0, y = 0.0, z = 0.0;
    for (unsigned lug = 0; lug < count; ++lug) {
        CranePoint point;
        memcpy(&point, world + LUGS + lug * sizeof(point), sizeof(point));
        if (!isfinite(point.x) || !isfinite(point.y) || !isfinite(point.z))
            return 0;
        x += point.x;
        y += point.y;
        z += point.z;
    }

    TaggedPoint saddle;
    if (!GroundworkCraneReadLiftHook(world, record, &saddle, carrier_pose) || saddle.tag != 1)
        return 0;
    x = x / count - saddle.x;
    y = y / count - saddle.y;
    z = z / count - saddle.z;
    if (!(fabs(x) <= FLT_MAX && fabs(y) <= FLT_MAX && fabs(z) <= FLT_MAX))
        return 0;

    _Alignas(16) float carrier[8] = {0};
    carrier_pose(carrier, record);
    const double qx = -carrier[0], qy = -carrier[1], qz = -carrier[2], qw = carrier[3];
    const double square = qx * qx + qy * qy + qz * qz + qw * qw;
    if (!(square > 0.0) || !isfinite(square))
        return 0;

    // Rotate the world-space correction by the inverse carrier quaternion.
    const double tx = 2.0 * (qy * z - qz * y) / square;
    const double ty = 2.0 * (qz * x - qx * z) / square;
    const double tz = 2.0 * (qx * y - qy * x) / square;
    const double dx = x + qw * tx + qy * tz - qz * ty;
    const double dy = y + qw * ty + qz * tx - qx * tz;
    const double dz = z + qw * tz + qx * ty - qy * tx;
    if (!(fabs(dx) <= FLT_MAX && fabs(dy) <= FLT_MAX && fabs(dz) <= FLT_MAX))
        return 0;

    const CranePoint delta = {(float)dx, (float)dy, (float)dz};
    pose->hook.translation = lift_visual_translate(pose->hook.translation, delta);
    pose->hook_block = lift_visual_translate(pose->hook_block, delta);
    for (unsigned line = 0; line < 2; ++line)
        pose->block_sheaves[line] = lift_visual_translate(pose->block_sheaves[line], delta);
    return 1;
}

#endif
