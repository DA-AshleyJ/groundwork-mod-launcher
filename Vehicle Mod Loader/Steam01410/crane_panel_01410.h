#ifndef GROUNDWORK_CRANE_PANEL_01410_H
#define GROUNDWORK_CRANE_PANEL_01410_H

#include <stdint.h>

enum CranePanelField {
    CRANE_PANEL_LOAD = 1u << 0,
    CRANE_PANEL_RATED_LOAD = 1u << 1,
    CRANE_PANEL_BOOM_LENGTH = 1u << 2,
    CRANE_PANEL_BOOM_ANGLE = 1u << 3,
    CRANE_PANEL_RADIUS = 1u << 4,
    CRANE_PANEL_SUPPORT = 1u << 5,
    CRANE_PANEL_MODE = 1u << 6,
    CRANE_PANEL_RIGHT_STICK_CAMERA = 1u << 7,
    CRANE_PANEL_ROPE_DEPLOYED = 1u << 8,
    CRANE_PANEL_LOAD_ATTACHED = 1u << 9
};

enum CranePanelMode {
    CRANE_PANEL_DRIVE = 1,
    CRANE_PANEL_OUTRIGGERS,
    CRANE_PANEL_BOOM,
    CRANE_PANEL_HOIST
};

/* Simulation-thread snapshot. Publish only measurements owned by the crane
   solver. Set the owning slot and measured world frame with each update. */
typedef struct CranePanelReadings {
    uint32_t byte_size;
    uint32_t valid_fields;
    uint64_t world_frame;
    uint32_t vehicle_slot;
    uint32_t mode;
    float suspended_load_kg;
    float rated_load_kg;
    float boom_length_m;
    float boom_angle_deg;
    float working_radius_m;
    uint32_t legs_supported;
} CranePanelReadings;

_Static_assert(sizeof(CranePanelReadings) == 48, "Crane panel ABI size changed");

#endif
