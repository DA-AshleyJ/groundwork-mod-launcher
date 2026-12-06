#include "steam_01410_cargo_layout.h"

/* On-foot collision for the Groundwork 0.1.4.10 aggregate tipper. */
#include <stdint.h>
#include <string.h>
int _fltused=0;

typedef struct { float x,y,z; } Vec;
typedef struct { float x,y,z,w; } Quaternion;
typedef struct { Vec centre, half; } Box;
enum { TRAILERS=GW_WORLD_TRAILERS, TRAILER_COUNT=GW_WORLD_TRAILER_COUNT, STRIDE=GW_TRAILER_STRIDE,
       PLAYER_X=0xff0, PLAYER_Y=0xff4, PLAYER_Z=0xff8 };
static const char prefix[]="runtime-aggregate-tipper-";
static const Box shell[]={
    {{0,1.48f,1.108f},{1.17f,.075f,4.45f}},
    {{1.19f,2.50f,1.153f},{.0475f,.99f,4.415f}},
    {{-1.19f,2.50f,1.153f},{.0475f,.99f,4.415f}},
    {{0,2.50f,5.588f},{1.16f,.985f,.05f}},
    {{0,2.47f,-3.372f},{1.175f,.965f,.05f}},
};
static const Box chassis[]={
    {{0,1.04f,1.298f},{.53f,.13f,4.65f}},
    /* Rear underrun beam, lamp trays and their fixed frame supports. */
    {{0,.51f,-3.587f},{1.20f,.085f,.10f}},
    {{.84f,.775f,-3.503f},{.32f,.093f,.087f}},
    {{-.84f,.775f,-3.503f},{.32f,.093f,.087f}},
    {{.79f,.76f,-3.432f},{.055f,.115f,.145f}},
    {{-.79f,.76f,-3.432f},{.055f,.115f,.145f}},
    {{.49f,.73f,-3.422f},{.08f,.28f,.12f}},
    {{-.49f,.73f,-3.422f},{.08f,.28f,.12f}},
};
static const float sample_height[]={.21f,.75f,1.30f,1.62f};
static const Vec hinge={0,1.358f,-3.352f};

static float f32(const unsigned char *p) {
    float value;
    memcpy(&value,p,sizeof value);
    return value;
}
static uint64_t u64(const unsigned char *p) {
    uint64_t value;
    memcpy(&value,p,sizeof value);
    return value;
}
static Vec vec(const unsigned char *p) {
    Vec value={f32(p),f32(p+4),f32(p+8)};
    return value;
}
static int good(Vec p) {
    return p.x > -10000 && p.x < 10000 && p.y > -10000 && p.y < 10000
        && p.z > -10000 && p.z < 10000;
}
static float abs_f(float p) {return p<0?-p:p;}
static Vec sub(Vec a,Vec b) {
    Vec r={a.x-b.x,a.y-b.y,a.z-b.z};
    return r;
}
static Vec local(Vec p,Quaternion q) {
    /* Apply the inverse of the native unit quaternion. */
    Vec t={2*(q.z*p.y-q.y*p.z),2*(q.x*p.z-q.z*p.x),2*(q.y*p.x-q.x*p.y)};
    Vec r={p.x+q.w*t.x+q.z*t.y-q.y*t.z,
           p.y+q.w*t.y+q.x*t.z-q.z*t.x,
           p.z+q.w*t.z+q.y*t.x-q.x*t.y};
    return r;
}
static int aggregate_tipper(const unsigned char *record) {
    const uint64_t size=u64(record+0x50);
    const char *id=(const char *)(uintptr_t)u64(record+0x48);
    if (!id || size<sizeof prefix || size>63) return 0;
    for (unsigned j=0;j<sizeof prefix-1;j++)
        if (id[j]!=prefix[j]) return 0;
    return 1;
}
static Quaternion orientation(const unsigned char *record) {
    Quaternion q={f32(record+0x178),f32(record+0x17c),f32(record+0x180),f32(record+0x184)};
    return q;
}
static int unit(Quaternion q) {
    const float norm=q.x*q.x+q.y*q.y+q.z*q.z+q.w*q.w;
    return norm>.99f && norm<1.01f;
}

