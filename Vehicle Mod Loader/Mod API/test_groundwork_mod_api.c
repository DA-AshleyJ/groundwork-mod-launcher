#include "groundwork_mod_api.h"

#include <assert.h>
#include <math.h>
#include <stdio.h>

#define LIVE (GWS_FOCUSED | GWS_DRIVE_DIVERTED)
#define HYDRAULICS (GWS_PTO_ON | GWS_PRESSURISED)

static GwsHookliftOutput tick(GwsHooklift *mod, const GwsHookliftSnapshot *s,
                              uint32_t mode, uint32_t flags) {
    const GwsHookliftInput input = {
        .size = sizeof input, .abi_version = GWS_MOD_API_V1,
        .requested_mode = mode, .flags = flags, .elapsed_seconds = .1f
    };
    GwsHookliftOutput command = { .size = sizeof command, .abi_version = GWS_MOD_API_V1 };
    assert(gws_hooklift_tick_v1(mod, s, &input, &command) == GWS_OK);
    assert(command.truck_id == s->truck_id && command.expected_revision == s->revision);
    assert(command.body_id == s->body_id && command.expected_owner_id == s->owner_id);
    if (command.flags & GWS_WANT_DRIVE_DIVERSION)
        assert(!(command.flags & GWS_ALLOW_DRIVE));
    return command;
}

static void apply_motion(GwsHookliftSnapshot *s, GwsHookliftOutput command) {
    assert(command.expected_revision == s->revision && command.body_id == s->body_id &&
           command.expected_owner_id == s->owner_id);
    if (command.joint_targets & GWS_ARM_TARGET)
        s->lift_phase = command.lift_target;
    if (command.joint_targets & GWS_TIP_TARGET)
        s->tip_phase = command.tip_target;
    if (command.joint_targets & GWS_JIB_TARGET) {
        assert(s->jib_m == command.expected_jib_m);
        s->jib_m = command.jib_target_m;
    }
    if (command.joint_targets || command.action)
        ++s->revision;
}

struct BodyFixture {
    GwsHookliftSnapshot *state;
    float empty_mass_kg;
    float cargo_m3;
    GwsPoint3 body_origin;
};

static int32_t apply_attachment(void *world, const GwsHookliftAttachment *change) {
    struct BodyFixture *body = world;
    GwsHookliftSnapshot *s = body->state;
    const uint32_t constraint = !s->owner_id ? GWS_BODY_FREE :
        (s->state_flags & GWS_LOCKED ? GWS_BODY_TRANSPORT_LOCKED : GWS_BODY_ON_HOOK);
    if (s->body_id != change->body_id || s->owner_id != change->expected_owner_id ||
        s->revision != change->expected_revision || constraint != change->expected_constraint)
        return GWS_ATTACHMENT_CONFLICT;
    s->owner_id = change->next_owner_id;
    if (change->next_constraint == GWS_BODY_TRANSPORT_LOCKED)
        s->state_flags |= GWS_LOCKED;
    else
        s->state_flags &= ~GWS_LOCKED;
    ++s->revision;
    return GWS_OK;
}

