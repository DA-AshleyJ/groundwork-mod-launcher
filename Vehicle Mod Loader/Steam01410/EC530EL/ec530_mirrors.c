#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <math.h>
#include <stdint.h>
#include <string.h>
#include <wchar.h>
#include "ec950_camera.h"
#include "fw_fleet.h"
#include "../steam_01410_cargo_layout.h"

#define WIDTH 256
#define HEIGHT 160
#define VIEW_W 160
#define VIEW_H 100
#define TRACK_REFRESH_RADIANS .025f
#define ARM_REFRESH_RADIANS .018f
#define GRID 65
#define SAMPLE_SIZE .5f
#define RANGE 16.0f
#define TERRAIN_REFRESH_TICKS 6
#define TERRAIN_RECENTER_METRES 1.5f
#define MIRROR_TAN_HORIZONTAL .67f
#define MIRROR_TAN_VERTICAL .68f
#define MAX_NATIVE_PARCELS 16000
#define MAX_NEARBY_PARCELS 2048
#define PARCEL_PIXEL_BUDGET 100000

typedef float (*TerrainHeight)(const void *,float,float);

static volatile LONG q52_page;
static const struct RearCamera q52_rear={{0,2.92f,-4.32f},{0,-.545f,-.8384f},{0,.8384f,-.545f}};
static SRWLOCK mutex=SRWLOCK_INIT;
static void request_mirror_frame(void);
struct YardTerrain {
    float x0,z0,maximum,datum,h[GRID][GRID];
    unsigned serial;
};
struct SoilParcel {
    Vec position;
    float radius;
};
struct LooseSoil {
    unsigned count;
    struct SoilParcel parcels[MAX_NEARBY_PARCELS];
};
/* Bounded, pointer-free simulation snapshots. The worker never dereferences
   a machine or trailer record while the game can move its backing array. */
#define FLEET_LIMIT 48
struct ReflectedVehicle {
    Vec position,axis[3];
    float distance2,tip,slew,boom,stick,bucket;
    unsigned shape,paint;
};
struct ReflectedFleet {
    unsigned count;
    struct ReflectedVehicle items[FLEET_LIMIT];
};
static void sample_fleet(const unsigned char *,const unsigned char *,Vec,struct ReflectedFleet *);
struct FwReadings {
    int model,page,density,litres;
    long long dropped_l,kg;
};
struct FwControl {
    volatile LONG page,density;
    const unsigned char *previous;
    unsigned last_tick;
    int before;
    long long total,grams;
};
static struct FwControl fw30={0,1876},fw46={0,1876};
static volatile LONG current_fw;

void fw_select(unsigned model) {
    LONG previous=InterlockedExchange(&current_fw,(LONG)model);
    if (previous==30 && model!=30) fw30_pilot(UINT64_MAX,0,0,0,0);
    if (previous==46 && model!=46) fw46_pilot(UINT64_MAX,0,0,0,0);
}
static struct FwControl *fw_controls(LONG selected) {
    return selected==30 ? &fw30 : selected==46 ? &fw46 : NULL;
}
__declspec(dllexport) int FwCurrentPage(void) {
    struct FwControl *c=fw_controls(current_fw);
    return c ? (int)c->page : 0;
}
__declspec(dllexport) void FwScreenKey(int delta) {
    struct FwControl *c=fw_controls(current_fw);
    if(!c) return;
    if(!delta) InterlockedExchange(&c->page,(c->page+1)%3);
    else if(c->page==1) {
        LONG n=c->density;
        n=n==1876?(delta>0?1900:1850):n+(delta>0?50:-50);
        if(n>=250 && n<=3500) InterlockedExchange(&c->density,n);
    }
}
static struct FwReadings weigh_fw(const unsigned char *m,float load,unsigned ticks) {
    LONG model=current_fw;
    struct FwControl *c=fw_controls(model);
    if(!c) return (struct FwReadings){0};
    int density=(int)c->density;
    int litres=(int)lroundf(1000*fminf(99.9f,fmaxf(0,load)));
    if(c->previous==m && ticks-c->last_tick<=2 && c->before>litres) {
        c->total+=c->before-litres;
        c->grams+=(long long)(c->before-litres)*density;
    }
    c->previous=m; c->last_tick=ticks; c->before=litres;
    return (struct FwReadings){model,(int)c->page,density,litres,c->total,(c->grams+500)/1000};
}

static struct Scene {
    struct FwReadings reading;
    Vec root;
    float heading,slew,pitch,roll;
    float arm_pose[3];
    const struct RearCamera *rear_camera;
    int payload, bucket_angle;
    LONG assist_word;
    unsigned serial;
    struct YardTerrain soil;
    struct LooseSoil loose;
    struct ReflectedFleet fleet;
} scene;

