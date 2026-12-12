#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#include <math.h>
#include <stdint.h>
#include <string.h>

typedef struct {float x,y,z;} WheelPoint;
enum {PART_COUNT=6, BINDING_COUNT=64, FLEET=0x2e50, FLEET_COUNT=0x2e58, FLEET_RECORD_SIZE=0x620};
static const char *const part_names[PART_COUNT]={"EWR_FL","EWR_FR","EWR_RL","EWR_RR","EWR_SteerL","EWR_SteerR"};
typedef struct {
    const void *ecs;
    uint64_t fleet_index;
    uint64_t root;
    uint64_t parts[PART_COUNT];
    float last,roll[4]; int ready;
} VisualBinding;

typedef struct {
    float rotation[4];
    WheelPoint translation;
    WheelPoint scale;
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

static void drive(unsigned char *,float,float,float,float);
typedef void (*DriveFn)(unsigned char *,float,float,float,float);
__declspec(dllexport) DriveFn EwrBind(const void *ecs, uint64_t fleet_index,
                                                     const void *tree, uint64_t height)
{
    if (ecs == NULL || fleet_index > INT32_MAX)
        return NULL;
    const uint64_t root = find_named_entity(tree, height, "!GWS_EWR130E____");
    if (root == 0)
        return NULL;

    VisualBinding candidate = {.ecs = ecs, .fleet_index = fleet_index, .root = root};
    for (unsigned part = 0; part < PART_COUNT; ++part) {
        candidate.parts[part] = find_named_entity(tree, height, part_names[part]);
        if (candidate.parts[part] == 0)
            return NULL;
    }

    AcquireSRWLockExclusive(&visual_lock);
    VisualBinding *vacant = NULL;
    for (unsigned index = 0; index < BINDING_COUNT; ++index) {
        VisualBinding *binding = &bindings[index];
        if (binding->ecs == ecs && binding->fleet_index == fleet_index) {
            if (binding->root==candidate.root && memcmp(binding->parts,candidate.parts,sizeof(candidate.parts))==0) {
                ReleaseSRWLockExclusive(&visual_lock);
                return drive;
            }
            vacant = binding;
            break;
        }
        if (binding->ecs == NULL && vacant == NULL)
            vacant = binding;
    }
    if (vacant != NULL)
        *vacant = candidate;
    ReleaseSRWLockExclusive(&visual_lock);
    return vacant ? drive : NULL;
}

static void write_transform(TransformColumn column, const NativeTransform *value, uint32_t tick)
{
    if (memcmp(column.transform, value, sizeof(*value)) == 0)
        return;
    memcpy(column.transform, value, sizeof(*value));
    memcpy(column.changed, &tick, sizeof(tick));
}

#define AXLE 2.735f
#define RADIUS .5105f
#define HALF_TRACK 1.115f
#define LOCK .59341195f
#define RATE 1.22173048f
#define F(r,o) (*(float *)((r)+(o)))
static float limit(float x,float a) {return fmaxf(-a,fminf(a,x));}
static void drive(unsigned char *r,float speed,float diff,float dt,float raw)
{
    if (!(dt>0 && dt<1) || !isfinite(speed+diff+raw)) return;
    const float old=F(r,0x5a0);
    const float steer=limit(F(r,0x5bc),LOCK);
    // Native independent travel channels reverse the differential on backing up.
    float request=(speed < -.012f ? diff : -diff);
    if (fabsf(speed)>.01f) request*=2.f;
    if (fabsf(speed)<.01f && fabsf(diff)<.018f) request=0.f;
    const float target=limit(request,1.f)*LOCK;
    const float angle=steer+limit(target-steer,dt*RATE);
    float throttle=limit(speed*(1.f+fminf(1.f,2.f*fabsf(diff))),1.f);
    // Donor 30/15 km/h road limits. Ease off at lock and ramp road speed.
    const float vmax=throttle<0.f ? 4.166667f : 8.333333f;
    const float lateral_limit=sqrtf(3.25f*AXLE/fmaxf(.01f,fabsf(tanf(angle))));
    const float desired=throttle*fminf(vmax,lateral_limit);
    const float prev=F(r,0x5b4);
    const float rate=(prev*desired<0 || fabsf(desired)<fabsf(prev))?4.6f:1.95f;
    speed=prev+limit(desired-prev,dt*rate);
    if (fabsf(speed)<.015f && fabsf(desired)<.015f) speed=0;

    const float ds=speed*dt, turn=ds*tanf(angle)/AXLE;
    // The native solver adds ds along the new heading. Apply just the
    // difference between that vector and the centre of a rear-axle arc.
    const float mid=old+turn*.5f, heading=old+turn;
    const float offset=2.f*1.364f*sinf(turn*.5f);
    F(r,0x594)+=offset*cosf(mid)+ds*(sinf(mid)-sinf(heading));
    F(r,0x59c)+=-offset*sinf(mid)+ds*(cosf(mid)-cosf(heading));
    F(r,0x5a0)=remainderf(heading,6.283185307f);
    F(r,0x5b4)=speed;
    F(r,0x5bc)=angle;
    F(r,0x5c0)=F(r,0x5c4)=speed;
}
static void wheels(VisualBinding *b, TransformColumn parts[PART_COUNT], const unsigned char *r, uint32_t tick)
{
    const float steer=limit(F(r,0x5bc),LOCK);
    const float k=tanf(steer)/AXLE;
    const float phase=F(r,0x5b8);
    if (!isfinite(phase+steer)) return;
    const float delta=remainderf(phase-b->last,6.283185307f);
    if (!b->ready) {
        for(int i=0;i<4;i++) b->roll[i]=phase;
        b->ready=1;
    } else for(int i=0;i<4;i++) {
        float v=1.f-((i&1)?-HALF_TRACK:HALF_TRACK)*k;
        float ratio=i<2?hypotf(v,k*AXLE):v;
        b->roll[i]=remainderf(b->roll[i]+delta*ratio,6.283185307f);
    }
    b->last=phase;
    for(int i=0;i<PART_COUNT;i++) {
        NativeTransform t;
        memcpy(&t,parts[i].transform,sizeof(t));
        float a=i<4?b->roll[i]:atan2f(AXLE*k,1.f-((i&1)?-.946f:.946f)*k);
        t.rotation[0]=i<4?sinf(a*.5f):0.f;
        t.rotation[1]=i>=4?sinf(a*.5f):0.f;
        t.rotation[2]=0.f;
        t.rotation[3]=cosf(a*.5f);
        write_transform(parts[i],&t,tick);
    }
}

#include "EC530EL/ec950_audio.h"
int ec950_audio_ready(void);

/* Same simulation world and active camera as the Volvo cab controller.
   Wheel motion, steering hydraulics and implement activity are independent. */
static void update_engine(const unsigned char *r, int cabin) {
    static ULONGLONG last;
    static float prev[5],demand;
    const unsigned offsets[5]={0x5c8,0x5d4,0x5d8,0x5dc,0x5bc};
    ULONGLONG now=GetTickCount64();
    float dt=(float)(now-last)*.001f;
    float effort=0;
    for(int j=0;j<5;j++){
        float v=F(r,offsets[j]);
        if (dt>0 && dt<.25f && isfinite(v)) {
            float motion=fabsf(remainderf(v-prev[j],6.2831853f))/dt;
            effort=fmaxf(effort,fminf(j==4?.24f:.84f,motion*(j==4?.13f:.7f)));
        }
        prev[j]=v;
    }
    demand=fmaxf(effort,demand*expf(-dt*6.f));
    last=now;
    float speed=fabsf(F(r,0x5b4));
    float travel=isfinite(speed)?fminf(1.f,speed/5.5f):0;
    ec950_audio_update(demand,0,travel,0,130,cabin);
}

__declspec(dllexport) void EwrRender(const void *ecs, const void *sim_world, uint64_t component,
                           uint32_t tick, volatile LONG *ready)
{
    if (ecs == NULL || sim_world == NULL)
        return;
    const unsigned char *world = ecs;
    const unsigned char *ctx = sim_world;
    int selected=0;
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
            const unsigned char *record=fleet+binding->fleet_index*FLEET_RECORD_SIZE;
            if(record[0x616]==0) {
                wheels(binding,parts,record,tick);
                if(ready && !ctx[0x100c] && u64(ctx+0x3178)==binding->fleet_index){
                    update_engine(record,ctx[0x31b3]==2);
                    selected=1;
                }
            }
        }
    }
    ReleaseSRWLockExclusive(&visual_lock);
    if(ready){
        if(!selected) ec950_audio_off();
        InterlockedExchange(ready,selected && ec950_audio_ready());
    }
}
