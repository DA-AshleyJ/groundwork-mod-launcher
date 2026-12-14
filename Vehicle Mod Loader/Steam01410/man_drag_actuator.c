#include "steam_01410_cargo_layout.h"
#include "man_equipment_identity.h"
#include <stdint.h>
#include <string.h>
#include <xmmintrin.h>

int _fltused = 0;

typedef unsigned char Byte;
typedef struct { float rotation[4], translation[3], padding; } TrackRow;
typedef struct {
    Byte *trailer;
    Byte *flatbed;
    Byte *coupling;
    int has_machine_cargo;
} Drag;

enum {
    MACHINE_STRIDE = 0x620,
    TRAILER_RESTRAINTS = 0x78,
    TRAILER_RESTRAINT_COUNT = 0x80,
    RESTRAINT_STRIDE = 0x48,
    ACTOR = 0x60,
    DRAG = 0x70,
    OWNER = 0x78,
    POWER = 0x80,
    TARGET = 0x81,
    FOCUS = 0x83,
    AXIS = 0x84,
    PHASE = 0x8c,
    BED = 0x90,
    READY = 0x98,
    WITNESS = 0xa0,
    TICK_WORLD = 0xa8,
    TICK = 0xb0,
    OFFER_TICK = 0xc0,
    HOOK_PHASE = 0x100,
    HOOK_OWNER = 0x108,
    HOOK_TICK = 0x110,
    HOOK_WORLD = 0x118,
    TRACK_STEPS = 256
};

