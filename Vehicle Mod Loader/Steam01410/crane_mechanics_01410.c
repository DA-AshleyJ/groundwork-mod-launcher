#include "crane_mechanics_01410.h"

#include <math.h>
#include <string.h>

/* Anchor and tip positions from the LTM1050 donor at transport pose:
   bodyYRot, mainArm1, mainHydraulic, mainHydPunchRef and wireJoint. */
static const CranePoint deck_pivot = {0, 1.933f, -2.260f};
static const CranePoint boom_foot = {0, 3.7651f, -4.7864f};
static const CranePoint lower_eye = {0, 2.4860f, -2.5454f};
static const CranePoint upper_eye = {0, 2.7178f, .7457f};
static const CranePoint tip_sheave = {.054f, 2.738f, 5.751f};
static const CranePoint stowed_hook = {.0033f, 1.8814f, 5.5557f};
static const float pi = 3.14159265359f;
static const float luff_max = 1.2217304764f; /* 70 degrees */
/* Keep the donor's nested sleeves within overlap at the LTM's nominal 38 m.
   The imported stowed pin-to-sheave vector is (0.054, -1.0271, 10.5374) m. */
static const float telescope_max = 27.44866f;
static const float stowed_rope_drop = .8566f;
static const float payout_max = 100.0f;
static const float telescope_rate = .96f;
static const float flow_acceleration = 5.0f;
static const float flow_braking = 8.0f;
/* Stroke from each authored pad to the level tyre contact plane. */
static const float jack_travel[CRANE_OUTRIGGER_COUNT] = {.371f, .371f, .575f, .577f};

static float limit(float value, float lo, float hi)
{
    return fminf(hi, fmaxf(lo, value));
}

static CranePoint plus(CranePoint a, CranePoint b)
{
    return (CranePoint){a.x + b.x, a.y + b.y, a.z + b.z};
}

static CranePoint minus(CranePoint a, CranePoint b)
{
    return (CranePoint){a.x - b.x, a.y - b.y, a.z - b.z};
}

static CranePoint times(CranePoint point, float factor)
{
    return (CranePoint){point.x * factor, point.y * factor, point.z * factor};
}

static CranePoint cross(CranePoint a, CranePoint b)
{
    return (CranePoint){a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z,
                        a.x * b.y - a.y * b.x};
}

static float dot(CranePoint a, CranePoint b)
{
    return a.x * b.x + a.y * b.y + a.z * b.z;
}

static float magnitude(CranePoint point)
{
    return sqrtf(dot(point, point));
}

static CranePoint slew_offset(CranePoint local, float slew)
{
    const float c = cosf(slew), s = sinf(slew);
    return (CranePoint){c * local.x + s * local.z, local.y, c * local.z - s * local.x};
}

static CranePoint deck_point(CranePoint point, float slew)
{
    return plus(deck_pivot, slew_offset(minus(point, deck_pivot), slew));
}

static CranePoint on_boom(CranePoint authored, float extra, float luff, float slew)
{
    CranePoint relative = minus(authored, boom_foot);
    const float c = cosf(luff), s = sinf(luff);
    relative.z += extra;
    const CranePoint rotated = {relative.x, c * relative.y + s * relative.z,
                               c * relative.z - s * relative.y};
    return deck_point(plus(boom_foot, rotated), slew);
}

static CranePoint rotate(CranePoint point, CranePoint q, float w)
{
    const CranePoint first = times(cross(q, point), 2);
    return plus(point, plus(times(first, w), cross(q, first)));
}

static CraneNodePose node_pose(CranePoint authored, CranePoint current, CranePoint q, float w)
{
    const CranePoint rotated = rotate(authored, q, w);
    return (CraneNodePose){minus(current, rotated), {q.x, q.y, q.z, w}};
}

static float telescope_stop(float current, float direction)
{
    const float stroke = telescope_max * .25f;
    if (direction > 0) {
        for (unsigned step = 1; step < 4; ++step) {
            const float stop = step * stroke;
            if (current < stop)
                return stop;
        }
        return telescope_max;
    }
    for (unsigned step = 3; step > 0; --step) {
        const float stop = step * stroke;
        if (current > stop)
            return stop;
    }
    return 0;
}

