#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#include <math.h>
#include <stdint.h>
#include <string.h>

#include "crane_lift_visual_01410.h"

int GroundworkCraneReadPose(const void *world, const void *record, CranePose *pose);

enum {
    DECK, BOOM, BARREL, ROD, DECK_DETAIL, SECTION_2,
    HOOK = SECTION_2 + CRANE_TELESCOPE_COUNT, HOOK_DETAIL,
    FRONT_LEFT, FRONT_RIGHT = FRONT_LEFT + 3, REAR_LEFT = FRONT_RIGHT + 3,
    REAR_RIGHT = REAR_LEFT + 3, ROPE_1 = REAR_RIGHT + 3, ROPE_2, PART_COUNT,
    BINDING_COUNT = 64,
    FLEET = 0x2e50, FLEET_COUNT = 0x2e58, FLEET_RECORD_SIZE = 0x620,
};

static const char *const part_names[PART_COUNT] = {
    "Drill_Rig_DeckMesh", "Drill_Rig_Mast", "FeedDownMesh", "FeedReturnMesh", "FeedWrapMesh",
    "Drill_Rig_Rotary_HeadMesh", "Liebherr_Telescope_3Mesh", "Liebherr_Telescope_4Mesh",
    "Liebherr_Telescope_5Mesh", "Liebherr_Telescope_6Mesh",
    "US_Drill_Truck_Authored_Drill_PipeMesh", "Drill_Rig_Drill_BitMesh",
    "Drill_Rig_Ram_FLMesh", "Liebherr_Jack_FLMesh", "Drill_Rig_Foot_FLMesh",
    "Drill_Rig_Ram_FRMesh", "Liebherr_Jack_FRMesh", "Drill_Rig_Foot_FRMesh",
    "Drill_Rig_Ram_RLMesh", "Liebherr_Jack_RLMesh", "Drill_Rig_Foot_RLMesh",
    "Drill_Rig_Ram_RRMesh", "Liebherr_Jack_RRMesh", "Drill_Rig_Foot_RRMesh",
    "Liebherr_Hoist_Rope_1", "Liebherr_Hoist_Rope_2",
};

typedef struct {
    const void *ecs;
    uint64_t fleet_index;
    uint64_t root;
    uint64_t parts[PART_COUNT];
} VisualBinding;

typedef struct {
    float rotation[4];
    CranePoint translation;
    CranePoint scale;
} NativeTransform;

typedef struct {
    unsigned char *transform;
    unsigned char *changed;
} TransformColumn;

static SRWLOCK visual_lock = SRWLOCK_INIT;
static VisualBinding bindings[BINDING_COUNT];

static uint64_t u64(const unsigned char *address)
{
    uint64_t value;
    memcpy(&value, address, sizeof(value));
    return value;
}

static uint32_t u32(const unsigned char *address)
{
    uint32_t value;
    memcpy(&value, address, sizeof(value));
    return value;
}

static unsigned char *ptr(const unsigned char *address)
{
    return (unsigned char *)(uintptr_t)u64(address);
}

/* Native descendant Name map, as searched by the drill setup at 0x3c07ded. */
static uint64_t find_named_entity(const unsigned char *node, uint64_t height, const char *name)
{
    const size_t length = strlen(name);
    if (height > 8)
        return 0;
    while (node != NULL) {
        uint16_t count;
        memcpy(&count, node + 0x16a, sizeof(count));
        if (count > 11)
            return 0;
        size_t index = 0;
        for (; index < count; ++index) {
            const unsigned char *key = node + 0x10 + index * 0x18;
            const size_t key_length = (size_t)u64(key + 8);
            const size_t common = length < key_length ? length : key_length;
            const char *key_name = (const char *)ptr(key);
            if (key_name == NULL)
                return 0;
            const int order = memcmp(name, key_name, common);
            if (order == 0 && length == key_length)
                return u64(node + 0x110 + index * 8);
            if (order < 0 || (order == 0 && length < key_length))
                break;
        }
        if (height == 0)
            break;
        --height;
        node = ptr(node + 0x170 + index * 8);
    }
    return 0;
}