static uint64_t qword(const Byte *p) {
    uint64_t value;
    memcpy(&value, p, sizeof value);
    return value;
}
static uint32_t dword(const Byte *p) {
    uint32_t value;
    memcpy(&value, p, sizeof value);
    return value;
}
static float scalar(const Byte *p) {
    float value;
    memcpy(&value, p, sizeof value);
    return value;
}
static void put_float(Byte *p, float value) {
    memcpy(p, &value, sizeof value);
}
static void put_u64(Byte *p, uint64_t value) {
    memcpy(p, &value, sizeof value);
}
static Byte *pointer(const Byte *p) {
    return (Byte *)(uintptr_t)qword(p);
}
static void put_pointer(Byte *p, const Byte *value) {
    put_u64(p, (uintptr_t)value);
}
static int is_id(const Byte *record, unsigned offset, const char *id, unsigned size) {
    if (qword(record + offset + 8) != size) return 0;
    const Byte *name = pointer(record + offset);
    if (!name) return 0;
    for (unsigned i = 0; i < size; i++) {
        if (name[i] != (Byte)id[i]) return 0;
    }
    return 1;
}
static int numbered(const Byte *record, unsigned offset, const char *prefix, unsigned size) {
    return man_numbered_id(pointer(record + offset), qword(record + offset + 8), prefix, size);
}
static int is_tipper(const Byte *record) {
    static const char prefix[] = "runtime-man-hooklift-tipper-";
    return is_id(record, 0x48, "runtime-low-loader-0", 20)
        || numbered(record, 0x48, prefix, sizeof prefix - 1);
}
static int is_drag(const Byte *record) {
    static const char prefix[] = "runtime-man-hooklift-drawbar-";
    return numbered(record, 0x48, prefix, sizeof prefix - 1)
        || is_id(record, 0x48, "man-hooklift-drag-0", 19)
        || is_id(record, 0x48, "runtime-platform-trailer-3", 26);
}
static int is_flatbed(const Byte *record, unsigned offset) {
    return is_id(record, offset, "runtime-low-loader-1", 20)
        || man_cargo_style(pointer(record+offset),qword(record+offset+8));
}
static int is_generator(const Byte *record, unsigned offset) {
    return is_id(record, offset, "runtime-generator-trailer-0", 27);
}
static int restrained_machine(const Byte *fleet, uint64_t count, uint64_t owner,
                              uint64_t index, Byte kind) {
    if (index >= count || index == owner) return 0;
    const Byte *machine = fleet + MACHINE_STRIDE * index;
    return machine[0x604] == 0 && machine[0x616] == kind && qword(machine) >> 63 == 0;
}
static int checked_generator(const Byte *trailers, uint64_t count) {
    int found = 0;
    for (uint64_t i = 0; i < count; i++) {
        const Byte *trailer = trailers + GW_TRAILER_STRIDE * i;
        if (!is_generator(trailer, 0x48)) continue;
        if (found || qword(trailer) != 0 || trailer[0x232] != 0
                || qword(trailer + TRAILER_RESTRAINT_COUNT)) return 0;
        found = 1;
    }
    return found;
}
static int checked_flatbed_cargo(Drag *drag, const Byte *fleet, uint64_t count,
                                 uint64_t owner, const Byte *trailers, uint64_t num_trailers) {
    const Byte *flatbed = drag->flatbed;
    const uint64_t extras = qword(flatbed + 0x68);
    const Byte *extra = pointer(flatbed + 0x60);
    const int primary = dword(flatbed + 0x90) != 2;
    if (extras > count || (extras && !extra)
            || (primary && !restrained_machine(fleet, count, owner,
                    qword(flatbed + 0x88), flatbed[0xb8]))) return 0;
    for (uint64_t i = 0; i < extras; i++, extra += 0x38) {
        if (!restrained_machine(fleet, count, owner, qword(extra), extra[0x30])) return 0;
    }
    drag->has_machine_cargo = primary || extras;
    const uint64_t equipment_count = qword(flatbed + TRAILER_RESTRAINT_COUNT);
    if (!equipment_count) return 1;
    if (equipment_count != 1) return 0;
    const Byte *equipment = pointer(flatbed + TRAILER_RESTRAINTS);
    return equipment && equipment[0x40] == 2 && is_generator(equipment, 8)
        && checked_generator(trailers, num_trailers);
}
static int checked_drag(Drag *drag, Byte *trailers, uint64_t count, uint64_t owner) {
    for (uint64_t i = 0; i < count; i++) {
        Byte *record = trailers + GW_TRAILER_STRIDE * i;
        if (is_drag(record) && record[0x230] == 1 && record[0x232] == 2
                && qword(record) == 1 && qword(record + 8) == owner) {
            if (drag->trailer) return 0;
            drag->trailer = record;
        }
    }
    if (!drag->trailer || dword(drag->trailer + 0x90) != 2 || qword(drag->trailer + 0x68))
        return 0;
    const uint64_t count_couplings = qword(drag->trailer + TRAILER_RESTRAINT_COUNT);
    if (!count_couplings) {
        drag->flatbed = 0;
        return 1;
    }
    if (count_couplings != 1) return 0;
    drag->coupling = pointer(drag->trailer + TRAILER_RESTRAINTS);
    if (!drag->coupling || drag->coupling[0x40] != 2 || !is_flatbed(drag->coupling, 8)) return 0;
    const char *saved_id = (const char *)pointer(drag->coupling + 8);
    const unsigned saved_length = (unsigned)qword(drag->coupling + 16);
    for (uint64_t i = 0; i < count; i++) {
        Byte *record = trailers + GW_TRAILER_STRIDE * i;
        if (record[0x230] == 0 && record[0x232] == 0 && !qword(record)
                && is_id(record, 0x48, saved_id, saved_length)) {
            if (drag->flatbed) return 0;
            drag->flatbed = record;
        }
    }
    return drag->flatbed != 0;
}
static int sample(Byte *coupling, const TrackRow *table, float phase) {
    const float scaled = phase * TRACK_STEPS;
    const unsigned index = (unsigned)scaled;
    const float alpha = scaled - (float)index;
    const TrackRow *first = table + index;
    const TrackRow *next = first + 1;
    const __m128 blend = _mm_set1_ps(alpha);
    const __m128 a = _mm_loadu_ps(first->rotation);
    const __m128 b = _mm_loadu_ps(next->rotation);
    const __m128 curve = _mm_add_ps(a, _mm_mul_ps(_mm_sub_ps(b, a), blend));
    float squared[4];
    _mm_storeu_ps(squared, _mm_mul_ps(curve, curve));
    const float sum = (squared[0] + squared[1]) + (squared[2] + squared[3]);
    if (!(sum >= .5f && sum <= 1.5f)) return 0;
    const __m128 norm = _mm_sqrt_ss(_mm_set_ss(sum));
    _mm_storeu_ps((float *)(coupling + 0x1c),
                  _mm_div_ps(curve, _mm_shuffle_ps(norm, norm, 0)));
    for (unsigned i = 0; i < 3; i++) {
        const float value = first->translation[i];
        put_float(coupling + 0x30 + 4 * i, value + alpha * (next->translation[i] - value));
    }
    return 1;
}

#include "man_hook_body_exchange.h"