static float flow_travel(float *flow, float target, float dt)
{
    const float initial = *flow;
    const float change = target - initial;
    const float rate = fabsf(target) < fabsf(initial) ? flow_braking : flow_acceleration;
    const float time_to_target = fabsf(change) / rate;
    const float ramp_time = fminf(dt, time_to_target);
    *flow = dt >= time_to_target ? target : initial + copysignf(rate * ramp_time, change);
    return (initial + *flow) * .5f * ramp_time + *flow * (dt - ramp_time);
}

static float approach_limit(float target, float distance, float rate)
{
    const float limit_flow = sqrtf(2 * flow_braking * fabsf(distance) / rate);
    return copysignf(fminf(fabsf(target), limit_flow), target);
}

static void clear_flows(CraneMechanics *rig)
{
    rig->horizontal_flow = rig->vertical_flow = 0;
    rig->telescope_flow = rig->winch_flow = 0;
}

static float hydraulic_axis(float input)
{
    return !isfinite(input) || fabsf(input) < .08f ? 0 : limit(input, -1, 1);
}

static void step_hoist(CraneMechanics *rig, float telescope, float winch, float dt)
{
    const float available = telescope_stop(rig->telescope_m, telescope) - rig->telescope_m;
    const float telescope_target = approach_limit(telescope, available, telescope_rate);
    const float winch_limit = winch > 0 ? payout_max : 0;
    const float winch_target = approach_limit(winch, winch_limit - rig->payout_m, 2.0f);
    const float travel = flow_travel(&rig->telescope_flow, telescope_target, dt) * telescope_rate;
    if (travel != 0) {
        const float stop = telescope_stop(rig->telescope_m, travel);
        const float next = rig->telescope_m + travel;
        rig->telescope_m = travel > 0 ? fminf(stop, next) : fmaxf(stop, next);
        if (rig->telescope_m == stop)
            rig->telescope_flow = 0;
    }
    rig->payout_m = limit(rig->payout_m + flow_travel(&rig->winch_flow, winch_target, dt) * 2.0f,
                         0, payout_max);
}

static void step_hydraulics(CraneMechanics *rig, const CraneCommands *input, float dt)
{
    if (input->requested_mode <= CRANE_HOIST && input->requested_mode != rig->mode) {
        rig->mode = input->requested_mode;
        rig->need_neutral = 1;
        clear_flows(rig);
        return;
    }
    if (!input->enabled) {
        rig->need_neutral = 1;
        clear_flows(rig);
        return;
    }
    if (dt == 0)
        return;

    float x = hydraulic_axis(input->horizontal);
    float y = hydraulic_axis(input->vertical);
    const float telescope = hydraulic_axis(input->telescope);
    const float winch = hydraulic_axis(input->winch);
    if (rig->need_neutral) {
        if (x == 0 && y == 0 && telescope == 0 && winch == 0)
            rig->need_neutral = 0;
        return;
    }
    if (rig->mode == CRANE_DRIVING)
        return;

    if (rig->mode == CRANE_HOIST) {
        /* A diagonal stick must never change the winch while telescoping.
           Settle the previous function before letting the next one move. */
        if (fabsf(x) >= fabsf(y)) {
            y = 0;
            x = rig->winch_flow == 0 ? x : 0;
        } else {
            x = 0;
            y = rig->telescope_flow == 0 ? y : 0;
        }
        step_hoist(rig, x, y, dt);
        return;
    }
    if (rig->mode == CRANE_BOOM) {
        y = approach_limit(y, (y > 0 ? luff_max : 0) - rig->luff_rad, pi / 36.0f);
    }

    const float dx = flow_travel(&rig->horizontal_flow, x, dt);
    const float dy = flow_travel(&rig->vertical_flow, y, dt);
    switch (rig->mode) {
    case CRANE_OUTRIGGERS:
        for (unsigned i = 0; i < CRANE_OUTRIGGER_COUNT; ++i) {
            if (!(input->outriggers & (1u << i)))
                continue;
            rig->beam_m[i] = limit(rig->beam_m[i] + dx * .5f, 0, 2);
            rig->jack_m[i] = limit(rig->jack_m[i] + dy * .1f, 0, jack_travel[i]);
        }
        break;
    case CRANE_BOOM:
        /* Positive input is right. The model's left side is +X. */
        rig->slew_rad = remainderf(rig->slew_rad - dx * (pi / 18.0f), 2 * pi);
        rig->luff_rad = limit(rig->luff_rad + dy * (pi / 36.0f), 0, luff_max);
        step_hoist(rig, telescope, winch, dt);
        break;
    }
}

