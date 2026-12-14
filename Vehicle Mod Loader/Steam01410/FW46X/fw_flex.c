#ifndef FW_EXPORT
#define FW_EXPORT __declspec(dllexport)
#endif
#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#include <math.h>
#include <stdint.h>
#include <string.h>

typedef struct {float x,y,z;} WheelPoint;
#include "hose_data.h"
static void fw_trace(const char *,unsigned);
enum { BINDING_COUNT=64, FLEET=0x2e50, FLEET_COUNT=0x2e58, FLEET_RECORD_SIZE=0x620};
typedef struct {
    const void *ecs;
    uint64_t fleet_index;
    uint64_t root;
    uint64_t parts[PART_COUNT];
    unsigned char previous[MOUNTS*40]; int ready; float axes[7]; LONGLONG clock;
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

FW_EXPORT void *FwBind(const void *ecs, uint64_t fleet_index,
                                                     const void *tree, uint64_t height)
{

    if (ecs == NULL || fleet_index > INT32_MAX)
        return NULL;
    const uint64_t root = find_named_entity(tree, height, "!GWS_FELLWARD_46");
    if (root == 0)
        return NULL;

    VisualBinding candidate = {.ecs = ecs, .fleet_index = fleet_index, .root = root};
    for (unsigned part = 0; part < PART_COUNT; ++part) {
        candidate.parts[part] = find_named_entity(tree, height, part_names[part]);
        if (!candidate.parts[part]) {fw_trace("missing",part);return NULL;}
    }

    AcquireSRWLockExclusive(&visual_lock);
    VisualBinding *vacant = NULL;
    for (unsigned index = 0; index < BINDING_COUNT; ++index) {
        VisualBinding *binding = &bindings[index];
        if (binding->ecs == ecs && binding->fleet_index == fleet_index) {
            if (binding->root==candidate.root && memcmp(binding->parts,candidate.parts,sizeof(candidate.parts))==0) {
                ReleaseSRWLockExclusive(&visual_lock);
                return NULL;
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
    fw_trace("bound",PART_COUNT);return NULL;
}

static void write_transform(TransformColumn column, const NativeTransform *value, uint32_t tick)
{
    if (memcmp(column.transform, value, sizeof(*value)) == 0)
        return;
    memcpy(column.transform, value, sizeof(*value));
    memcpy(column.changed, &tick, sizeof(tick));
}
_Static_assert(sizeof(NativeTransform)==40,"Transform size");
#include <stdio.h>
static void fw_trace(const char *msg,unsigned i){
#ifdef FW46X_TRACE
    FILE *file=NULL;
    if(!fopen_s(&file,"fw-hoses.log","a")){
        fprintf(file,"%s %u\n",msg,i); fclose(file);
    }
#else
    (void)msg; (void)i;
#endif
}
static WheelPoint addv(WheelPoint a,WheelPoint b){ return (WheelPoint){a.x+b.x,a.y+b.y,a.z+b.z}; }
static WheelPoint subv(WheelPoint a,WheelPoint b){ return (WheelPoint){a.x-b.x,a.y-b.y,a.z-b.z}; }
static WheelPoint mulv(WheelPoint a,float f){return (WheelPoint){a.x*f,a.y*f,a.z*f};}
static float lengthv(WheelPoint a){return sqrtf(a.x*a.x+a.y*a.y+a.z*a.z);}
static WheelPoint crossv(WheelPoint a,WheelPoint b){
    return (WheelPoint){a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x};
}
static WheelPoint mapped(const NativeTransform *t,WheelPoint v){
    WheelPoint p={v.x*t->scale.x,v.y*t->scale.y,v.z*t->scale.z};
    WheelPoint q={t->rotation[0],t->rotation[1],t->rotation[2]};
    WheelPoint c=mulv(crossv(q,p),2.f);
    return addv(addv(p,t->translation),addv(mulv(c,t->rotation[3]),crossv(q,c)));
}
static float jointmap(float a,float rest,float lo,float hi,float low,float high){
    return a<rest ? low*fminf(1,(a-rest)/(lo-rest)) : high*fminf(1,(a-rest)/(hi-rest));
}
static NativeTransform hinge(WheelPoint a,WheelPoint dest,float radians){
    NativeTransform t={.rotation={sinf(.5f*radians),0,0,cosf(.5f*radians)},.scale={1,1,1}};
    t.translation=subv(dest,mapped(&t,a));
    return t;
}
static NativeTransform barrel(WheelPoint start,WheelPoint end,WheelPoint a,WheelPoint b){
    WheelPoint d=subv(end,start),e=subv(b,a);
    return hinge(start,a,atan2f(e.z,e.y)-atan2f(d.z,d.y));
}
static int fw_solve(const unsigned char *record,NativeTransform *t, NativeTransform *vis){
    float ang[6];memcpy(ang,record+0x5c8,sizeof(ang));
    if(!isfinite(ang[0]+ang[3]+ang[4]+ang[5]))return 0;
    float boom=jointmap(ang[0],-.091153845f,-.87f,.48f,-.9f,.66f);
    float stick=jointmap(ang[3],-.080408163f,-2.08f,.05f,-2.3f,.15f);
    float bucket=jointmap(ang[4],-.065488225f,-3.05f,.15f,-2.77f,.2f);
    const WheelPoint o={0},a={-.15500000f,1.79500000f,0.65500000f},b={-.15500000f,1.91716718f,7.65395307f},tool={-.15500000f,-0.00429187f,4.90982515f};
    const WheelPoint r={-.15500000f,0.37509651f,5.51017542f},pin={-.15500000f,-0.30345762f,4.46628839f},j={-.15500000f,-0.16147809f,5.09748583f};
    const WheelPoint lift={0.30100000f,1.54700000f,1.24200000f},liftrod={0.30100000f,2.54685939f,3.48995264f};
    const WheelPoint crowd={-.15500000f,3.01064099f,5.41518214f},crowdrod={-.15500000f,1.96259664f,8.71978850f};
    const WheelPoint curl={-.15500000f,0.97105088f,7.99377058f};
    for(int i=0;i<MOUNTS;i++)t[i]=hinge(o,o,0);
    t[1]=hinge(a,a,boom);
    t[2]=hinge(b,mapped(t+1,b),boom+stick);
    t[3]=barrel(lift,liftrod,lift,mapped(t+1,liftrod));
    t[4]=barrel(crowd,crowdrod,mapped(t+1,crowd),mapped(t+2,crowdrod));
    NativeTransform roll=hinge(tool,tool,bucket);
    WheelPoint vec=subv(mapped(&roll,pin),r);
    float span=fmaxf(.001f,lengthv(vec));
    float proj=(0.676923186f*0.676923186f-0.646968624f*0.646968624f+span*span)/(2.f*span);
    float rise=sqrtf(fmaxf(0,0.676923186f*0.676923186f-proj*proj));
    WheelPoint rocker=addv(r,mulv((WheelPoint){0,proj*vec.y+rise*vec.z,proj*vec.z-rise*vec.y},1.f/span));
    t[5]=barrel(curl,j,mapped(t+2,curl),mapped(t+2,rocker));
    if(vis){
        vis[0]=t[1];vis[1]=t[2];
        WheelPoint base[3]={lift,mapped(t+1,crowd),mapped(t+2,curl)};
        WheelPoint tip[3]={mapped(t+1,liftrod),mapped(t+2,crowdrod),mapped(t+2,rocker)};
        const float length[]={1.998f,2.04233f,1.86933f},rod[]={1.953f,2.098f,1.748f};
        for(int i=0;i<3;i++){
            WheelPoint d=subv(tip[i],base[i]);
            float dist=lengthv(d),shell=fminf(length[i],dist-.18f);
            if(shell<=0 || !isfinite(dist))return 0;
            // The lateral centres, including the lift pair, are in the vertices.
            // Drive both halves with one rotation and keep the shaft inside the gland.
            base[i].x=tip[i].x=0;
            vis[i+2]=hinge(o,base[i],atan2f(d.z,d.y));
            vis[i+5]=vis[i+2];
            vis[i+5].translation=tip[i];
            vis[i+2].scale.y=shell/length[i];
            vis[i+5].scale.y=(dist-shell+.12f)/rod[i];
        }
        vis[8]=barrel(r,j,mapped(t+2,r),tip[2]);
        vis[9]=barrel(pin,j,mapped(t+2,mapped(&roll,pin)),tip[2]);
        vis[10]=hinge(addv(tool,(WheelPoint){0,-.37266f,.111467f}),mapped(t+2,tool),boom+stick+bucket);
    }
    return 1;
}
static int fw_pose(const unsigned char *record,NativeTransform *t){return fw_solve(record,t,NULL);}

static WheelPoint anchor(NativeTransform *t,int k,WheelPoint v){
    WheelPoint a=mapped(&t[k],v);
    if(k>=6)a=mapped(t+k-3,a);
    return a;
}
static NativeTransform align_hose(WheelPoint a,WheelPoint b,float r){
    WheelPoint d=subv(b,a);float len=lengthv(d);
    NativeTransform tr={.rotation={1,0,0,0},.translation=mulv(addv(a,b),.5f),.scale={r,len,r}};
    if(len>.00001f){
        d=mulv(d,1.f/len);
        float w=d.y<0.f ? (d.z*d.z+d.x*d.x)/(1.f-d.y) : 1.f+d.y;
        float k=sqrtf(d.z*d.z+d.x*d.x+w*w);
        if(k>.00001f){tr.rotation[0]=d.z/k;tr.rotation[2]=-d.x/k;tr.rotation[3]=w/k;}
    }
    return tr;
}
// Bring the interior end of each terminal sleeve into its fitting frame.
static WheelPoint fitting_local(NativeTransform *t,int k,WheelPoint p){
    NativeTransform inv=t[k>=6?k-3:k];
    p=subv(p,inv.translation);
    inv.translation=(WheelPoint){0};
    inv.rotation[0]=-inv.rotation[0];
    return mapped(&inv,p);
}
static NativeTransform hose_link(const Hose *h,NativeTransform *t,WheelPoint *p,int k){
    (void)t;
    return align_hose(p[k],p[k+1],h->radius);
}
static WheelPoint mixp(WheelPoint a,WheelPoint b,float u){
    return addv(mulv(a,1.f-u),mulv(b,u));
}
static void flex_line(const Hose *h,NativeTransform *t,WheelPoint *p){
    // Follow both port frames. Retain the donor route's broad bend rather than
    // solving independent link lengths, which can fold back as the stick closes.
    enum {SAMPLES=56};
    WheelPoint a=anchor(t,h->a,h->left[0]),b=anchor(t,h->b,h->right[LINKS]);
    WheelPoint path[SAMPLES+1];float arc[SAMPLES+1];
    WheelPoint mid=mixp(anchor(t,h->a,h->left[LINKS/2]),anchor(t,h->b,h->right[LINKS/2]),.5f);
    WheelPoint chord=subv(b,a);
    float span=fmaxf(.0001f,lengthv(chord));
    WheelPoint dir=mulv(chord,1.f/span);
    WheelPoint bend=subv(mid,mixp(a,b,.5f));
    float along=dir.x*bend.x+dir.y*bend.y+dir.z*bend.z;
    bend=subv(bend,mulv(dir,along));
    float len=lengthv(bend);
    float bow=fminf(.72f*span,.45f*h->step*LINKS);
    bend=mulv(bend,1.f/sqrtf(1.f+(len*len)/(bow*bow+.000001f)));
    // Quadratic arch with monotone projection along the chord and equal arc steps.
    path[0]=a;arc[0]=0;
    for(int j=1;j<=SAMPLES;j++){
        float u=(float)j/SAMPLES;
        path[j]=addv(mixp(a,b,u),mulv(bend,4.f*u*(1.f-u)));
        arc[j]=arc[j-1]+lengthv(subv(path[j],path[j-1]));
    }
    p[0]=a;p[LINKS]=b;
    for(int i=1,j=1;i<LINKS;i++){
        float s=arc[SAMPLES]*i/LINKS;
        while(j<SAMPLES && arc[j]<s)++j;
        p[i]=mixp(path[j-1],path[j],(s-arc[j-1])/fmaxf(.000001f,arc[j]-arc[j-1]));
    }
}
// +X is cab left, +Z is forward. The new meshes retain the original world-space vertices.
_Static_assert(PART_COUNT == MOUNTS+LINKS*LINES+11+5,"Cab group order");
static struct { uint64_t owner; float axis[4]; int valid; } pilot;
void fw_pilot(uint64_t owner,float reach,float slew,float lower,float curl) {
    AcquireSRWLockExclusive(&visual_lock);
    pilot.owner=owner;pilot.valid=1;
    pilot.axis[0]=reach;pilot.axis[1]=slew;pilot.axis[2]=lower;pilot.axis[3]=curl;
    ReleaseSRWLockExclusive(&visual_lock);
}
static float fw_unit(float v){
    return isfinite(v)?fmaxf(-1.f,fminf(v,1.f)):0;
}
static NativeTransform fw_joint(WheelPoint pivot,float pitch,float lateral,const NativeTransform *body){
    // Rotation vector avoids bias when two functions operate at once.
    float length=hypotf(pitch,lateral);
    float k=length>1.e-6f?sinf(.5f*length)/length:.5f;
    float x=pitch*k,z=-lateral*k,w=cosf(.5f*length);
    float c=body->rotation[3],s=body->rotation[1];
    NativeTransform q={.rotation={c*x+s*z,s*w,c*z-s*x,c*w},.scale={1,1,1}};
    q.translation=subv(mapped(body,pivot),mapped(&q,pivot));
    return q;
}
static void fw_cab_pose(const float *u,const NativeTransform *body,NativeTransform *q){
    for(int j=0;j<2;j++){
        float pitch=u[j*2],lateral=u[j*2+1];
        float limit=.29f/fmaxf(1.f,hypotf(pitch,lateral));
        q[j]=fw_joint((WheelPoint){j?.805f:1.451f,2.063f,.822f},pitch*limit,lateral*limit,body);
        q[j+2]=fw_joint((WheelPoint){j?1.024f:1.236f,1.651f,1.292f},u[4+j]*.202f,0,body);
    }
    q[4]=fw_joint((WheelPoint){1.492f,1.84f,.714f},-.84f*u[6],0,body);
}
static int fw_cab_step(float *u,const float *goal,float dt){
    int changed=0;
    for(int i=0;i<7;i++){
        float target=fw_unit(goal[i]),old=u[i];
        float tau=i==6?.115f:(i>=4?.055f:(target==0?.045f:.069f));
        u[i]+=(target-old)*(1.f-expf(-dt/tau));
        if(fabsf(target-u[i])<.001f)u[i]=target;
        changed|=old!=u[i];
    }
    return changed;
}
static void fw_animate(VisualBinding *b,const unsigned char *record,const NativeTransform *body,TransformColumn *dst,uint32_t tick){
    float goal[7]={0},track[2];
    if(pilot.valid && b->fleet_index==pilot.owner)memcpy(goal,pilot.axis,sizeof(pilot.axis));
    memcpy(track,record+0x5c0,sizeof(track));
    for(int j=0;j<2;j++)goal[4+j]=fabsf(track[j])>.018f?track[j]/1.5f:0.f;
    goal[6]=record[0x607]==1?1.f:0.f;
    LARGE_INTEGER now,hz;
    QueryPerformanceCounter(&now);QueryPerformanceFrequency(&hz);
    float dt=b->clock?fminf(.08f,(float)(now.QuadPart-b->clock)/(float)hz.QuadPart):.016f;
    if(!b->clock)b->axes[6]=goal[6];
    b->clock=now.QuadPart;
    if(!fw_cab_step(b->axes,goal,dt) && b->ready && !memcmp(body,b->previous,sizeof(*body)))return;
    NativeTransform q[5];
    fw_cab_pose(b->axes,body,q);
    for(int i=0;i<5;i++)write_transform(dst[PART_COUNT-5+i],q+i,tick);
}


FW_EXPORT void FwLines(const void *ecs,const void *sim_world,uint64_t component,uint32_t tick,void *reserved){
    (void)reserved;
    if(!ecs || !sim_world)return;
    const unsigned char *world=ecs,*sim=sim_world,*fleet=ptr(sim+FLEET);
    if(!fleet)return;
    AcquireSRWLockExclusive(&visual_lock);
    for(unsigned n=0;n<BINDING_COUNT;n++){
        VisualBinding *b=bindings+n;
        if(b->ecs!=ecs)continue;
        const unsigned char *meta;
        if(!entity_live(world,b->root,&meta)){b->ecs=NULL;continue;}
        if(b->fleet_index>=u64(sim+FLEET_COUNT) || fleet[b->fleet_index*FLEET_RECORD_SIZE+0x616]!=25)continue;
        TransformColumn dst[PART_COUNT];NativeTransform t[MOUNTS];int j;
        for(j=0;j<PART_COUNT;++j){
            dst[j]=transform_at(world,b->parts[j],component);
            if(!dst[j].transform || !dst[j].changed)break;
            if(j<MOUNTS)memcpy(t+j,dst[j].transform,sizeof(t[0]));
        }
        NativeTransform vis[11];
        if(j!=PART_COUNT || !fw_solve(fleet+b->fleet_index*FLEET_RECORD_SIZE,t,vis))continue;
        for(int i=0;i<11;i++)write_transform(dst[PART_COUNT-16+i],vis+i,tick);
        fw_animate(b,fleet+b->fleet_index*FLEET_RECORD_SIZE,t,dst,tick);
        if(!b->ready || memcmp(b->previous,t,sizeof(t))!=0){
            FILE *log=NULL;
#ifdef FW46X_TRACE
            if(b->ready==0 || b->ready==12 || b->ready==100)fopen_s(&log,"fw-hoses.log","a");
#endif
            if(log)for(int i=0;i<3;i++){
                NativeTransform v,u;
                memcpy(&v,dst[PART_COUNT-14+i].transform,sizeof v);
                memcpy(&u,dst[PART_COUNT-11+i].transform,sizeof u);
                WheelPoint axis=subv(mapped(&v,(WheelPoint){0,1,0}),v.translation);
                float miss=lengthv(crossv(axis,subv(u.translation,v.translation)))/lengthv(axis);
                fprintf(log,"ram %d lateral %.6f mm scale %.4f %.4f\n",i+1,1000.f*miss,v.scale.y,u.scale.y);
            }
            if(log)for(int k=0;k<MOUNTS;k++){
                NativeTransform q=t[k];
                fprintf(log,"%s (%.4f %.4f %.4f %.4f) [%.4f %.4f %.4f] S%.3f %.3f %.3f\n",part_names[k],q.rotation[0],q.rotation[1],q.rotation[2],q.rotation[3],q.translation.x,q.translation.y,q.translation.z,q.scale.x,q.scale.y,q.scale.z);
            }
            for(int l=0;l<LINES;++l){
                const Hose *h=pipes+l;WheelPoint p[LINKS+1];
                flex_line(h,t,p);
                float dist=lengthv(subv(p[0],p[LINKS]));
                if(log)fprintf(log,"%d span %.4f rest %.4f\n",l,dist,h->step*LINKS);
                if(!isfinite(dist)||dist>4.f)continue;
                for(int k=0;k<LINKS;k++){
                    NativeTransform tr=hose_link(h,t,p,k);
                    write_transform(dst[MOUNTS+LINKS*l+k],&tr,tick);
                }
            }
            if(log)fclose(log);
            memcpy(b->previous,t,sizeof(t));
            if(b->ready<101)++b->ready;
        }
    }
    ReleaseSRWLockExclusive(&visual_lock);
}