static void step_truck_hook(Byte *world, Byte *state, const Byte *actor, uint64_t owner, float dt) {
    if (state[POWER] != 1 || state[TARGET] != 2 || state[FOCUS] != 1
            || pointer(state + ACTOR) != actor || qword(state + OWNER) != owner + 1
            || !(scalar(actor + 0x5e4) <= .01f)) return;
    const uint64_t tick = qword(world + GW_WORLD_TICK);
    if (tick - qword(state + OFFER_TICK) > 1
            || (pointer(state + HOOK_WORLD) == world && qword(state + HOOK_TICK) == tick)) return;
    const float axis = scalar(state + AXIS);
    if (!(axis >= -1 && axis <= 1 && dt > 0 && dt <= 1)) return;
    Byte *body = pointer(state + 0x68);
    if (state[HOOK_BODY_ENABLED]) {
        int ambiguous;
        body=owned_hook_body(world,owner,&ambiguous);
        if (ambiguous) return;
    }
    if (body) {
        const Byte *trailers = pointer(world + GW_WORLD_TRAILERS);
        const uint64_t count = qword(world + GW_WORLD_TRAILER_COUNT);
        const uintptr_t offset = (uintptr_t)body - (uintptr_t)trailers;
        if (!trailers || count > 512 || offset >= count * GW_TRAILER_STRIDE
                || offset % GW_TRAILER_STRIDE || qword(body) != 1 || qword(body + 8) != owner
                || !(state[HOOK_BODY_ENABLED] ? is_hook_body(body) : is_tipper(body))) return;
    }
    float phase = qword(state + HOOK_OWNER) == owner + 1 ? scalar(state + HOOK_PHASE) : 0;
    if (body && !(body[0x232] >= 2 && body[0x232] <= 5)) return;
    if (dt > .15f) dt = .15f;
    const float next = phase - axis * dt / 7.0f;
    phase = next <= 0 ? 0 : (next >= 1 ? 1 : next);
    put_float(state + HOOK_PHASE, phase);
    put_u64(state + HOOK_OWNER, owner + 1);
    put_u64(state + HOOK_TICK, tick);
    put_pointer(state + HOOK_WORLD, world);
    if (body) {
        put_float(body + GW_TRAILER_BED_PHASE, phase);
        body[0x232] = phase == 0 ? 2 : phase == 1 ? 4 : axis > 0 ? 5 : 3;
    }
}

/* Return the exact native flatbed for the post-placement machine-cargo call.
 * The native nested trailer pass applies the restraint and generator pose. */
__declspec(dllexport) Byte *ManDragStep(Byte *world, Byte *state, const TrackRow *table, float dt) {
    if (state[HOOK_BODY_ENABLED] && pointer(state+0x188)) {
        Byte *saved=pointer(state+0x188);
        put_pointer(state+0x188,0);
        if (world && saved==pointer(state+HOOK_LINK)) {
            const Byte *first=pointer(world+GW_WORLD_TRAILERS);
            const uint64_t count=qword(world+GW_WORLD_TRAILER_COUNT);
            const uintptr_t index=(uintptr_t)saved-(uintptr_t)first;
            if (first && count<=512 && index<count*GW_TRAILER_STRIDE && index%GW_TRAILER_STRIDE==0
                    && qword(saved)==1 && qword(saved+8)+1==qword(state+HOOK_OWNER)
                    && is_hook_body(saved) && saved[0x232]==2) {
                /* The stock K/deck binding must not start a second lift
                 * when lowering the seated tipper with the same key. */
                if (scalar(state+HOOK_PHASE)==0 && qword(state+HOOK_OWNER)==qword(saved+8)+1) {
                    saved[0x232]=2;
                    put_float(saved+GW_TRAILER_BED_PHASE,0);
                } else {
                    saved[0x232]=state[0x194];
                    put_float(saved+GW_TRAILER_BED_PHASE,scalar(state+0x190));
                }
            }
        }
    }
    state[READY] = 0;
    put_pointer(state + WITNESS, 0);
    put_pointer(state + BED, 0);
    put_float(state + PHASE, 0);
    if (!world || world[GW_WORLD_ON_FOOT] != 0) return 0;
    Byte *fleet = pointer(world + GW_WORLD_FLEET);
    const uint64_t size = qword(world + GW_WORLD_FLEET_COUNT);
    const uint64_t owner = qword(world + GW_WORLD_ACTIVE_MACHINE);
    if (!fleet || size > 512 || owner >= size) return 0;
    Byte *actor = fleet + MACHINE_STRIDE * owner;
    if (actor[0x616] != 9 || actor[0x604] || qword(actor) >> 63 != 0
            || actor[0x607] != 1 || !is_id(actor, 8, "runtime-spawn-0-man8", 20)) return 0;
    const float speed = scalar(actor + 0x5b4);
    if (!(speed >= -.06f && speed <= .06f)) return 0;
    step_truck_hook(world, state, actor, owner, dt);
    Byte *trailers = pointer(world + GW_WORLD_TRAILERS);
    const uint64_t num_trailers = qword(world + GW_WORLD_TRAILER_COUNT);
    if (!trailers || !num_trailers || num_trailers > 512) return 0;
    Drag drag = {0};
    if (!checked_drag(&drag, trailers, num_trailers, owner)
            || (drag.flatbed && !checked_flatbed_cargo(&drag, fleet, size, owner, trailers, num_trailers)))
        return 0;
    float phase = scalar(drag.trailer + GW_TRAILER_BED_PHASE);
    if (!(phase >= 0 && phase <= 1)) return 0;
    put_pointer(state + WITNESS, drag.trailer);
    put_pointer(state + BED, drag.flatbed);
    put_float(state + PHASE, phase);
    state[READY] = 1;

    const uint64_t tick = qword(world + GW_WORLD_TICK);
    if (pointer(state + TICK_WORLD) == world && qword(state + TICK) == tick)
        return drag.has_machine_cargo ? drag.flatbed : 0;
    put_pointer(state + TICK_WORLD, world);
    put_u64(state + TICK, tick);
    if (tick - qword(state + OFFER_TICK) > 1 || pointer(state + ACTOR) != actor
            || pointer(state + DRAG) != drag.trailer || qword(state + OWNER) != owner + 1
            || state[POWER] != 1 || state[TARGET] != 1 || state[FOCUS] != 1)
        return drag.has_machine_cargo ? drag.flatbed : 0;
    const float axis = scalar(state + AXIS);
    if (!(dt > 0 && dt <= 1.0f && axis >= -1 && axis <= 1) || (axis >= -.02f && axis <= .02f))
        return drag.has_machine_cargo ? drag.flatbed : 0;
    if (dt > .15f) dt = .15f;
    const float next = phase - axis * dt / 7.0f;
    phase = next < 0 ? 0 : (next > 1 ? 1 : next);
    if (!drag.coupling || sample(drag.coupling, table, phase)) {
        put_float(drag.trailer + GW_TRAILER_BED_PHASE, phase);
        put_float(state + PHASE, phase);
    }
    return drag.has_machine_cargo ? drag.flatbed : 0;
}