static void step_hook(CraneMechanics *rig, float dt)
{
    const CranePoint tip = on_boom(tip_sheave, rig->telescope_m, rig->luff_rad, rig->slew_rad);
    if (!rig->hook_started) {
        rig->last_tip = tip;
        rig->hook_started = 1;
        return;
    }

    const float length = stowed_rope_drop + rig->payout_m;
    const float gravity = 9.81f;
    const float damping = .85f;
    const float max_swing = .42f;
    CranePoint tip_velocity = times(minus(tip, rig->last_tip), 1 / dt);
    tip_velocity.y = 0;
    const CranePoint velocity_change = minus(tip_velocity, rig->tip_velocity);
    const CranePoint tip_acceleration = times(velocity_change, (1 - expf(-14 * dt)) / dt);
    rig->last_tip = tip;
    rig->tip_velocity = plus(rig->tip_velocity, times(tip_acceleration, dt));

    const CranePoint restoring = times(rig->hook_swing, -gravity / length);
    const CranePoint drag = times(rig->hook_velocity, -damping);
    const CranePoint acceleration = plus(plus(restoring, drag), times(tip_acceleration, -1 / length));
    rig->hook_velocity = plus(rig->hook_velocity, times(acceleration, dt));
    rig->hook_swing = plus(rig->hook_swing, times(rig->hook_velocity, dt));

    const float swing = magnitude(rig->hook_swing);
    if (swing > max_swing) {
        const CranePoint outward = times(rig->hook_swing, 1 / swing);
        rig->hook_swing = times(outward, max_swing);
        rig->hook_velocity = minus(rig->hook_velocity,
                                   times(outward, fmaxf(0, dot(outward, rig->hook_velocity))));
    }
}

void crane_step(CraneMechanics *rig, const CraneCommands *input)
{
    const float dt = isfinite(input->seconds) ? limit(input->seconds, 0, .1f) : 0;
    step_hydraulics(rig, input, dt);
    if (dt >= .0001f)
        step_hook(rig, dt);
}

