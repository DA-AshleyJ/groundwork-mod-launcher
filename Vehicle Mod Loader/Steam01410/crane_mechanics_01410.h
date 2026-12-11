#ifndef GWS_CRANE_MECHANICS_01410_H
#define GWS_CRANE_MECHANICS_01410_H

#include <stdint.h>

enum CraneMode {
    CRANE_DRIVING,
    CRANE_OUTRIGGERS,
    CRANE_BOOM,
    CRANE_HOIST,
    CRANE_KEEP_MODE = 255
};

enum { CRANE_OUTRIGGER_COUNT = 4, CRANE_TELESCOPE_COUNT = 5 };
enum { CRANE_ALL_OUTRIGGERS = (1 << CRANE_OUTRIGGER_COUNT) - 1 };

typedef struct {
    float x, y, z;
} CranePoint;

/* Applies to authored model-space vertices. Rotate first, then translate. */
typedef struct {
    CranePoint translation;
    float rotation[4];  /* x, y, z, w */
} CraneNodePose;

typedef struct {
    float slew_rad, luff_rad, telescope_m, payout_m;
    float beam_m[CRANE_OUTRIGGER_COUNT], jack_m[CRANE_OUTRIGGER_COUNT];
    float horizontal_flow, vertical_flow;
    float telescope_flow, winch_flow;
    CranePoint last_tip, tip_velocity;
    CranePoint hook_swing, hook_velocity;
    uint8_t mode, need_neutral;
    uint8_t hook_started;
} CraneMechanics;

typedef struct {
    float seconds, horizontal, vertical;
    uint8_t requested_mode, outriggers, enabled;
    float telescope, winch;
} CraneCommands;

typedef struct {
    CranePoint boom_foot, boom_tip, barrel_eye, rod_eye, hook_block;
    CranePoint sheaves[2], block_sheaves[2];
    CranePoint beam_translation[CRANE_OUTRIGGER_COUNT];
    CranePoint foot_translation[CRANE_OUTRIGGER_COUNT];
    CraneNodePose deck, boom, barrel, rod, hook;
    CraneNodePose telescope_nodes[CRANE_TELESCOPE_COUNT];
    float telescope_offsets_m[CRANE_TELESCOPE_COUNT];
    float boom_length_m, working_radius_m, cylinder_span_m;
    uint8_t allow_drive;
} CranePose;

/* Model frame: +Y up and +Z forwards. Outriggers are FL, FR, RL, RR.
   Commands share a normalised pair across keyboard and analogue devices.
   In Outriggers the pair is beam out and jack down. In Boom it is slew
   right and luff up, and the second pair is telescope out and pay out.
   Hoist uses only the first pair, with one hydraulic function active at a time. */
void crane_step(CraneMechanics *rig, const CraneCommands *input);
void crane_pose(const CraneMechanics *rig, CranePose *pose);

#endif