#include "man_cargo_pose.h"
#include "man_drawbar_exchange.h"

/* Native restraints are stored relative to the parked deck. During placement
 * alone, present the calibrated moving deck instead of the low-loader hitch.
 * Never rewrite offsets, attachments or saved cargo identities. */
__declspec(dllexport) Byte *ManCargoBegin(Byte *world,const TrackRow *tracks,Byte *saved) {
    if (!world || !tracks || !saved) return 0;
    const uint64_t size=qword(world+GW_WORLD_FLEET_COUNT), count=qword(world+GW_WORLD_TRAILER_COUNT);
    Byte *fleet=pointer(world+GW_WORLD_FLEET), *first=pointer(world+GW_WORLD_TRAILERS);
    if (!fleet || !first || size>512 || count>512) return 0;
    for (uint64_t i=0;i<count;++i) {
        Byte *deck=first+i*GW_TRAILER_STRIDE;
        if (qword(deck)!=1 || deck[0x230] || deck[0x232]<2 || deck[0x232]>5 ||
                !is_flatbed(deck,0x48) || (dword(deck+0x90)==2 && !qword(deck+0x68) && !qword(deck+0x80))) continue;
        const uint64_t owner=qword(deck+8);
        if (owner>=size) continue;
        const Byte *actor=fleet+owner*MACHINE_STRIDE;
        if (actor[0x616]!=9 || qword(actor)>>63 || !is_id(actor,8,"runtime-spawn-0-man8",20)) continue;
        int ambiguous;
        if (owned_hook_body(world,owner,&ambiguous)!=deck || ambiguous) return 0;
        Drag cargo={0};
        cargo.flatbed=deck;
        if (!checked_flatbed_cargo(&cargo,fleet,size,owner,first,count)) return 0;
        const float phase=deck[0x232]==2 ? 0 : scalar(deck+GW_TRAILER_BED_PHASE);
        if (!(phase>=0 && phase<=1)) return 0;
        const TrackRow *pose=tracks+10*HOOK_TRACK_COUNT+(unsigned)(phase*1024+.5f);
        float q[4],offset[3],root_q[4],world_q[4],world_xyz[3];
        man_deck_pose(pose->rotation,pose->translation,q,offset);
        memcpy(root_q,deck+0x178,sizeof root_q);
        flatbed_multiply(root_q,q,world_q);
        flatbed_rotate(root_q,offset,world_xyz);
        for (unsigned k=0;k<3;++k) world_xyz[k]+=scalar(deck+0x188+k*4);
        memcpy(saved,deck+0x178,28);
        memcpy(deck+0x178,world_q,sizeof world_q);
        memcpy(deck+0x188,world_xyz,sizeof world_xyz);
        return deck;
    }
    return 0;
}

#include "man_tub.h"