static Vec add(Vec a,Vec b){return (Vec){a.x+b.x,a.y+b.y,a.z+b.z};}
static Vec sub(Vec a,Vec b){return (Vec){a.x-b.x,a.y-b.y,a.z-b.z};}
static Vec scale(Vec a,float b){return (Vec){a.x*b,a.y*b,a.z*b};}
static float dot(Vec a,Vec b){return a.x*b.x+a.y*b.y+a.z*b.z;}
static Vec cross(Vec a,Vec b){
    return (Vec){a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x};
}
static Vec unit(Vec a){return scale(a,1.0f/sqrtf(dot(a,a)));}
static Vec turn(Vec p,float s,float c){
    return (Vec){p.x*c+p.z*s,p.y,-p.x*s+p.z*c};
}
static Vec tilt(Vec p,float s,float c){return (Vec){p.x,p.y*c-p.z*s,p.y*s+p.z*c};}

static float at(const unsigned char *m,unsigned offset) {
    float v;
    memcpy(&v,m+offset,sizeof(v));
    return v;
}

static uint64_t read64(const unsigned char *source) {
    uint64_t value;
    memcpy(&value,source,sizeof(value));
    return value;
}

static void sample_loose_soil(const unsigned char *world,Vec root,struct LooseSoil *loose) {
    /* The same native parcel vectors drive the UK tipper. Read them on
       the simulator thread and pass a private, bounded snapshot to rendering. */
    const unsigned char *parcels=world+GW_WORLD_PARTICLES;
    uint64_t count=read64(parcels+0x10);
    loose->count=0;
    if(!count || count>MAX_NATIVE_PARCELS || read64(parcels+0x28)!=count
        || read64(parcels+0x58)!=count || read64(parcels+0x70)!=count
        || read64(parcels+0x1d8)!=count) return;
    const Vec *positions=(const Vec *)(uintptr_t)read64(parcels+8);
    const float *volumes=(const float *)(uintptr_t)read64(parcels+0x50);
    const float *radii=(const float *)(uintptr_t)read64(parcels+0x68);
    if(!positions || !volumes || !radii) return;
    const float reach=RANGE*1.65f+5.0f;
    for(uint64_t i=0;i<count && loose->count<MAX_NEARBY_PARCELS;++i) {
        float radius=radii[i],volume=volumes[i];
        /* Both free and contained parcels have current world positions. */
        if(!(radius>.005f && radius<.6f && volume>.000001f && volume<=1))
            continue;
        Vec position=positions[i],delta=sub(position,root);
        if(dot(delta,delta)<reach*reach)
            loose->parcels[loose->count++]=(struct SoilParcel){position,radius};
    }
}

static void copy_loose_soil(struct LooseSoil *to,const struct LooseSoil *from) {
    to->count=from->count;
    memcpy(to->parcels,from->parcels,from->count*sizeof(from->parcels[0]));
}

static float camera_angle(float a) {return fabsf(a)<1.57f?a:0.f;}

/* Pose follows the simulation tick. Large height queries stay on the
   simulator thread, but only refresh at 5 Hz or when the grid needs to
   follow the machine. The worker keeps its last complete terrain snapshot. */
static void sample_machine(const unsigned char *ctx,const unsigned char *m,unsigned ticks,
                           const struct RearCamera *rear_camera) {
    static unsigned last_terrain_tick;
    static Vec last_terrain_root;
    static const struct RearCamera *last_camera;
    static struct LooseSoil loose;
    struct ReflectedFleet nearby={0};
    Vec root={at(m,0x594),at(m,0x598),at(m,0x59c)};
    float heading=at(m,0x5a0),slew=at(m,0x5dc);
    float arm_pose[]={at(m,0x5c8),at(m,0x5d4),at(m,0x5d8)};
    if (!isfinite(root.x+root.y+root.z+heading+slew+arm_pose[0]+arm_pose[1]+arm_pose[2])) return;
    int refresh=rear_camera!=last_camera || !last_terrain_tick || ticks<last_terrain_tick
             || ticks-last_terrain_tick>=TERRAIN_REFRESH_TICKS
             || fabsf(root.x-last_terrain_root.x)>=TERRAIN_RECENTER_METRES
             || fabsf(root.z-last_terrain_root.z)>=TERRAIN_RECENTER_METRES;
    struct YardTerrain next;
    sample_loose_soil(ctx,root,&loose);
    sample_fleet(ctx,m,root,&nearby);
    if(refresh) {
        next.maximum=0;
        next.x0=floorf(root.x*2)*.5f-RANGE;
        next.z0=floorf(root.z*2)*.5f-RANGE;
        TerrainHeight terrain=(TerrainHeight)((uintptr_t)GetModuleHandleW(NULL)+0x7a40c40);
        for (unsigned z=0;z<GRID;++z)
            for (unsigned x=0;x<GRID;++x) {
                float value=terrain(ctx+0x1958,next.x0+x*SAMPLE_SIZE,next.z0+z*SAMPLE_SIZE);
                float h=isfinite(value)?value:0;
                next.h[z][x]=h;
                next.maximum=fmaxf(next.maximum,h);
            }
        next.datum=next.h[GRID/2][GRID/2];
        last_terrain_tick=ticks;
        last_terrain_root=root;
        last_camera=rear_camera;
    }
    int payload=0,bucket_angle=0;
    if (rear_camera) {
        /* EX-76 runtime geometry is shared by both model identities. */
        float slope=at(m,0x5a4)*cosf(slew)+at(m,0x5a8)*sinf(slew);
        float load=at(m,0x5e8);
        float pitch=arm_pose[0]+arm_pose[1]+arm_pose[2]+slope;
        if (!isfinite(load+pitch)) return;
        payload=(int)lroundf(fminf(99.9f,fmaxf(0,load))*10);
        bucket_angle=(int)lroundf(remainderf(pitch,6.283185307f)*57.295779513f);
    }
    AcquireSRWLockExclusive(&mutex);
    scene.root=root;
    scene.heading=heading;
    scene.slew=rear_camera==&q52_rear ? 0.f : slew;
    scene.pitch=camera_angle(at(m,0x5a4));
    scene.roll=camera_angle(at(m,0x5a8));
    scene.rear_camera=rear_camera;
    scene.reading=rear_camera && rear_camera!=&q52_rear ?
        weigh_fw(m,at(m,0x5e8),ticks) : (struct FwReadings){0};
    scene.payload=payload;
    scene.bucket_angle=bucket_angle;
    memcpy(scene.arm_pose,arm_pose,sizeof(arm_pose));
    copy_loose_soil(&scene.loose,&loose);
    scene.fleet=nearby;
    ++scene.serial;
    if(refresh) {
        next.serial=scene.soil.serial+1;
        scene.soil=next;
    }
    ReleaseSRWLockExclusive(&mutex);
    request_mirror_frame();
}

