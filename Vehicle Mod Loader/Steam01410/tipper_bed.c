#include "steam_01410_cargo_layout.h"
/* Cargo stays in Groundwork's parcel simulation while the trailer carries it. */
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#include "tipper_capacity.h"
#include "tipper_rig.h"
#include "uk_soil_identity.h"
int _fltused=0;

typedef struct { float x,y,z; } Vec;
typedef struct { float x,y,z,w; } Quaternion;
typedef struct { Vec position; Quaternion rotation; } Pose;
enum { COLUMNS=3, ROWS=10, CELLS=COLUMNS*ROWS };
#define CELL_X ((TipperRig.cargo_right-TipperRig.cargo_left)/COLUMNS)
#define CELL_Z ((TipperRig.cargo_front-TipperRig.cargo_rear)/ROWS)
/* Loosen the visible placement of the parcels while keeping native volume and mass. */
static const float LOOSE_LAYER_FACTOR=1.75f, MAX_LAYER_DEPTH=1.60f;
typedef struct {
    const unsigned char *world;
    Pose previous;
    int has_pose;
    float volume, discharged;
    unsigned settled;
    uint32_t sample_tick; /* occupies existing padding before steps */
    uint64_t steps, samples;
    float bed_phase;
    float layer[CELLS];
    float mound_height;
    unsigned loading_view;
    unsigned filled_cells;
    Vec soil_position;
    Quaternion soil_rotation;
    SoilKey soil_key;
    uint16_t soil_draws;
    const unsigned char *trailer;
} Bed;
_Static_assert(sizeof(Bed)<=0x100,"bed state");
_Static_assert(offsetof(Bed,soil_position)==208 && offsetof(Bed,soil_rotation)==220,"soil render ABI");
_Static_assert(offsetof(Bed,soil_key)==236 && offsetof(Bed,soil_draws)==246,"soil key ABI");
_Static_assert(offsetof(Bed,trailer)==248,"sampled trailer ABI");