static int entity_live(const unsigned char *world, uint64_t entity, const unsigned char **metadata)
{
    /* Mirrors Bevy 0.19's generation and location checks at 0x602f175. */
    const uint32_t index = ~(uint32_t)entity;
    if (index >= u64(world + 0x10))
        return 0;
    const unsigned char *entries = ptr(world + 0x08);
    if (entries == NULL)
        return 0;
    const unsigned char *entry = entries + (uint64_t)index * 24;
    if (u32(entry) == 0 || u32(entry + 0x10) != (uint32_t)(entity >> 32))
        return 0;
    *metadata = entry;
    return 1;
}

static TransformColumn transform_at(const unsigned char *world, uint64_t entity, uint64_t component)
{
    /* Table-backed Transform and change ticks follow 0x602f240 and 0x3f72727. */
    const TransformColumn none = {0};
    const unsigned char *metadata;
    if (!entity_live(world, entity, &metadata) || component >= u64(world + 0x28))
        return none;
    const uint32_t table_id = u32(metadata + 0x0c);
    const uint32_t row = ~u32(metadata + 0x04);
    if (table_id >= u64(world + 0x178))
        return none;
    const unsigned char *table = ptr(world + 0x170) + (uint64_t)table_id * 72;
    if (row >= u64(table + 0x10) || component >= u64(table + 0x40))
        return none;
    const uint64_t encoded = u64(ptr(table + 0x38) + component * 8);
    if (encoded == 0 || ~encoded >= u64(table + 0x20))
        return none;
    const unsigned char *column = ptr(table + 0x18) + ~encoded * 48;
    if (u64(column + 0x08) != 48)
        return none;
    return (TransformColumn){ptr(column + 0x10) + (uint64_t)row * 48,
                             ptr(column + 0x28) + (uint64_t)row * 4};
}

__declspec(dllexport) void GroundworkCraneBindVisuals(const void *ecs, uint64_t fleet_index,
                                                     const void *tree, uint64_t height)
{
    if (ecs == NULL || fleet_index > INT32_MAX)
        return;
    const uint64_t root = find_named_entity(tree, height, "Liebherr_Visual_Root");
    if (root == 0)
        return;

    VisualBinding candidate = {.ecs = ecs, .fleet_index = fleet_index, .root = root};
    for (unsigned part = 0; part < PART_COUNT; ++part) {
        candidate.parts[part] = find_named_entity(tree, height, part_names[part]);
        if (candidate.parts[part] == 0)
            return;
    }

    AcquireSRWLockExclusive(&visual_lock);
    VisualBinding *vacant = NULL;
    for (unsigned index = 0; index < BINDING_COUNT; ++index) {
        VisualBinding *binding = &bindings[index];
        if (binding->ecs == ecs && binding->fleet_index == fleet_index) {
            vacant = binding;
            break;
        }
        if (binding->ecs == NULL && vacant == NULL)
            vacant = binding;
    }
    if (vacant != NULL)
        *vacant = candidate;
    ReleaseSRWLockExclusive(&visual_lock);
}

static void write_transform(TransformColumn column, const NativeTransform *value, uint32_t tick)
{
    if (memcmp(column.transform, value, sizeof(*value)) == 0)
        return;
    memcpy(column.transform, value, sizeof(*value));
    memcpy(column.changed, &tick, sizeof(tick));
}

static NativeTransform rope_transform(CranePoint upper, CranePoint lower)
{
    NativeTransform transform = {.rotation = {0, 0, 0, 1}, .translation = upper,
                                 .scale = {1, 0, 1}};
    const float dx = lower.x - upper.x;
    const float dy = lower.y - upper.y;
    const float dz = lower.z - upper.z;
    const float horizontal = hypotf(dx, dz);
    const float length = hypotf(horizontal, dy);
    if (!(length > 0) || !isfinite(length))
        return transform;

    transform.scale.y = length;
    /* Align the authored local -Y axis with the sheave-to-block segment. */
    const float w = length - dy;
    const float q_length = hypotf(horizontal, w);
    if (q_length > 0) {
        transform.rotation[0] = -dz / q_length;
        transform.rotation[2] = dx / q_length;
        transform.rotation[3] = w / q_length;
    } else {
        /* A straight upward leg is antiparallel to the authored rope. */
        transform.rotation[0] = 1;
        transform.rotation[3] = 0;
    }
    return transform;
}