void ec530_mirror_sample(const unsigned char *ctx,const unsigned char *m,unsigned ticks) {
    sample_machine(ctx,m,ticks,NULL);
}

void ec950_camera_sample(const unsigned char *ctx,const unsigned char *m,const struct RearCamera *camera) {
    static unsigned ticks;
    sample_machine(ctx,m,++ticks,camera);
}

void ec950_assist_sample(LONG word) {
    AcquireSRWLockExclusive(&mutex);
    scene.assist_word=word;
    ReleaseSRWLockExclusive(&mutex);
}

static float ground(const struct YardTerrain *s,float x,float z) {
    float px=(x-s->x0)*2,pz=(z-s->z0)*2;
    if (px<0 || pz<0 || px>=GRID-1 || pz>=GRID-1) return s->datum;
    unsigned ix=(unsigned)px,iz=(unsigned)pz;
    float u=px-ix,v=pz-iz;
    float a=s->h[iz][ix]+u*(s->h[iz][ix+1]-s->h[iz][ix]);
    float b=s->h[iz+1][ix]+u*(s->h[iz+1][ix+1]-s->h[iz+1][ix]);
    return a+(b-a)*v;
}

static uint32_t tint(uint32_t base,float factor) {
    unsigned r=(unsigned)fminf(255,(base&255)*factor);
    unsigned g=(unsigned)fminf(255,((base>>8)&255)*factor);
    unsigned b=(unsigned)fminf(255,((base>>16)&255)*factor);
    return 0xff000000|r|(g<<8)|(b<<16);
}

#include "scenery_draw.h"
#include "fleet_draw.h"

struct RayFace {Vec origin,u,v;uint32_t color;unsigned decal;};
struct RayDecal {unsigned image;float uv[6];};
struct RayNode {Vec lower,upper;unsigned first;int count;};
#include "mirror_mesh.h"

static int intersects(const struct RayNode *b,Vec origin,Vec inverse,unsigned parallel,float distance) {
    const float lo[]={b->lower.x,b->lower.y,b->lower.z},hi[]={b->upper.x,b->upper.y,b->upper.z};
    const float o[]={origin.x,origin.y,origin.z},d[]={inverse.x,inverse.y,inverse.z};
    float enter=.12f,leave=distance;
    for(int j=0;j<3;++j) {
        if(parallel&(1u<<j)) {
            if(o[j]<lo[j] || o[j]>hi[j]) return 0;
        } else {
            float a=(lo[j]-o[j])*d[j],c=(hi[j]-o[j])*d[j];
            enter=fmaxf(enter,fminf(a,c));
            leave=fminf(leave,fmaxf(a,c));
            if(enter>leave) return 0;
        }
    }
    return 1;
}