static uint64_t read64(const unsigned char *where) {
    uint64_t result;
    memcpy(&result,where,sizeof result);
    return result;
}
static float absf(float x) { return x<0?-x:x; }
static float maxf(float a,float b) { return a>b?a:b; }
static float clampf(float value,float lower,float upper) {
    return value<lower?lower:value>upper?upper:value;
}
static Vec sub(Vec a,Vec b) { return (Vec){a.x-b.x,a.y-b.y,a.z-b.z}; }
static Vec add(Vec a,Vec b) { return (Vec){a.x+b.x,a.y+b.y,a.z+b.z}; }
static float length_squared(Vec v) { return v.x*v.x+v.y*v.y+v.z*v.z; }
static Vec rotate(Vec p,Quaternion q) {
    Vec t={2*(q.y*p.z-q.z*p.y),2*(q.z*p.x-q.x*p.z),2*(q.x*p.y-q.y*p.x)};
    return (Vec){p.x+q.w*t.x+q.y*t.z-q.z*t.y,
                 p.y+q.w*t.y+q.z*t.x-q.x*t.z,
                 p.z+q.w*t.z+q.x*t.y-q.y*t.x};
}
static Vec local(Vec point,Pose pose) {
    Quaternion q=pose.rotation;
    return rotate(sub(point,pose.position),(Quaternion){-q.x,-q.y,-q.z,q.w});
}
typedef struct {float sine,cosine;} Tilt;
static Tilt bed_tilt(float phase) {
    const float a=(1-phase)*TipperRig.max_angle, square=a*a;
    return (Tilt){a*(1+square*(-.1666666667f+square*(.0083333333f-square*.0001984127f))),
                  1+square*(-.5f+square*(.0416666667f-square*.0013888889f))};
}
static Vec around_hinge(Vec point,Tilt tilt) {
    const float y=point.y-TipperRig.hinge_y,z=point.z-TipperRig.hinge_z;
    return (Vec){point.x,TipperRig.hinge_y+tilt.cosine*y+tilt.sine*z,
                 TipperRig.hinge_z-tilt.sine*y+tilt.cosine*z};
}
static Vec bed_local(Vec point,Pose pose,Tilt tilt) {
    return around_hinge(local(point,pose),(Tilt){-tilt.sine,tilt.cosine});
}
static Vec bed_world(Vec point,Pose pose,Tilt tilt) {
    return add(pose.position,rotate(around_hinge(point,tilt),pose.rotation));
}
static void soil_pose(Bed *bed,Tilt tilt,Tilt half_tilt,float volume) {
    /* The first bucket coats the bed. Subsequent material raises the top towards the rim. */
    const float height=volume>.002f?1.562f+clampf(.10f+volume*.103f,0,1.62f):1.416f;
    bed->soil_position=around_hinge((Vec){0,height,0},tilt);
    bed->soil_rotation=(Quaternion){-half_tilt.sine,0,0,half_tilt.cosine};
}
static const unsigned char *find_tipper(const unsigned char *world) {
    static const char prefix[]="runtime-aggregate-tipper-";
    const unsigned prefix_size=sizeof prefix-1;
    const unsigned char *trailers=(const unsigned char *)(uintptr_t)read64(world+GW_WORLD_TRAILERS);
    uint64_t count=read64(world+GW_WORLD_TRAILER_COUNT);
    /* The world list includes every MAN body and ordinary trailer too.
       Use the same bound as the Steam mixed-fleet trailer routines. */
    if (!trailers || count>512) return 0;
    const uint64_t active=read64(world+GW_WORLD_ACTIVE_MACHINE);
    const int driving=!world[GW_WORLD_ON_FOOT] && active<read64(world+GW_WORLD_FLEET_COUNT);
    const unsigned char *machines=(const unsigned char *)(uintptr_t)read64(world+GW_WORLD_FLEET);
    const unsigned char *loader=driving && machines && active<512 ? machines+active*0x620 : 0;
    const unsigned char *nearest=0;
    float best=0;
    for (uint64_t i=0;i<count;i++) {
        const unsigned char *record=trailers+i*GW_TRAILER_STRIDE;
        if (record[0x230]!=1) continue;
        const uint64_t size=read64(record+0x50);
        if (size<=prefix_size || size>prefix_size+20) continue;
        const char *id=(const char *)(uintptr_t)read64(record+0x48);
        if (!id) continue;
        unsigned j=0;
        while (j<prefix_size && id[j]==prefix[j]) ++j;
        if (j!=prefix_size) continue;
        while (j<size && id[j]>='0' && id[j]<='9') ++j;
        if (j!=size) continue;
        if (driving && read64(record)==1 && read64(record+8)==active) return record;
        /* While operating an excavator there is no hitch on the active
           machine. Prefer the nearby UK bed over an older parked one. */
        float distance=0;
        if (loader) {
            Vec origin,target;
            memcpy(&origin,loader+0x594,sizeof origin);
            memcpy(&target,record+0x188,sizeof target);
            distance=length_squared(sub(origin,target));
        }
        if (!nearest || distance<best) {
            best=distance;
            nearest=record;
        }
    }
    return nearest;
}
static int in_bed(Vec local_point,float radius) {
    return local_point.x>=TipperRig.cargo_left-radius*.25f && local_point.x<=TipperRig.cargo_right+radius*.25f
        && local_point.z>=TipperRig.cargo_rear && local_point.z<=TipperRig.cargo_front+radius*.25f;
}
static unsigned cell(Vec point) {
    const unsigned column=(unsigned)clampf((point.x-TipperRig.cargo_left)/CELL_X,0,COLUMNS-1);
    const unsigned row=(unsigned)clampf((point.z-TipperRig.cargo_rear)/CELL_Z,0,ROWS-1);
    return row*COLUMNS+column;
}
static unsigned choose_cell(const float *layer,unsigned index,float load_m3) {
    unsigned best=index;
    const int x=(int)(index%COLUMNS),z=(int)(index/COLUMNS);
    const float full=clampf(load_m3/TIPPER_CAPACITY_M3,0,1);
    const float cross_slope=.29f-.20f*full, along_slope=.30f-.23f*full;
    float best_score=layer[index]-.045f;
    for (unsigned candidate=0;candidate<CELLS;candidate++) {
        const float dx=absf((float)((int)(candidate%COLUMNS)-x))*CELL_X;
        const float dz=absf((float)((int)(candidate/COLUMNS)-z))*CELL_Z;
        const float score=layer[candidate]+cross_slope*dx+along_slope*dz;
        if (score<best_score) {
            best=candidate;
            best_score=score;
        }
    }
    return best;
}

