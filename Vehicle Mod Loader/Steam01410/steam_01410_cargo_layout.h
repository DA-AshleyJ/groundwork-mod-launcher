#ifndef STEAM_01410_CARGO_LAYOUT_H
#define STEAM_01410_CARGO_LAYOUT_H

/* Groundwork Steam build 27121279. These offsets describe the native objects
 * passed to the unmodified 0.1.4.10 walking and physics solver callsites. */
enum {
    GW_WORLD_ON_FOOT = 0x100c,
    GW_WORLD_PARTICLES = 0x1e20,
    GW_WORLD_PARTICLE_COUNT = 0x1e30,
    GW_WORLD_TRAILERS = 0x29f8,
    GW_WORLD_TRAILER_COUNT = 0x2a00,
    GW_WORLD_FLEET = 0x2e50,
    GW_WORLD_FLEET_COUNT = 0x2e58,
    GW_WORLD_TICK = 0x3168,
    GW_WORLD_ACTIVE_MACHINE = 0x3178,
    GW_WORLD_FULL_SOLVER_STATE = 0x3738,
    GW_WORLD_SOLVER = 0x3c70,
    GW_TRAILER_BED_PHASE = 0x1e4,
    GW_TRAILER_STRIDE = 0x238
};

#endif