static void machine_ray(unsigned tree,Vec origin,Vec dir,float *limit,uint32_t *color) {
    unsigned stack[32]={mesh_roots[tree]},depth=1;
    unsigned parallel=(fabsf(dir.x)<1e-5f?1u:0u)|(fabsf(dir.y)<1e-5f?2u:0u)|(fabsf(dir.z)<1e-5f?4u:0u);
    Vec inverse={(parallel&1)?0:1/dir.x,(parallel&2)?0:1/dir.y,(parallel&4)?0:1/dir.z};
    while(depth) {
        const struct RayNode *node=&nodes[stack[--depth]];
        if(!intersects(node,origin,inverse,parallel,*limit)) continue;
        if(node->count<0) {
            stack[depth++]=(unsigned)-node->count;
            stack[depth++]=node->first;
            continue;
        }
        for(int i=0;i<node->count;++i) {
            const struct RayFace *triangle=&faces[node->first+i];
            Vec p=cross(dir,triangle->v),delta=sub(origin,triangle->origin);
            float x=dot(triangle->u,p);
            if(fabsf(x)<1e-7f) continue;
            float inv=1.0f/x;
            float u=dot(delta,p)*inv;
            if(u<0 || u>1) continue;
            Vec q=cross(delta,triangle->u);
            float v=dot(dir,q)*inv;
            if(v<0 || u+v>1) continue;
            float t=dot(triangle->v,q)*inv;
            if(t<=.12f || t>=*limit) continue;
            uint32_t hit=triangle->color;
            if(triangle->decal) {
                const struct RayDecal *decal=&ray_decals[triangle->decal-1];
                const float *uv=decal->uv;
                float tex_u=uv[0]+(uv[2]-uv[0])*u+(uv[4]-uv[0])*v;
                float tex_v=uv[1]+(uv[3]-uv[1])*u+(uv[5]-uv[1])*v;
                unsigned col=(unsigned)((tex_u-floorf(tex_u))*MIRROR_ATLAS_SIZE)&(MIRROR_ATLAS_SIZE-1);
                unsigned row=(unsigned)((tex_v-floorf(tex_v))*MIRROR_ATLAS_SIZE)&(MIRROR_ATLAS_SIZE-1);
                uint32_t texel=mirror_albedo[decal->image][row*MIRROR_ATLAS_SIZE+col];
                if((texel>>24)<128) continue;
                hit=tint(texel,triangle->color/255.0f);
            }
            *limit=t;
            *color=hit;
        }
    }
}

static uint32_t soil_color(const struct YardTerrain *s,Vec p,float height) {
    float dx=ground(s,p.x-.32f,p.z)-ground(s,p.x+.32f,p.z);
    float dz=ground(s,p.x,p.z-.32f)-ground(s,p.x,p.z+.32f);
    Vec normal=unit((Vec){dx,.64f,dz});
    const Vec light={-.55f,.69f,.47f};
    float brightness=.63f+.55f*fmaxf(0,dot(normal,light));
    /* Bank colour and normals come from the reflected live heightfield. */
    float relief=height-s->datum;
    uint32_t base=relief>.10f?0xff385e91:relief<-.09f?0xff3e516b:0xff4d7293;
    if(surface_layer.indices) {
        int x=(int)floorf((p.x-surface_layer.x0)/surface_layer.cell+.5f);
        int z=(int)floorf((p.z-surface_layer.z0)/surface_layer.cell+.5f);
        if(x>=0 && z>=0 && (unsigned)x<surface_layer.columns && (unsigned)z<surface_layer.rows) {
            unsigned index=surface_layer.indices[(unsigned)z*surface_layer.columns+(unsigned)x]&63u;
            if(index<8) base=scenery_rgba(surface_layer.palette[index],0x76543a);
        }
    }
    uint32_t grain=(uint32_t)(int32_t)floorf(p.x*14)*1664525u
                  +(uint32_t)(int32_t)floorf(p.z*14)*1013904223u;
    brightness+=((float)((grain^(grain>>16))&63)-31.5f)*.0016f;
    return tint(base,brightness);
}

static uint32_t draw_ground(const struct YardTerrain *s,Vec origin,Vec direction,float limit,uint32_t color) {
    float enter=.12f;
    if(origin.y>s->maximum+.065f) {
        if(direction.y>=-1e-5f) return color;
        enter=fmaxf(enter,(origin.y-s->maximum-.065f)/-direction.y);
    }
    for(float d=enter;d<limit;) {
        Vec p=add(origin,scale(direction,d));
        float height=ground(s,p.x,p.z),above=p.y-height;
        if(above<=.055f) return soil_color(s,p,height);
        d+=fminf(1.1f,fmaxf(.22f,above*.46f));
    }
    /* Continue the terrain palette beyond the nearby detailed heightfield. */
    if(limit>=RANGE*1.64f && direction.y<-.015f) {
        float d=(origin.y-s->datum)/-direction.y;
        if(d>=limit && d<140.f) {
            Vec p=add(origin,scale(direction,d));
            return soil_color(s,p,s->datum);
        }
    }
    return color;
}