static Vec spread_in_cell(Vec point,unsigned index,float radius,uint64_t parcel_index) {
    const uint32_t pattern=(uint32_t)parcel_index*0x9e3779b9u;
    const float lateral=((float)((pattern>>8)&255)/255.0f-.5f)*.77f;
    const float longitudinal=((float)((pattern>>24)&255)/255.0f-.5f)*.77f;
    point.x=clampf(TipperRig.cargo_left+CELL_X*((float)(index%COLUMNS)+.5f+lateral),
                   TipperRig.cargo_left+radius*.45f,TipperRig.cargo_right-radius*.45f);
    point.z=clampf(TipperRig.cargo_rear+CELL_Z*((float)(index/COLUMNS)+.5f+longitudinal),
                   TipperRig.cargo_rear+.015f,TipperRig.cargo_front-radius*.45f);
    return point;
}
static int plausible(Pose pose) {
    Quaternion q=pose.rotation;
    float length=q.x*q.x+q.y*q.y+q.z*q.z+q.w*q.w;
    return length>.99f && length<1.01f
        && absf(pose.position.x)<10000 && absf(pose.position.y)<10000 && absf(pose.position.z)<10000;
}

/* The native solver may replace its world or trailer array while the same
   numbered trailer is still moving. Changing storage cannot release cargo.
   Carry only continuous samples of this exact bed, never an old pointer. */
static int same_bed(const Bed *bed,SoilKey key,uint32_t tick,Pose pose,float dt) {
    if (!bed->has_pose || tick-bed->sample_tick>2u) return 0;
    for (unsigned i=0;i<sizeof key.pairs;i++)
        if (bed->soil_key.pairs[i]!=key.pairs[i]) return 0;
    /* 45 mph is 20.12 m/s. Allow suspension travel and cornering at the
       bogie but reject teleports and unrelated poses after loading a save. */
    const float reach=.15f+32.f*dt;
    if (length_squared(sub(pose.position,bed->previous.position))>reach*reach) return 0;
    const Quaternion a=pose.rotation,b=bed->previous.rotation;
    return absf(a.x*b.x+a.y*b.y+a.z*b.z+a.w*b.w)>.9848f;
}

