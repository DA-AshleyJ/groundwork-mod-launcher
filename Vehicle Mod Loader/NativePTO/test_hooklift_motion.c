#include <assert.h>
#include <stdio.h>

#include "hooklift_motion.h"

int main(void) {
    struct HookliftMotion motion = {0.0f, 0.0f};
    struct HookliftHostState host = {.container_coupled = true, .container_locked = true, .container_seated = true};

    assert(hooklift_step(&motion, host, HOOKLIFT_SET_DOWN, 1.f) == HOOKLIFT_NO_ACTION);
    assert(motion.transfer == 0.f);

    host.truck_parked = true;
    assert(hooklift_can_drive(motion, host));
    assert(hooklift_step(&motion, host, HOOKLIFT_SET_DOWN, 4.f) == HOOKLIFT_UNLOCK_TRANSPORT);
    assert(motion.transfer == 0.f);
    host.container_locked = false;
    assert(hooklift_step(&motion, host, HOOKLIFT_SET_DOWN, 4.f) == HOOKLIFT_NO_ACTION);
    assert(motion.transfer == .5f);
    assert(!hooklift_can_drive(motion, host));
    assert(hooklift_step(&motion, host, HOOKLIFT_HOLD, 1.f) == HOOKLIFT_NO_ACTION);
    assert(motion.transfer == .5f);
    assert(hooklift_step(&motion, host, HOOKLIFT_TIP, 8.f) == HOOKLIFT_NO_ACTION);
    assert(motion.tip == 0.f);
    assert(hooklift_step(&motion, host, HOOKLIFT_PICK_UP, 1.75f) == HOOKLIFT_NO_ACTION);
    assert(motion.transfer == .25f);

    assert(hooklift_step(&motion, host, HOOKLIFT_SET_DOWN, 8.f) == HOOKLIFT_NO_ACTION);
    assert(motion.transfer == HOOKLIFT_GROUND_PHASE);
    host.container_supported = true;
    assert(hooklift_step(&motion, host, HOOKLIFT_SET_DOWN, 1.f) == HOOKLIFT_RELEASE_CONTAINER);
    assert(motion.transfer == HOOKLIFT_GROUND_PHASE);
    assert(hooklift_step(&motion, host, HOOKLIFT_SET_DOWN, 1.f) == HOOKLIFT_RELEASE_CONTAINER);
    host.container_coupled = false;
    assert(hooklift_step(&motion, host, HOOKLIFT_SET_DOWN, 1.f) == HOOKLIFT_NO_ACTION);
    assert(motion.transfer == 1.f);

    assert(hooklift_step(&motion, host, HOOKLIFT_PICK_UP, 1.f) == HOOKLIFT_NO_ACTION);
    assert(motion.transfer == HOOKLIFT_GROUND_PHASE);
    host.pickup_aligned = true;
    assert(hooklift_step(&motion, host, HOOKLIFT_PICK_UP, 1.f) == HOOKLIFT_COUPLE_CONTAINER);
    assert(motion.transfer == HOOKLIFT_GROUND_PHASE);
    host.container_coupled = true;
    host.container_seated = false;
    assert(hooklift_step(&motion, host, HOOKLIFT_PICK_UP, 7.f) == HOOKLIFT_NO_ACTION);
    assert(motion.transfer == 0.f);
    assert(!hooklift_can_drive(motion, host));
    host.container_seated = true;
    assert(hooklift_step(&motion, host, HOOKLIFT_HOLD, 1.f) == HOOKLIFT_LOCK_TRANSPORT);
    host.container_locked = true;
    assert(hooklift_can_drive(motion, host));

    assert(hooklift_step(&motion, host, HOOKLIFT_TIP, 8.f) == HOOKLIFT_NO_ACTION);
    assert(motion.tip == 1.f);
    assert(hooklift_step(&motion, host, HOOKLIFT_SET_DOWN, 8.f) == HOOKLIFT_NO_ACTION);
    assert(motion.tip == 1.f && motion.transfer == 0.f);
    assert(hooklift_step(&motion, host, HOOKLIFT_LOWER_TIP, 7.f) == HOOKLIFT_NO_ACTION);
    assert(motion.tip == 0.f);

    host.container_coupled = false;
    host.container_locked = false;
    assert(hooklift_step(&motion, host, HOOKLIFT_TIP, 8.f) == HOOKLIFT_NO_ACTION);
    assert(motion.tip == 0.f);
    assert(hooklift_step(&motion, host, HOOKLIFT_PICK_UP, 8.f) == HOOKLIFT_COUPLE_CONTAINER);
    assert(hooklift_step(&motion, host, HOOKLIFT_STOW_EMPTY, 7.f) == HOOKLIFT_NO_ACTION);
    assert(motion.transfer == HOOKLIFT_GROUND_PHASE);
    host.pickup_aligned = false;
    assert(hooklift_step(&motion, host, HOOKLIFT_STOW_EMPTY, 7.f) == HOOKLIFT_NO_ACTION);
    assert(motion.transfer == 0.f);

    puts("PASS: hooklift transfer, ground latch, pickup, empty stow and tip interlocks");
    return 0;
}