int main(void) {
    const GwsPoint3 hinge = {{0.f, 1.4f, -4.4f}};
    for (int side = -1; side <= 1; side += 2) {
        const GwsPoint3 base = {{side * .8532f, 1.415f, -1.088619f}};
        const GwsPoint3 stowed_eye = {{base.xyz[0], 1.583f, .247854f}};
        GwsTipperRamPose pose;
        for (unsigned tenth = 0; tenth <= 480; ++tenth) {
            const float angle = -(float)tenth * .00174532925f;
            assert(gws_tipper_ram_pose_v1(&hinge, &base, &stowed_eye, angle,
                                          1.10f, .12f, &pose) == GWS_OK);
            const float reach = pose.stage_start_m[3] + pose.stage_length_m;
            for (unsigned i = 0; i < 3; ++i) {
                assert(pose.lower_eye.xyz[i] == base.xyz[i]);
                assert(fabsf(base.xyz[i] + reach * pose.axis.xyz[i] -
                             pose.upper_eye.xyz[i]) < .00001f);
                assert(pose.stage_length_m -
                       (pose.stage_start_m[i+1] - pose.stage_start_m[i]) >= .12f);
            }
        }
        assert(fabsf(pose.upper_eye.xyz[1] - 4.9764f) < .001f);
        assert(gws_tipper_ram_pose_v1(&hinge, &base, &stowed_eye, -1.3f,
                                      1.10f, .12f, &pose) == GWS_INVALID_ARGUMENT);
    }
    assert(gws_mod_api_version() == GWS_MOD_API_V1);
    assert(!gws_hooklift_create_v1(0));
    GwsHooklift *mod = gws_hooklift_create_v1(91);
    assert(mod);

    GwsHookliftSnapshot s = {
        .size = sizeof s, .abi_version = GWS_MOD_API_V1, .truck_id = 91,
        .body_id = 340, .owner_id = 91, .revision = 1, .body_kind = GWS_BULK_TIPPER,
        .state_flags = GWS_PARKED | GWS_SUPPORTED | GWS_SEATED | GWS_LOCKED | HYDRAULICS,
        .jib_m = 2.5f, .safe_jib_min_m = 2.2f, .safe_jib_max_m = 2.6f, .jib_rate_mps = .45f
    };
    struct BodyFixture body = { &s, 2900.f, 5.f, {{0.f, .18f, -9.28f}} };
    const uint32_t base_profiles = GWS_PROFILE_DRIVE | GWS_PROFILE_HOOKLIFT;
    uint32_t profiles = 0;
    assert(gws_hooklift_profiles_v1(&s, &profiles) == GWS_OK);
    assert(profiles == (base_profiles | GWS_PROFILE_BULK_TIPPER));
    s.owner_id = 42;
    assert(gws_hooklift_profiles_v1(&s, &profiles) == GWS_OK);
    assert(profiles == base_profiles);
    s.owner_id = 91;

    GwsHookliftOutput o = tick(mod, &s, GWS_BODY, GWS_FOCUSED | GWS_FORWARD);
    assert(o.mode == GWS_BODY && o.flags == GWS_WANT_DRIVE_DIVERSION);
    assert(o.body_features == (GWS_CAN_TIP | GWS_HAS_TAILGATE));
    assert(!tick(mod, &s, GWS_KEEP_MODE, LIVE | GWS_FORWARD).joint_targets);
    assert(tick(mod, &s, GWS_KEEP_MODE, LIVE).flags & GWS_HYDRAULICS_ARMED);
    o = tick(mod, &s, GWS_KEEP_MODE, LIVE | GWS_RIGHT);
    assert(o.action == GWS_SET_TAILGATE && o.body_extra_enabled);
    ++s.revision;
    s.state_flags |= GWS_TAILGATE_OPEN;
    assert(!tick(mod, &s, GWS_KEEP_MODE, LIVE | GWS_RIGHT).action);

    for (int n = 0; n < 94; ++n)
        apply_motion(&s, tick(mod, &s, GWS_KEEP_MODE, LIVE | GWS_FORWARD));
    assert(s.tip_phase == 1.f);
    uint32_t tipped_rev = (uint32_t)s.revision;
    s.state_flags &= ~GWS_PRESSURISED;
    assert(!tick(mod, &s, GWS_KEEP_MODE, LIVE | GWS_REVERSE).joint_targets);
    s.state_flags |= GWS_PRESSURISED;
    assert(!tick(mod, &s, GWS_KEEP_MODE, LIVE | GWS_REVERSE).joint_targets);
    assert(s.revision == tipped_rev);
    tick(mod, &s, GWS_KEEP_MODE, LIVE);
    for (int n = 0; n < 86; ++n)
        apply_motion(&s, tick(mod, &s, GWS_KEEP_MODE, LIVE | GWS_REVERSE));
    assert(s.tip_phase == 0.f);

    tick(mod, &s, GWS_HOOKLIFT, LIVE);
    o = tick(mod, &s, GWS_KEEP_MODE, LIVE | GWS_FORWARD);
    assert(o.action == GWS_UNLOCK_BODY && !o.joint_targets);
    assert(gws_hooklift_commit_attachment_v1(&s, &o, apply_attachment, &body) == GWS_OK);
    s.state_flags &= ~(GWS_SEATED | GWS_SUPPORTED);
    assert(gws_hooklift_profiles_v1(&s, &profiles) == GWS_OK);
    assert(profiles == base_profiles);
    for (int n = 0; n < 88; ++n) {
        o = tick(mod, &s, GWS_KEEP_MODE, LIVE | GWS_FORWARD);
        assert(o.action != GWS_RELEASE_BODY);
        apply_motion(&s, o);
    }
    assert(s.lift_phase > .9f);
    s.state_flags |= GWS_SUPPORTED;
    o = tick(mod, &s, GWS_KEEP_MODE, LIVE | GWS_FORWARD);
    assert(o.action == GWS_RELEASE_BODY && o.body_id == 340);
    s.state_flags &= ~GWS_SUPPORTED;
    assert(gws_hooklift_commit_attachment_v1(&s, &o, apply_attachment, &body) == GWS_ATTACHMENT_CONFLICT);
    s.state_flags |= GWS_SUPPORTED;
    s.state_flags &= ~GWS_PRESSURISED;
    assert(gws_hooklift_commit_attachment_v1(&s, &o, apply_attachment, &body) == GWS_ATTACHMENT_CONFLICT);
    s.state_flags |= GWS_PRESSURISED;
    assert(gws_hooklift_commit_attachment_v1(&s, &o, apply_attachment, &body) == GWS_OK);
    assert(!s.owner_id && s.body_id == 340 && body.empty_mass_kg == 2900.f &&
           body.cargo_m3 == 5.f && body.body_origin.xyz[2] == -9.28f);
    assert(gws_hooklift_commit_attachment_v1(&s, &o, apply_attachment, &body) == GWS_ATTACHMENT_CONFLICT);

    s.body_id = 341;
    s.owner_id = 0;
    ++s.revision;
    s.body_kind = GWS_FLATBED;
    s.state_flags = GWS_PARKED | GWS_SUPPORTED | GWS_ALIGNED | HYDRAULICS;
    assert(!tick(mod, &s, GWS_KEEP_MODE, LIVE | GWS_REVERSE).action);
    tick(mod, &s, GWS_KEEP_MODE, LIVE);
    o = tick(mod, &s, GWS_KEEP_MODE, LIVE | GWS_REVERSE);
    assert(o.action == GWS_COUPLE_BODY && o.body_id == 341 && !o.expected_owner_id);
    assert(o.expected_revision != tipped_rev);
    assert(gws_hooklift_commit_attachment_v1(&s, &o, apply_attachment, &body) == GWS_OK);
    assert(s.owner_id == 91 && s.body_id == 341);
    for (int n = 0; n < 80; ++n)
        apply_motion(&s, tick(mod, &s, GWS_KEEP_MODE, LIVE | GWS_REVERSE));
    assert(s.lift_phase == 0.f);
    s.state_flags |= GWS_SEATED;
    o = tick(mod, &s, GWS_KEEP_MODE, LIVE);
    assert(o.action == GWS_LOCK_BODY);
    assert(gws_hooklift_commit_attachment_v1(&s, &o, apply_attachment, &body) == GWS_OK);
    assert(gws_hooklift_profiles_v1(&s, &profiles) == GWS_OK);
    assert(profiles == (base_profiles | GWS_PROFILE_FLATBED));
    o = tick(mod, &s, GWS_BODY, LIVE);
    assert(o.body_features == GWS_CAN_SECURE_LOAD);
    assert(!tick(mod, &s, GWS_KEEP_MODE, LIVE | GWS_FORWARD).joint_targets);
    o = tick(mod, &s, GWS_KEEP_MODE, LIVE | GWS_RIGHT);
    assert(o.action == GWS_SET_LOAD_SECUREMENT && o.body_extra_enabled);

    tick(mod, &s, GWS_DRIVE, GWS_FOCUSED);
    assert(tick(mod, &s, GWS_KEEP_MODE, GWS_FOCUSED).flags & GWS_ALLOW_DRIVE);

    s.body_id = 0;
    s.body_kind = GWS_BODY_UNKNOWN;
    s.owner_id = 0;
    s.state_flags = GWS_PARKED | GWS_JIB_MANUAL | HYDRAULICS;
    assert(gws_hooklift_profiles_v1(&s, &profiles) == GWS_OK);
    assert(profiles == base_profiles);
    tick(mod, &s, GWS_HOOKLIFT, LIVE);
    o = tick(mod, &s, GWS_KEEP_MODE, LIVE | GWS_RIGHT);
    assert(o.joint_targets == GWS_JIB_TARGET && o.action == GWS_MOVE_JIB);
    assert(o.jib_target_m > s.jib_m && o.jib_target_m <= s.safe_jib_max_m);
    apply_motion(&s, o);

    GwsHookliftInput invalid = {
        .size = sizeof invalid, .abi_version = GWS_MOD_API_V1,
        .requested_mode = GWS_KEEP_MODE, .flags = LIVE | GWS_RIGHT, .elapsed_seconds = NAN
    };
    assert(gws_hooklift_tick_v1(mod, &s, &invalid, &o) == GWS_INVALID_ARGUMENT);
    assert(!o.flags && !o.joint_targets);
    invalid.abi_version = 2;
    assert(gws_hooklift_tick_v1(mod, &s, &invalid, &o) == GWS_ABI_MISMATCH);
    gws_hooklift_destroy_v1(mod);
    puts("PASS: DLL API, native input arbitration, tilt, drop/pickup, body detection and telescope");
    return 0;
}