struct MirrorRay {
    Vec ray;
    float body_range,shell_range,arm_range,glass_range;
    uint32_t body_color,shell_color,arm_color,glass_color;
};
static struct MirrorView {
    Vec centre,forward,right,up;
    int ready,tracks_ready,arm_ready;
    float tracks_slew,arm_pose[3];
    struct MirrorRay rays[VIEW_H][VIEW_W];
} views[2];

static void prepare_mirror(struct MirrorView *view,unsigned which) {
    const Vec centres[]={{1.769f,2.869f,1.415f},{-1.388f,2.558f,1.342f}};
    Vec eye={1.212f,3.0775f,.514f},up={0,1,0};
    Vec middle=centres[which];
    Vec forward=unit((Vec){which==0?.26f:-.31f,-.22f,-1});
    Vec normal=unit(sub(forward,unit(sub(middle,eye))));
    Vec across=unit(cross(up,normal)), vertical=unit(cross(normal,across));
    Vec right=unit(sub(across,scale(forward,dot(across,forward))));
    Vec screen_up=unit(sub(vertical,add(scale(forward,dot(vertical,forward)),
                                       scale(right,dot(vertical,right)))));
    view->centre=add(middle,scale(normal,.095f));
    view->forward=forward;
    view->right=right;
    view->up=screen_up;
    /* The lens and upper body move together. Their relative geometry is
       invariant, so this detailed BVH pass only runs once per side. */
    for(unsigned y=0;y<VIEW_H;++y) {
        float v=(1.0f-2.0f*(y+.5f)/VIEW_H)*MIRROR_TAN_VERTICAL;
        for(unsigned x=0;x<VIEW_W;++x) {
            float u=(2.0f*(x+.5f)/VIEW_W-1.0f)*MIRROR_TAN_HORIZONTAL;
            struct MirrorRay *sample=&view->rays[y][x];
            sample->ray=unit(add(forward,add(scale(right,u),scale(screen_up,v))));
            sample->body_range=SCENERY_RANGE;
            sample->body_color=0xffcaa777;
            machine_ray(0,view->centre,sample->ray,&sample->body_range,&sample->body_color);
            sample->glass_range=SCENERY_RANGE;
            machine_ray(5,view->centre,sample->ray,&sample->glass_range,&sample->glass_color);
        }
    }
    view->ready=1;
}

static void draw_parcels(const struct LooseSoil *loose,const struct ReflectionView *view,
                         const Vec *rays,struct MirrorPixel *samples) {
    const Vec light={-.55f,.69f,.47f};
    unsigned remaining=PARCEL_PIXEL_BUDGET;
    for(unsigned i=0;i<loose->count;++i) {
        const struct SoilParcel *parcel=&loose->parcels[i];
        Vec delta=sub(parcel->position,view->origin);
        float d=dot(delta,view->forward),radius=parcel->radius;
        if(d<=radius+.12f || d-radius>=RANGE*1.65f) continue;
        struct RasterBounds bounds;
        if(!projected_bounds(view,delta,radius,&bounds)) continue;
        unsigned pixels=(unsigned)(bounds.right-bounds.left+1)*(unsigned)(bounds.bottom-bounds.top+1);
        if(pixels>remaining) break;
        remaining-=pixels;
        float centre_distance=dot(delta,delta)-radius*radius;
        for(int row=bounds.top;row<=bounds.bottom;++row)
            for(int col=bounds.left;col<=bounds.right;++col) {
                unsigned pos=(unsigned)row*view->width+(unsigned)col;
                struct MirrorPixel *pixel=&samples[pos];
                Vec ray=rays[pos];
                float along=dot(delta,ray),overlap=along*along-centre_distance;
                if(along<=0 || overlap<0) continue;
                float distance=along-sqrtf(overlap);
                if(distance<.12f || distance>=pixel->distance) continue;
                Vec normal=scale(sub(scale(ray,distance),delta),1/radius);
                float brightness=.64f+.55f*fmaxf(0,dot(normal,light));
                pixel->distance=distance;
                /* Native material-1 RGB from the isolated mirror yard save. */
                pixel->color=tint(0xff435b86,brightness);
            }
    }
}

static void draw_reflected_world(const struct Scene *scene_state,const struct ReflectionView *view,
                                 const Vec *rays,struct MirrorPixel *samples,uint32_t *canvas) {
    draw_fleet(&scene_state->fleet,view,rays,samples);
    draw_scenery(view,rays,samples);
    draw_parcels(&scene_state->loose,view,rays,samples);
    for(unsigned i=0;i<view->width*view->height;++i) {
        struct MirrorPixel *pixel=&samples[i];
        pixel->color=draw_ground(&scene_state->soil,view->origin,rays[i],
                                 fminf(pixel->distance,RANGE*1.65f),pixel->color);
    }
    for(unsigned y=0;y<HEIGHT;++y)
        for(unsigned x=0;x<WIDTH;++x)
            canvas[y*WIDTH+x]=samples[(y*view->height/HEIGHT)*view->width+x*view->width/WIDTH].color;
}