static void apply_pose(TransformColumn *parts, const CranePose *pose, uint32_t tick)
{
    const CraneNodePose *rigid[] = {
        &pose->deck, &pose->boom, &pose->barrel, &pose->rod, &pose->deck,
        &pose->telescope_nodes[0], &pose->telescope_nodes[1], &pose->telescope_nodes[2],
        &pose->telescope_nodes[3], &pose->telescope_nodes[4], &pose->hook, &pose->hook,
    };
    NativeTransform value = {.scale = {1, 1, 1}};
    for (unsigned part = DECK; part <= HOOK_DETAIL; ++part) {
        memcpy(value.rotation, rigid[part]->rotation, sizeof(value.rotation));
        value.translation = rigid[part]->translation;
        write_transform(parts[part], &value, tick);
    }

    memcpy(value.rotation, (float[4]){0, 0, 0, 1}, sizeof(value.rotation));
    for (unsigned leg = 0; leg < CRANE_OUTRIGGER_COUNT; ++leg) {
        const unsigned beam = FRONT_LEFT + leg * 3;
        value.translation = pose->beam_translation[leg];
        write_transform(parts[beam], &value, tick);
        value.translation = pose->foot_translation[leg];
        write_transform(parts[beam + 1], &value, tick);
        write_transform(parts[beam + 2], &value, tick);
    }

    for (unsigned line = 0; line < 2; ++line) {
        value = rope_transform(pose->sheaves[line], pose->block_sheaves[line]);
        write_transform(parts[ROPE_1 + line], &value, tick);
    }
}

static void render_visuals(const void *ecs, const void *sim_world, uint64_t component,
                           uint32_t tick, NativeCarrierPose carrier_pose)
{
    if (ecs == NULL || sim_world == NULL)
        return;
    const unsigned char *world = ecs;
    const unsigned char *fleet = ptr((const unsigned char *)sim_world + FLEET);
    const uint64_t count = u64((const unsigned char *)sim_world + FLEET_COUNT);
    if (fleet == NULL)
        return;

    AcquireSRWLockExclusive(&visual_lock);
    for (unsigned index = 0; index < BINDING_COUNT; ++index) {
        VisualBinding *binding = &bindings[index];
        if (binding->ecs != ecs)
            continue;
        const unsigned char *metadata;
        if (!entity_live(world, binding->root, &metadata)) {
            binding->ecs = NULL;
            continue;
        }
        if (binding->fleet_index >= count)
            continue;
        TransformColumn parts[PART_COUNT];
        unsigned part = 0;
        for (; part < PART_COUNT; ++part) {
            parts[part] = transform_at(world, binding->parts[part], component);
            if (parts[part].transform == NULL)
                break;
        }
        if (part == PART_COUNT) {
            CranePose pose;
            const void *record = fleet + binding->fleet_index * FLEET_RECORD_SIZE;
            if (GroundworkCraneReadPose(sim_world, record, &pose)) {
                lift_visual_direct_sling(sim_world, record, carrier_pose, &pose);
                apply_pose(parts, &pose, tick);
            }
        }
    }
    ReleaseSRWLockExclusive(&visual_lock);
}

/* Keep the original four-argument contract for older private executables. */
__declspec(dllexport) void GroundworkCraneRenderVisuals(const void *ecs, const void *sim_world,
                                                       uint64_t component, uint32_t tick)
{
    render_visuals(ecs, sim_world, component, tick, NULL);
}

__declspec(dllexport) void GroundworkCraneRenderLiftVisuals(const void *ecs, const void *sim_world,
                                                           uint64_t component, uint32_t tick,
                                                           NativeCarrierPose carrier_pose)
{
    render_visuals(ecs, sim_world, component, tick, carrier_pose);
}
