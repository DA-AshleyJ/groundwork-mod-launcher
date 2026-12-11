#include "../crane_mechanics_01410.h"

#include <assert.h>
#include <math.h>
#include <stdio.h>

static int near(float a, float b)
{
    return fabsf(a - b) < .001f;
}

static CranePoint place(CraneNodePose pose, CranePoint point)
{
    const float x = pose.rotation[0], y = pose.rotation[1], z = pose.rotation[2], w = pose.rotation[3];
    const CranePoint d = {2 * (y * point.z - z * point.y),
                          2 * (z * point.x - x * point.z),
                          2 * (x * point.y - y * point.x)};
    return (CranePoint){
        point.x + w * d.x + y * d.z - z * d.y + pose.translation.x,
        point.y + w * d.y + z * d.x - x * d.z + pose.translation.y,
        point.z + w * d.z + x * d.y - y * d.x + pose.translation.z,
    };
}

static void same_point(CranePoint a, CranePoint b)
{
    assert(near(a.x, b.x) && near(a.y, b.y) && near(a.z, b.z));
}

static float distance(CranePoint a, CranePoint b)
{
    return hypotf(hypotf(a.x - b.x, a.y - b.y), a.z - b.z);
}

static void same_payout(const CranePose *pose, float payout)
{
    const float wire_length = distance(pose->sheaves[0], pose->block_sheaves[0]) +
                              distance(pose->sheaves[1], pose->block_sheaves[1]);
    assert(near(wire_length, 2 * (.8566f + payout)));
}