static int arm_visible(const struct MirrorView *view,unsigned tree,Vec bind,Vec pivot,float sine,float cosine) {
    const struct RayNode *box=&nodes[mesh_roots[tree]];
    unsigned outside=31;
    for(unsigned corner=0;corner<8 && outside;++corner) {
        Vec rest={corner&1?box->upper.x:box->lower.x,
                  corner&2?box->upper.y:box->lower.y,
                  corner&4?box->upper.z:box->lower.z};
        Vec p=add(sub(pivot,view->centre),tilt(sub(rest,bind),sine,cosine));
        float z=dot(p,view->forward),x=dot(p,view->right),y=dot(p,view->up);
        unsigned edges=(z<.12f?1u:0u)|(x< -z*MIRROR_TAN_HORIZONTAL?2u:0u)
            |(x>z*MIRROR_TAN_HORIZONTAL?4u:0u)|(y< -z*MIRROR_TAN_VERTICAL?8u:0u)
            |(y>z*MIRROR_TAN_VERTICAL?16u:0u);
        outside&=edges;
    }
    return !outside;
}

static void update_arm_reflection(struct MirrorView *view,const float pose[3]) {
    if(view->arm_ready && fabsf(view->arm_pose[0]-pose[0])<ARM_REFRESH_RADIANS
        && fabsf(view->arm_pose[1]-pose[1])<ARM_REFRESH_RADIANS
        && fabsf(view->arm_pose[2]-pose[2])<ARM_REFRESH_RADIANS) return;

    /* The EX-76 bind pivots are in upper-body coordinates. Trace each rigid
       part in its bind space using the live native joint rotations. */
    const Vec bind[]={{0,2.499845f,.032649f},{0,2.604280f,7.780464f},{0,.549376f,4.871574f}};
    const float angle[]={pose[0],pose[0]+pose[1],pose[0]+pose[1]+pose[2]};
    float sine[3],cosine[3];
    int visible[3];
    Vec pivot[3]={bind[0]},eyes[3];
    for(unsigned i=0;i<3;++i) {
        sine[i]=sinf(angle[i]);
        cosine[i]=cosf(angle[i]);
        eyes[i]=add(bind[i],tilt(sub(view->centre,pivot[i]),-sine[i],cosine[i]));
        visible[i]=arm_visible(view,2+i,bind[i],pivot[i],sine[i],cosine[i]);
        if(i+1<3) pivot[i+1]=add(pivot[i],tilt(sub(bind[i+1],bind[i]),sine[i],cosine[i]));
    }
    for(unsigned y=0;y<VIEW_H;++y)
        for(unsigned x=0;x<VIEW_W;++x) {
            struct MirrorRay *sample=&view->rays[y][x];
            sample->arm_range=sample->body_range;
            sample->arm_color=sample->body_color;
            for(unsigned i=0;i<3;++i)
                if(visible[i])
                    machine_ray(2+i,eyes[i],tilt(sample->ray,-sine[i],cosine[i]),
                                &sample->arm_range,&sample->arm_color);
        }
    view->arm_ready=1;
    memcpy(view->arm_pose,pose,sizeof(view->arm_pose));
}

static uint32_t through_glass(uint32_t base,uint32_t glass) {
    uint32_t rb=(((base&0xff00ff)*184+(glass&0xff00ff)*72)>>8)&0xff00ff;
    uint32_t g=(((base&0x00ff00)*184+(glass&0x00ff00)*72)>>8)&0x00ff00;
    return 0xff000000|rb|g;
}

static void draw_mirror(const struct Scene *s,uint32_t *canvas,unsigned which) {
    struct MirrorView *view=&views[which];
    if(!view->ready) prepare_mirror(view,which);
    float yaw=s->heading+s->slew,sy=sinf(yaw),cy=cosf(yaw);
    Vec origin=add(s->root,turn(view->centre,sy,cy));
    if(!view->tracks_ready || fabsf(s->slew-view->tracks_slew)>=TRACK_REFRESH_RADIANS) {
        float st=sinf(s->slew),ct=cosf(s->slew);
        Vec track_eye=turn(view->centre,st,ct);
        for(unsigned y=0;y<VIEW_H;++y)
            for(unsigned x=0;x<VIEW_W;++x) {
                struct MirrorRay *sample=&view->rays[y][x];
                sample->shell_range=sample->body_range;
                sample->shell_color=sample->body_color;
                machine_ray(1,track_eye,turn(sample->ray,st,ct),&sample->shell_range,&sample->shell_color);
            }
        view->tracks_ready=1;
        view->tracks_slew=s->slew;
    }
    update_arm_reflection(view,s->arm_pose);
    struct ReflectionView camera={origin,turn(view->forward,sy,cy),turn(view->right,sy,cy),
                                   turn(view->up,sy,cy),VIEW_W,VIEW_H,MIRROR_TAN_HORIZONTAL,
                                   MIRROR_TAN_VERTICAL};
    struct MirrorPixel samples[VIEW_H*VIEW_W];
    Vec rays[VIEW_H*VIEW_W];
    for(unsigned y=0;y<VIEW_H;++y)
        for(unsigned x=0;x<VIEW_W;++x) {
            const struct MirrorRay *sample=&view->rays[y][x];
            unsigned pos=y*VIEW_W+x;
            samples[pos]=sample->arm_range<sample->shell_range
                ?(struct MirrorPixel){sample->arm_range,sample->arm_color}
                :(struct MirrorPixel){sample->shell_range,sample->shell_color};
            rays[pos]=turn(sample->ray,sy,cy);
        }
    draw_reflected_world(s,&camera,rays,samples,canvas);
    for(unsigned y=0;y<HEIGHT;++y)
        for(unsigned x=0;x<WIDTH;++x) {
            unsigned row=y*VIEW_H/HEIGHT,col=x*VIEW_W/WIDTH;
            const struct MirrorRay *sample=&view->rays[row][col];
            if(sample->glass_range<samples[row*VIEW_W+col].distance)
                canvas[y*WIDTH+x]=through_glass(canvas[y*WIDTH+x],sample->glass_color);
        }
}