__declspec(dllexport) int TipperUseDeckProbe(const unsigned char *record,float world_x,float world_z) {
    if (!aggregate_tipper(record)) return 1;
    const Vec pos=vec(record+0x188);
    const Quaternion q=orientation(record);
    if (!good(pos) || !unit(q)) return 0;

    /* Invert the horizontal projection of the flat bed, including trailer pitch and roll. */
    const float xx=1-2*(q.y*q.y+q.z*q.z), xz=2*(q.x*q.z+q.w*q.y);
    const float zx=2*(q.x*q.z-q.w*q.y), zz=1-2*(q.x*q.x+q.y*q.y);
    const float det=xx*zz-xz*zx;
    if (abs_f(det)<.1f) return 0;
    const Box floor=shell[0];
    const float y=floor.centre.y+floor.half.y;
    const float dx=world_x-pos.x-2*(q.x*q.y-q.w*q.z)*y;
    const float dz=world_z-pos.z-2*(q.y*q.z+q.w*q.x)*y;
    const float x=(zz*dx-xz*dz)/det;
    const float z=(xx*dz-zx*dx)/det;
    return abs_f(x-floor.centre.x)<=floor.half.x && abs_f(z-floor.centre.z)<=floor.half.z;
}
static Vec unpitch(Vec p,float s,float c) {
    float y=p.y-hinge.y,z=p.z-hinge.z;
    Vec r={p.x,hinge.y+c*y-s*z,hinge.z+s*y+c*z};
    return r;
}
static int axis(float origin,float delta,float bound,float *enter,float *exit) {
    if (abs_f(delta)<.000001f) return origin>=-bound && origin<=bound;
    float t1=(-bound-origin)/delta,t2=(bound-origin)/delta;
    float a=t1<t2?t1:t2,b=t1<t2?t2:t1;
    if (a>*enter) *enter=a;
    if (b<*exit) *exit=b;
    return *enter<=*exit;
}
static float hit(Vec p,Vec n,Box box,float limit) {
    Vec a=sub(p,box.centre),d=sub(n,p);
    const float radius=.27f;
    Vec h={box.half.x+radius,box.half.y+radius,box.half.z+radius};
    if (abs_f(a.x)<h.x && abs_f(a.y)<h.y && abs_f(a.z)<h.z) return limit;
    float enter=0,exit=limit;
    if (axis(a.x,d.x,h.x,&enter,&exit) && axis(a.y,d.y,h.y,&enter,&exit)
        && axis(a.z,d.z,h.z,&enter,&exit)) return enter;
    return limit;
}

__declspec(dllexport) void TipperResolveWalk(unsigned char *sim,float old_x,float old_z,float phase) {
    const uint64_t count=u64(sim+TRAILER_COUNT);
    if (!count || count>128) return;
    const unsigned char *record=(const unsigned char *)(uintptr_t)u64(sim+TRAILERS);
    if (!record) return;
    Vec p={old_x,f32(sim+PLAYER_Y),old_z},n={f32(sim+PLAYER_X),p.y,f32(sim+PLAYER_Z)};
    if (!good(p) || !good(n) || (p.x==n.x && p.z==n.z)) return;
    float first=1;
    for (uint64_t i=0;i<count;i++,record+=STRIDE) {
        const Vec pos=vec(record+0x188);
        if (abs_f(p.x-pos.x)>12 || abs_f(p.z-pos.z)>12 || !good(pos)) continue;
        if (!aggregate_tipper(record)) continue;
        const Quaternion q=orientation(record);
        if (!unit(q)) continue;
        float bed_phase=phase;
        if (!(bed_phase>=0 && bed_phase<=1)) {
            bed_phase=f32(record+GW_TRAILER_BED_PHASE);
            if (!(bed_phase>=0 && bed_phase<=1)) bed_phase=1;
        }
        const float angle=(1-bed_phase)*.8552113335f;
        const float a2=angle*angle;
        const float s=angle*(1+a2*(-.1666666667f+a2*(.0083333333f-a2*.0001984127f)));
        const float c=1+a2*(-.5f+a2*(.0416666667f-a2*.0013888889f));
        for (unsigned h=0;h<sizeof sample_height/sizeof *sample_height;h++) {
            Vec a=p,b=n;
            a.y+=sample_height[h]; b.y+=sample_height[h];
            a=local(sub(a,pos),q); b=local(sub(b,pos),q);
            for (unsigned shape=0;shape<sizeof chassis/sizeof *chassis;shape++)
                first=hit(a,b,chassis[shape],first);
            a=unpitch(a,s,c); b=unpitch(b,s,c);
            for (unsigned shape=0;shape<sizeof shell/sizeof *shell;shape++) {
                /* The open tailgate has its own animation transform. */
                if (shape==4 && bed_phase<.99f) continue;
                first=hit(a,b,shell[shape],first);
            }
        }
    }
    if (first<1) {
        const float safe=first>.002f?first-.002f:0;
        n.x=p.x+(n.x-p.x)*safe;
        n.z=p.z+(n.z-p.z)*safe;
        memcpy(sim+PLAYER_X,&n.x,sizeof n.x);
        memcpy(sim+PLAYER_Z,&n.z,sizeof n.z);
    }
}