void crane_pose(const CraneMechanics *rig, CranePose *pose)
{
    memset(pose, 0, sizeof *pose);
    const float reach = limit(rig->telescope_m, 0, telescope_max);
    const float stage_stroke = telescope_max * .25f;
    const float luff = limit(rig->luff_rad, 0, luff_max);
    const float slew = rig->slew_rad;
    const float paid_out = stowed_rope_drop + limit(rig->payout_m, 0, payout_max);

    /* Distal sections slide first. Section 6 is attached to section 5. */
    float offset = 0;
    for (unsigned i = 0; i < 4; ++i) {
        offset += limit(reach - (float)(3u - i) * stage_stroke, 0, stage_stroke);
        pose->telescope_offsets_m[i] = offset;
    }
    pose->telescope_offsets_m[4] = offset;
    pose->boom_foot = deck_point(boom_foot, slew);
    pose->boom_tip = on_boom(tip_sheave, reach, luff, slew);
    pose->barrel_eye = deck_point(lower_eye, slew);
    pose->rod_eye = on_boom(upper_eye, 0, luff, slew);
    pose->cylinder_span_m = magnitude(minus(pose->rod_eye, pose->barrel_eye));
    pose->boom_length_m = magnitude(minus(pose->boom_tip, pose->boom_foot));
    pose->working_radius_m = hypotf(pose->boom_tip.x - deck_pivot.x,
                                    pose->boom_tip.z - deck_pivot.z);
    const float sy = sinf(slew * .5f), cy = cosf(slew * .5f);
    const float sx = -sinf(luff * .5f), cx = cosf(luff * .5f);
    const CranePoint yaw = {0, sy, 0};
    const CranePoint boom_rotation = {cy * sx, sy * cx, -sy * sx};
    const float boom_w = cy * cx;
    pose->deck = node_pose(deck_pivot, deck_pivot, yaw, cy);
    pose->boom = node_pose(boom_foot, pose->boom_foot, boom_rotation, boom_w);

    const CranePoint swing = rig->hook_swing;
    const CranePoint cord = {swing.x, -sqrtf(1 - dot(swing, swing)), swing.z};
    const float tilt_w = sqrtf((1 - cord.y) * .5f);
    const CranePoint tilt = {-cord.z / (2 * tilt_w), 0, cord.x / (2 * tilt_w)};
    const CranePoint hook_rotation = plus(plus(times(tilt, cy), times(yaw, tilt_w)), cross(tilt, yaw));
    const CranePoint across = slew_offset((CranePoint){.082f, 0, 0}, slew);
    const CranePoint block_across = rotate(across, tilt, tilt_w);
    const CranePoint difference = minus(block_across, across);
    const float along_cord = dot(difference, cord);
    const float squared_payout = paid_out * paid_out;
    /* The two reeved legs share a fixed total length as the block tilts. */
    const float span = paid_out * sqrtf((squared_payout - dot(difference, difference)) /
                                        (squared_payout - along_cord * along_cord));
    pose->hook_block = plus(pose->boom_tip, times(cord, span));
    pose->hook = node_pose(stowed_hook, pose->hook_block, hook_rotation, tilt_w * cy);
    for (unsigned line = 0; line < 2; ++line) {
        const float side = line ? 1.0f : -1.0f;
        pose->sheaves[line] = plus(pose->boom_tip, times(across, side));
        pose->block_sheaves[line] = plus(pose->hook_block, times(block_across, side));
    }
    for (unsigned stage = 0; stage < CRANE_TELESCOPE_COUNT; ++stage) {
        const CranePoint pivot = on_boom(boom_foot, pose->telescope_offsets_m[stage], luff, slew);
        pose->telescope_nodes[stage] = node_pose(boom_foot, pivot, boom_rotation, boom_w);
    }

    const CranePoint rest_axis = minus(upper_eye, lower_eye);
    const CranePoint from = times(rest_axis, 1.0f / magnitude(rest_axis));
    const CranePoint to = times(minus(pose->rod_eye, pose->barrel_eye), 1.0f / pose->cylinder_span_m);
    const CranePoint axis = cross(from, to);
    const float alignment = 1 + from.x * to.x + from.y * to.y + from.z * to.z;
    const float q_length = hypotf(magnitude(axis), alignment);
    const CranePoint ram_q = q_length > .0001f ? times(axis, 1.0f / q_length)
                                                : (CranePoint){1, 0, 0};
    const float ram_w = q_length > .0001f ? alignment / q_length : 0;
    pose->barrel = node_pose(lower_eye, pose->barrel_eye, ram_q, ram_w);
    pose->rod = node_pose(upper_eye, pose->rod_eye, ram_q, ram_w);

    pose->allow_drive = rig->mode == CRANE_DRIVING;
    for (unsigned leg = 0; leg < CRANE_OUTRIGGER_COUNT; ++leg) {
        const float beam = limit(rig->beam_m[leg], 0, 2);
        const float jack = limit(rig->jack_m[leg], 0, jack_travel[leg]);
        const float side = leg % 2u ? -1.0f : 1.0f;
        pose->beam_translation[leg].x = side * beam;
        pose->foot_translation[leg] = (CranePoint){side * beam, -jack, 0};
        if (beam > .001f || jack > .001f)
            pose->allow_drive = 0;
    }
}