#ifdef EC530_REAR
#include "rear_draw.h"
#include "ec950_mirror_draw.h"
#include "../FW30X/ec950_mirror_draw.h"
#include "../FW46X/ec950_mirror_draw.h"
#include "q52_mirror_draw.h"
#include "ec950_instrument.h"
#endif

struct Frame {
#ifdef EC530_REAR
    uint32_t images[4][WIDTH*HEIGHT];
    unsigned rear_serial;
    const struct RearCamera *rear_camera;
    int upper_camera;
#else
    uint32_t images[2][WIDTH*HEIGHT];
#endif
    unsigned serial;
    LONG render_us;
};

static SRWLOCK completed_lock=SRWLOCK_INIT;
static struct Frame completed[2];
static unsigned active_buffer;
static HANDLE work_event;
static INIT_ONCE worker_init=INIT_ONCE_STATIC_INIT;

static DWORD WINAPI mirror_worker(void *unused) {
    (void)unused;
    LARGE_INTEGER frequency;
    QueryPerformanceFrequency(&frequency);
    struct Scene snapshot={0};
#ifdef EC530_REAR
    static uint32_t instrument[WIDTH*HEIGHT];
    int last_payload=-1,last_bucket_angle=999;
    LONG last_assist_word=-1;
    struct FwReadings last_reading={0};
#endif
    InitOnceExecuteOnce(&scenery_init,load_scenery,NULL,NULL);
    while(WaitForSingleObject(work_event,INFINITE)==WAIT_OBJECT_0) {
        AcquireSRWLockShared(&mutex);
        snapshot.root=scene.root;
        snapshot.fleet=scene.fleet;
        snapshot.heading=scene.heading;
        snapshot.slew=scene.slew;
        snapshot.pitch=scene.pitch;
        snapshot.roll=scene.roll;
        snapshot.rear_camera=scene.rear_camera;
        snapshot.reading=scene.reading;
        snapshot.payload=scene.payload;
        snapshot.bucket_angle=scene.bucket_angle;
        snapshot.assist_word=scene.assist_word;
        memcpy(snapshot.arm_pose,scene.arm_pose,sizeof(snapshot.arm_pose));
        snapshot.serial=scene.serial;
        copy_loose_soil(&snapshot.loose,&scene.loose);
        if(snapshot.soil.serial!=scene.soil.serial) snapshot.soil=scene.soil;
        ReleaseSRWLockShared(&mutex);
        unsigned back=active_buffer^1;
        struct Frame *next=&completed[back];
        LARGE_INTEGER start,finish;
        QueryPerformanceCounter(&start);
#ifdef EC530_REAR
        const struct Frame *old=&completed[active_buffer];
        next->rear_camera=snapshot.rear_camera;
        next->upper_camera=snapshot.reading.page==2;
        if (snapshot.rear_camera==&q52_rear) {
            draw_q52_mirror(&snapshot,next->images[1],0);
            draw_q52_mirror(&snapshot,next->images[3],1);
        } else if (snapshot.rear_camera) {
            if (snapshot.payload!=last_payload || snapshot.bucket_angle!=last_bucket_angle ||
                snapshot.assist_word!=last_assist_word ||
                snapshot.reading.model!=last_reading.model ||
                snapshot.reading.page!=last_reading.page ||
                (snapshot.reading.page==1 && (snapshot.reading.density!=last_reading.density ||
                 snapshot.reading.litres!=last_reading.litres || snapshot.reading.dropped_l!=last_reading.dropped_l))) {
                last_reading=snapshot.reading;
                draw_ec950_instrument(instrument,snapshot.payload,snapshot.bucket_angle,
                                      snapshot.assist_word,snapshot.reading);
                last_payload=snapshot.payload;
                last_bucket_angle=snapshot.bucket_angle;
                last_assist_word=snapshot.assist_word;
            }
            memcpy(next->images[0],instrument,sizeof(instrument));
            void (*draw)(const struct Scene *,uint32_t *,unsigned)=
                snapshot.reading.model==30 ? draw_fw30_mirror :
                snapshot.reading.model==46 ? draw_fw46_mirror : draw_ec950_mirror;
            draw(&snapshot,next->images[1],0);
            draw(&snapshot,next->images[3],1);
        } else
#endif
        {
            draw_mirror(&snapshot,next->images[0],0);
            draw_mirror(&snapshot,next->images[1],1);
        }
#ifdef EC530_REAR
        if(next->rear_camera==&q52_rear) {
            if(q52_page==2) {
                draw_rear(&snapshot,next->images[2]);
                next->rear_serial=snapshot.serial;
            } else next->rear_serial=0;
        } else if(next->rear_camera!=old->rear_camera || !old->rear_serial || snapshot.serial-old->rear_serial>=2) {
            draw_rear(&snapshot,next->images[2]);
            next->rear_serial=snapshot.serial;
        } else {
            memcpy(next->images[2],old->images[2],sizeof(next->images[2]));
            next->rear_serial=old->rear_serial;
        }
#endif
        QueryPerformanceCounter(&finish);
        next->render_us=(LONG)((finish.QuadPart-start.QuadPart)*1000000/frequency.QuadPart);
        next->serial=snapshot.serial;
        AcquireSRWLockExclusive(&completed_lock);
        active_buffer=back;
        ReleaseSRWLockExclusive(&completed_lock);
    }
    return 0;
}

