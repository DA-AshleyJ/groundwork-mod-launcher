#ifndef HOOKLIFT_MOTION_H
#define HOOKLIFT_MOTION_H

#include <stdbool.h>
#include "tipper_pto_motion.h"

/* On the authored truck, the rollers reach the ground at 94% of transfer.
   The final travel clears the hook while the container stays where it landed. */
#define HOOKLIFT_GROUND_PHASE 0.94f

enum HookliftCommand {
    HOOKLIFT_HOLD,
    HOOKLIFT_SET_DOWN,
    HOOKLIFT_PICK_UP,
    HOOKLIFT_STOW_EMPTY,
    HOOKLIFT_TIP,
    HOOKLIFT_LOWER_TIP,
    HOOKLIFT_TELESCOPE_EXTEND,
    HOOKLIFT_TELESCOPE_RETRACT,
    HOOKLIFT_OPEN_TAILGATE,
    HOOKLIFT_CLOSE_TAILGATE,
    HOOKLIFT_SECURE_FLATBED_LOAD,
    HOOKLIFT_RELEASE_FLATBED_LOAD
};

enum HookliftAction {
    HOOKLIFT_NO_ACTION,
    HOOKLIFT_RELEASE_CONTAINER,
    HOOKLIFT_COUPLE_CONTAINER,
    HOOKLIFT_UNLOCK_TRANSPORT,
    HOOKLIFT_LOCK_TRANSPORT,
    HOOKLIFT_MOVE_TELESCOPE,
    HOOKLIFT_SET_TAILGATE,
    HOOKLIFT_SET_LOAD_SECUREMENT
};

struct HookliftMotion {
    float transfer;
    float tip;
};

struct HookliftHostState {
    bool truck_parked;
    bool container_coupled;
    bool container_supported;
    bool pickup_aligned;
    bool container_locked;
    bool container_seated;
    bool telescope_blocks_automatic;
};

static inline bool hooklift_can_drive(struct HookliftMotion motion, struct HookliftHostState host) {
    return !host.telescope_blocks_automatic && motion.transfer == 0.0f && motion.tip == 0.0f &&
           (!host.container_coupled || host.container_locked);
}

static inline void hooklift_move_to(float *phase, float target, float seconds) {
    const bool raising = *phase < target;
    enum Direction direction = raising ? RAISE : LOWER;
    tipper_pto_step(phase, &direction, seconds);
    if (raising ? *phase > target : *phase < target)
        *phase = target;
}

/* Coupling is owned by the host. An action requests an atomic change of the
   live attachment and cargo owner. Motion waits until the host confirms it
   by updating container_coupled on a subsequent tick. */
static inline enum HookliftAction hooklift_step(
    struct HookliftMotion *motion, struct HookliftHostState host,
    enum HookliftCommand command, float seconds
) {
    if (!host.truck_parked || host.telescope_blocks_automatic || !(seconds > 0.0f))
        return HOOKLIFT_NO_ACTION;

    if (command == HOOKLIFT_TIP || command == HOOKLIFT_LOWER_TIP) {
        if (motion->transfer == 0.0f && host.container_coupled && host.container_locked) {
            const float target = command == HOOKLIFT_TIP ? 1.0f : 0.0f;
            hooklift_move_to(&motion->tip, target, seconds);
        }
        return HOOKLIFT_NO_ACTION;
    }
    if (motion->tip != 0.0f)
        return HOOKLIFT_NO_ACTION;

    switch (command) {
    case HOOKLIFT_SET_DOWN:
        if (host.container_coupled) {
            if (host.container_locked)
                return HOOKLIFT_UNLOCK_TRANSPORT;
            hooklift_move_to(&motion->transfer, HOOKLIFT_GROUND_PHASE, seconds);
            if (motion->transfer == HOOKLIFT_GROUND_PHASE && host.container_supported)
                return HOOKLIFT_RELEASE_CONTAINER;
        } else if (motion->transfer >= HOOKLIFT_GROUND_PHASE) {
            hooklift_move_to(&motion->transfer, 1.0f, seconds);
        }
        break;
    case HOOKLIFT_PICK_UP:
        if (host.container_coupled) {
            hooklift_move_to(&motion->transfer, 0.0f, seconds);
        } else {
            hooklift_move_to(&motion->transfer, HOOKLIFT_GROUND_PHASE, seconds);
            if (motion->transfer == HOOKLIFT_GROUND_PHASE && host.pickup_aligned)
                return HOOKLIFT_COUPLE_CONTAINER;
        }
        break;
    case HOOKLIFT_STOW_EMPTY:
        if (!host.container_coupled && !host.pickup_aligned)
            hooklift_move_to(&motion->transfer, 0.0f, seconds);
        break;
    default:
        break;
    }
    if ((command == HOOKLIFT_PICK_UP || command == HOOKLIFT_HOLD) &&
        motion->transfer == 0.0f && host.container_coupled &&
        host.container_seated && !host.container_locked)
        return HOOKLIFT_LOCK_TRANSPORT;
    return HOOKLIFT_NO_ACTION;
}

#endif