__declspec(dllexport) void TipperStepBed(unsigned char *world,Bed *bed,float phase,float dt) {
    ++bed->steps;
    const unsigned char *tipper=find_tipper(world);
    const float prior_volume=bed->volume;
    bed->world=world;
    bed->trailer=0;
    bed->volume=0;
    bed->settled=0;
    bed->samples=0;
    bed->mound_height=0;
    bed->loading_view=0;
    bed->filled_cells=0;
    if (!tipper || !(dt>0 && dt<=.2f)) {
        bed->has_pose=0;
        return;
    }
    Pose pose;
    memcpy(&pose.position,tipper+0x188,sizeof pose.position);
    memcpy(&pose.rotation,tipper+0x178,sizeof pose.rotation);
    if (!plausible(pose)) {
        bed->has_pose=0;
        return;
    }
    const SoilKey key=uk_soil_key(tipper);
    const uint32_t tick=(uint32_t)read64(world+GW_WORLD_TICK);
    bed->has_pose=same_bed(bed,key,tick,pose,dt);
    if (!bed->has_pose) bed->discharged=0;
    const float last_volume=bed->has_pose?prior_volume:0;
    bed->sample_tick=tick;
    bed->soil_key=key;
    bed->trailer=tipper;
    const uint64_t active=read64(world+GW_WORLD_ACTIVE_MACHINE), machine_count=read64(world+GW_WORLD_FLEET_COUNT);
    const unsigned char *machines=(const unsigned char *)(uintptr_t)read64(world+GW_WORLD_FLEET);
    if (world[GW_WORLD_ON_FOOT]==0 && machines && active<machine_count && machine_count<=512) {
        const unsigned char *machine=machines+active*0x620;
        Vec location;
        memcpy(&location,machine+0x594,sizeof location);
        const Vec distance=sub(location,pose.position);
        /* Any active towing vehicle may load the aggregate trailer. The old
           type <= 5 gate excluded MAN, Scania and other supported trucks. */
        bed->loading_view=distance.x*distance.x+distance.z*distance.z<=24*24;
    }
    if (!(phase>=0 && phase<=1)) {
        memcpy(&phase,tipper+GW_TRAILER_BED_PHASE,sizeof phase);
        if (!(phase>=0 && phase<=1)) phase=1;
    }
    const Tilt tilt=bed_tilt(phase);
    const Tilt half_tilt=bed_tilt((1+phase)*.5f);
    soil_pose(bed,tilt,half_tilt,0);
    const Tilt prior_tilt=bed->has_pose?bed_tilt(bed->bed_phase):tilt;
    const int discharge=tipper[0]==1 && phase<=.53f;
    const int previously_sampled=bed->has_pose;
    const Pose previous=bed->has_pose?bed->previous:pose;
    bed->previous=pose;
    bed->bed_phase=phase;
    bed->has_pose=1;
    const unsigned char *parcels=world+GW_WORLD_PARTICLES;
    uint64_t count=read64(parcels+0x10);
    if (!count || read64(parcels+0x28)!=count
        || read64(parcels+0x58)!=count || read64(parcels+0x70)!=count
        || read64(parcels+0x1d8)!=count) {
        volatile float *old=bed->layer;
        for (unsigned i=0;i<CELLS;i++) old[i]=0;
        return;
    }
    Vec *positions=(Vec *)(uintptr_t)read64(parcels+8);
    Vec *velocity=(Vec *)(uintptr_t)read64(parcels+0x20);
    const float *volumes=(const float *)(uintptr_t)read64(parcels+0x50);
    const float *radii=(const float *)(uintptr_t)read64(parcels+0x68);
    const unsigned char *phases=(const unsigned char *)(uintptr_t)read64(parcels+0x1d0);
    if (!positions || !velocity || !volumes || !radii || !phases) return;
    bed->samples=count;
    /* The world can contain far more parcels than the bed. Skip distant ones
       before doing either bed-space transform, including when the bed tilts. */
    const Vec hinge={0,TipperRig.hinge_y,TipperRig.hinge_z};
    const Vec previous_hinge=add(previous.position,rotate(hinge,previous.rotation));
    const Vec current_hinge=add(pose.position,rotate(hinge,pose.rotation));
    const Vec reach={
        maxf(absf(TipperRig.cargo_left),absf(TipperRig.cargo_right))+.6f,
        maxf(absf(TipperRig.cargo_floor-hinge.y),absf(TipperRig.cargo_top-hinge.y))+.7f,
        maxf(absf(TipperRig.cargo_rear-hinge.z),absf(TipperRig.cargo_front-hinge.z))+.6f,
    };
    const float reach_squared=length_squared(reach)*1.1f;
    float layer[CELLS];
    volatile float *fresh=layer;
    for (unsigned i=0;i<CELLS;i++) fresh[i]=0;
    float discharged_this_step=0;
    for (uint64_t i=0;i<count;i++) {
        const Vec position=positions[i];
        if (length_squared(sub(position,previous_hinge))>reach_squared
            && length_squared(sub(position,current_hinge))>reach_squared)
            continue;
        float radius=radii[i], volume=volumes[i];
        if (phases[i]!=0 || !(volume>.000001f && volume<=1 && radius>.005f && radius<.6f))
            continue;
        if (!(absf(position.x)<10000 && absf(position.y)<10000
              && absf(position.z)<10000 && absf(velocity[i].y)<200))
            continue;
        /* A released parcel remains the same native object, including every material field. */
        const float floor=TipperRig.cargo_floor+radius;
        const float swept=clampf(-velocity[i].y*dt+radius+.12f,.20f,.70f);
        Vec p=bed_local(position,previous,prior_tilt);
        const int resting=absf(velocity[i].y)<.8f && !previously_sampled;
        const float prior_surface=floor+(previously_sampled?clampf(bed->layer[cell(p)],0,MAX_LAYER_DEPTH):0);
        if (!in_bed(p,radius) || p.y<floor-swept || (!resting && p.y>prior_surface+.26f)
            || p.y>TipperRig.cargo_top+radius) {
            p=bed_local(position,pose,tilt);
            const float surface=floor+(previously_sampled?clampf(bed->layer[cell(p)],0,MAX_LAYER_DEPTH):0);
            /* A fresh pour enters the open tub above its current surface.
               Catch free, descending parcels once their centres clear the rim.
               Keep the floor sweep for low frame rates and existing cargo. */
            const int incoming=velocity[i].y<-.025f && p.y<=TipperRig.cargo_top
                && p.x>=TipperRig.cargo_left && p.x<=TipperRig.cargo_right
                && p.z>=TipperRig.cargo_rear && p.z<=TipperRig.cargo_front;
            if (phase<.94f || !in_bed(p,radius) || p.y<floor-swept || (!incoming && p.y>surface+.12f))
                continue;
        }
        if (discharge) {
            p.z-=dt*(1.0f+5.0f*tilt.sine);
            if (p.z<=TipperRig.discharge_lip && discharged_this_step<1.5f*dt) {
                positions[i]=bed_world((Vec){p.x,floor,TipperRig.discharge_drop-radius},pose,tilt);
                velocity[i]=rotate((Vec){0,-1.7f*tilt.sine,-1.7f*tilt.cosine},pose.rotation);
                discharged_this_step+=volume;
                continue;
            }
            if (p.z<TipperRig.discharge_lip) p.z=TipperRig.discharge_lip;
        }
        if (bed->volume+volume>TIPPER_CAPACITY_M3) continue;
        p.x=clampf(p.x,TipperRig.cargo_left+radius*.45f,TipperRig.cargo_right-radius*.45f);
        p.z=clampf(p.z,TipperRig.cargo_rear+.015f,TipperRig.cargo_front-radius*.45f);
        unsigned index=cell(p);
        if (!discharge) {
            const float estimated=last_volume>bed->volume?last_volume:bed->volume;
            const unsigned spread=choose_cell(layer,index,estimated);
            if (spread!=index || layer[index]>.02f)
                p=spread_in_cell(p,spread,radius,i);
            index=spread;
        }
        const float depth=clampf(layer[index],0,MAX_LAYER_DEPTH);
        if (depth>bed->mound_height) bed->mound_height=depth;
        p.y=floor+depth;
        layer[index]+=LOOSE_LAYER_FACTOR*volume/(CELL_X*CELL_Z);
        positions[i]=bed_world(p,pose,tilt);
        velocity[i]=(Vec){0,0,0};
        bed->volume+=volume;
        ++bed->settled;
    }
    for (unsigned i=0;i<CELLS;i++)
        if (layer[i]>.001f) ++bed->filled_cells;
    memcpy(bed->layer,layer,sizeof layer);
    bed->discharged+=discharged_this_step;
    soil_pose(bed,tilt,half_tilt,bed->volume);
}