static BOOL CALLBACK start_worker(PINIT_ONCE once,PVOID parameter,PVOID *context) {
    (void)once;
    (void)parameter;
    (void)context;
    work_event=CreateEventW(NULL,FALSE,FALSE,NULL);
    if(!work_event) return FALSE;
    HANDLE thread=CreateThread(NULL,0,mirror_worker,NULL,0,NULL);
    if(!thread){CloseHandle(work_event);work_event=NULL;return FALSE;}
    SetThreadPriority(thread,THREAD_PRIORITY_BELOW_NORMAL);
    CloseHandle(thread);
    return TRUE;
}

/* Graphics only copies a completed pair. The worker always uses the newest
   sampled world, with one pending event instead of a backlog of frames. */
__declspec(dllexport) void ec530_mirrors(uint32_t *left,uint32_t *right,
#ifdef EC530_REAR
                                        uint32_t *rear,
#endif
                                        volatile LONG *frame) {
    if (!TryAcquireSRWLockShared(&completed_lock)) return;
    const struct Frame *latest=&completed[active_buffer];
    if (latest->serial && latest->serial!=(unsigned)*frame
#ifdef EC530_REAR
        && !latest->rear_camera
#endif
       ) {
        memcpy(left,latest->images[0],sizeof(latest->images[0]));
        memcpy(right,latest->images[1],sizeof(latest->images[1]));
#ifdef EC530_REAR
        memcpy(rear,latest->images[2],sizeof(latest->images[2]));
#endif
        InterlockedExchange(frame+1,latest->render_us);
        InterlockedExchange(frame,(LONG)latest->serial);
    }
    ReleaseSRWLockShared(&completed_lock);
}

#ifdef EC530_REAR
__declspec(dllexport) void ec950_all_displays(uint32_t *instrument,uint32_t *rear,
                                             volatile LONG *frame,uint32_t *mirrors) {
    if (!TryAcquireSRWLockShared(&completed_lock)) return;
    const struct Frame *latest=&completed[active_buffer];
    if (latest->rear_camera && latest->rear_camera!=&q52_rear && latest->serial!=(unsigned)*frame) {
        memcpy(instrument,latest->images[latest->upper_camera?2:0],sizeof(latest->images[0]));
        if(mirrors) {
            memcpy(mirrors,latest->images[1],sizeof(latest->images[1]));
            memcpy(mirrors+WIDTH*HEIGHT,latest->images[3],sizeof(latest->images[3]));
        }
        memcpy(rear,latest->images[latest->upper_camera?0:2],sizeof(latest->images[2]));
        InterlockedExchange(frame+1,latest->render_us);
        InterlockedExchange(frame,(LONG)latest->serial);
    }
    ReleaseSRWLockShared(&completed_lock);
}

/* Previous two-screen builds retain their original three-argument ABI. */
__declspec(dllexport) void ec950_displays(uint32_t *instrument,uint32_t *rear,volatile LONG *frame) {
    ec950_all_displays(instrument,rear,frame,NULL);
}
#endif

static void request_mirror_frame(void) {
    if(InitOnceExecuteOnce(&worker_init,start_worker,NULL,NULL)) SetEvent(work_event);
}

#ifdef EC530_REAR
#include "q52_screen.h"
#endif