int main(void)
{
    CraneMechanics rig = {0};
    CranePose pose;
    CraneCommands input = {.seconds=.1f, .horizontal=1, .vertical=1,
                           .enabled=1, .outriggers=1, .requested_mode=CRANE_OUTRIGGERS};
    crane_pose(&rig, &pose);
    assert(pose.allow_drive);
    const float stowed_length = pose.boom_length_m;
    const float stowed_span = pose.cylinder_span_m;
    crane_step(&rig, &input);
    input.requested_mode = CRANE_KEEP_MODE;
    crane_step(&rig, &input);
    assert(rig.mode == CRANE_OUTRIGGERS && rig.beam_m[0] == 0 && rig.jack_m[0] == 0);
    input.horizontal = input.vertical = 0;
    crane_step(&rig, &input);
    input.horizontal = input.vertical = 1;
    for (unsigned i = 0; i < 60; ++i)
        crane_step(&rig, &input);
    crane_pose(&rig, &pose);
    assert(!pose.allow_drive && near(pose.beam_translation[0].x, 2));
    assert(near(pose.foot_translation[0].y, -.371f));
    for (unsigned i = 1; i < CRANE_OUTRIGGER_COUNT; ++i)
        assert(pose.foot_translation[i].x == 0 && pose.foot_translation[i].y == 0);
    input.enabled = 0;
    input.horizontal = -1;
    crane_step(&rig, &input);
    input.enabled = 1;
    crane_step(&rig, &input);
    assert(near(rig.beam_m[0], 2));

    CraneMechanics slew_test = {.mode=CRANE_BOOM};
    const CraneCommands slew_right = {.seconds=.1f, .horizontal=1, .enabled=1,
                                     .requested_mode=CRANE_KEEP_MODE};
    crane_step(&slew_test, &slew_right);
    crane_step(&slew_test, &slew_right);
    crane_pose(&slew_test, &pose);
    assert(pose.boom_tip.x < 0);

    rig.mode = CRANE_BOOM;
    rig.luff_rad = 1.2217304764f;
    rig.telescope_m = 12;
    rig.payout_m = 2;
    crane_pose(&rig, &pose);
    assert(pose.boom_tip.y > pose.boom_foot.y + 16);
    assert(pose.cylinder_span_m > stowed_span);
    assert(pose.telescope_offsets_m[0] == 0 && pose.telescope_offsets_m[1] == 0);
    assert(pose.telescope_offsets_m[2] > 5 && near(pose.telescope_offsets_m[4], 12));
    assert(pose.boom_length_m > stowed_length + 11);
    for (unsigned i = 0; i < 2; ++i) {
        assert(near(pose.sheaves[i].x, pose.block_sheaves[i].x));
        assert(near(pose.sheaves[i].z, pose.block_sheaves[i].z));
        assert(near(pose.sheaves[i].y - pose.block_sheaves[i].y, 2.8566f));
    }
    assert(!near(pose.sheaves[0].x, pose.sheaves[1].x));
    const float raised_span = pose.cylinder_span_m;
    const float raised_radius = pose.working_radius_m;
    rig.slew_rad = 1.57f;
    crane_pose(&rig, &pose);
    assert(near(raised_span, pose.cylinder_span_m));
    assert(near(raised_radius, pose.working_radius_m));
    same_point(place(pose.barrel, (CranePoint){0, 2.4860f, -2.5454f}), pose.barrel_eye);
    same_point(place(pose.rod, (CranePoint){0, 2.7178f, .7457f}), pose.rod_eye);
    same_point(place(pose.telescope_nodes[4], (CranePoint){.054f, 2.738f, 5.751f}), pose.boom_tip);
    same_point(place(pose.hook, (CranePoint){.0033f, 1.8814f, 5.5557f}), pose.hook_block);

    CraneMechanics luff_test = {.mode=CRANE_BOOM};
    CraneCommands luff = {.seconds=.05f, .vertical=1, .enabled=1,
                          .requested_mode=CRANE_KEEP_MODE};
    crane_step(&luff_test, &luff);
    const float first_luff = luff_test.luff_rad;
    assert(first_luff > 0 && luff_test.vertical_flow > 0 && luff_test.vertical_flow < 1);
    crane_step(&luff_test, &luff);
    assert(luff_test.luff_rad - first_luff > first_luff);
    luff.vertical = 0;
    const float release_angle = luff_test.luff_rad;
    crane_step(&luff_test, &luff);
    assert(luff_test.luff_rad > release_angle && luff_test.vertical_flow < .5f);
    crane_step(&luff_test, &luff);
    assert(luff_test.vertical_flow == 0);
    const float settled_angle = luff_test.luff_rad;
    crane_step(&luff_test, &luff);
    assert(luff_test.luff_rad == settled_angle);
    luff.vertical = -1;
    crane_step(&luff_test, &luff);
    assert(luff_test.luff_rad < settled_angle);

    CraneMechanics reeving = {.mode=CRANE_HOIST, .luff_rad=.6f};
    CraneCommands mixed = {.seconds=.05f, .vertical=1, .enabled=1,
                           .requested_mode=CRANE_KEEP_MODE};
    for (unsigned i = 0; i < 10; ++i)
        crane_step(&reeving, &mixed);
    assert(reeving.payout_m > 0 && reeving.telescope_m == 0);
    mixed.horizontal = 1;
    mixed.vertical = .3f;
    crane_pose(&reeving, &pose);
    for (unsigned i = 0; i < 240; ++i) {
        const float payout = reeving.payout_m;
        const float reach = reeving.telescope_m;
        crane_step(&reeving, &mixed);
        crane_pose(&reeving, &pose);
        if (reeving.telescope_m > reach) {
            assert(reeving.payout_m == payout);
            assert(pose.hook_block.y + .001f >= pose.boom_tip.y - (.8566f + payout));
            same_payout(&pose, payout);
        }
    }
    assert(reeving.telescope_m > 7);

    CraneMechanics combined = {.mode=CRANE_BOOM};
    CraneCommands all_axes = {.seconds=.05f, .horizontal=1, .vertical=1,
                              .telescope=1, .winch=1, .enabled=1,
                              .requested_mode=CRANE_KEEP_MODE};
    for (unsigned i = 0; i < 20; ++i)
        crane_step(&combined, &all_axes);
    assert(combined.slew_rad < -.1f && combined.luff_rad > .06f);
    assert(combined.telescope_m > .8f && combined.payout_m > 1.7f);
    all_axes.winch = 0;
    for (unsigned i = 0; i < 4; ++i)
        crane_step(&combined, &all_axes);
    const float paid_out = combined.payout_m;
    const float extended = combined.telescope_m;
    all_axes.telescope = -1;
    for (unsigned i = 0; i < 14; ++i) {
        crane_step(&combined, &all_axes);
        crane_pose(&combined, &pose);
        same_payout(&pose, paid_out);
        assert(combined.payout_m == paid_out);
    }
    assert(combined.telescope_m < extended && combined.slew_rad < -.25f);

    CraneMechanics suspended = {.mode=CRANE_BOOM, .luff_rad=.5f, .payout_m=2};
    CraneCommands crane_slew = {.seconds=.025f, .horizontal=1, .enabled=1,
                                .requested_mode=CRANE_KEEP_MODE};
    for (unsigned i = 0; i < 8; ++i)
        crane_step(&suspended, &crane_slew);
    crane_pose(&suspended, &pose);
    assert(pose.hook_block.x > pose.boom_tip.x + .05f);
    same_payout(&pose, suspended.payout_m);
    same_point(place(pose.hook, (CranePoint){.0033f, 1.8814f, 5.5557f}), pose.hook_block);
    crane_slew.horizontal = 0;
    float excursion = 0;
    for (unsigned i = 0; i < 640; ++i) {
        crane_step(&suspended, &crane_slew);
        crane_pose(&suspended, &pose);
        same_payout(&pose, suspended.payout_m);
        excursion = fminf(excursion, pose.hook_block.x - pose.boom_tip.x);
    }
    assert(excursion < -.05f);
    assert(near(pose.hook_block.x, pose.boom_tip.x) && near(pose.hook_block.z, pose.boom_tip.z));

    CraneMechanics telescope = {.mode=CRANE_HOIST};
    CraneCommands telescope_out = {.seconds=.1f, .horizontal=1, .enabled=1,
                                   .requested_mode=CRANE_KEEP_MODE};
    float previous[4] = {0};
    for (unsigned i = 0; i < 360; ++i) {
        const float before = telescope.telescope_m;
        crane_step(&telescope, &telescope_out);
        crane_pose(&telescope, &pose);
        unsigned moving = 0;
        for (unsigned section = 0; section < 4; ++section) {
            const float parent = section ? pose.telescope_offsets_m[section - 1] : 0;
            const float stroke = pose.telescope_offsets_m[section] - parent;
            assert(stroke + .0001f >= previous[section] && stroke <= 8);
            moving += fabsf(previous[section] - stroke) > .00005f;
            previous[section] = stroke;
        }
        assert(moving <= 1);
        assert(moving != 0 || telescope.telescope_m - before <= .00005f);
    }
    assert(near(pose.boom_length_m, 38));
    telescope_out.horizontal = -1;
    for (unsigned i = 0; i < 360; ++i)
        crane_step(&telescope, &telescope_out);
    assert(telescope.telescope_m == 0);

    puts("Four-axis crane operation, staged boom, winch isolation and damped two-line hook swing passed.");
}
