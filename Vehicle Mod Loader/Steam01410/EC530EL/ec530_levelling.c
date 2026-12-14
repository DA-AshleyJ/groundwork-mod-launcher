#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <mmsystem.h>
#include <math.h>
#include <stdint.h>
#include <string.h>
#include "cab_panel.h"
#include "ec950_audio.h"
#include "fw_fleet.h"

#ifdef EC530_MIRRORS
#include "ec950_camera.h"
void ec530_mirror_sample(const unsigned char *ctx,const unsigned char *m,unsigned ticks);
void ec950_assist_sample(LONG word);
#endif

#define INPUT_BYTES 0x1220
#define ANALOG_ROOT 0x10c8
#define ANALOG_HEIGHT 0x10d0
#define ANALOG_SIZE 0x10d8
#define DIGITAL_ROOT 0x1080
#define DIGITAL_HEIGHT 0x1088
#define DIGITAL_SIZE 0x1090
#define BIT(n) (1u << (n))
#define MAX_LEAF_KEYS 11
#define U8(p,o) (*(const uint8_t *)((p)+(o)))
#define U16(p,o) (*(const uint16_t *)((p)+(o)))
#define U64(p,o) (*(const uint64_t *)((p)+(o)))
#define F32(p,o) (*(const float *)((p)+(o)))

enum Action {BOOM_UP, BOOM_DOWN, RECALL_BUTTON, PANEL_BUTTON, STICK_IN, STICK_OUT, CURL, DUMP};
enum Status {OFF, READY, GRADE, MANUAL, RECALL, LIMIT, STANDBY, SAVED_ANGLE};
enum TestKeys {TEST_ENABLED=1, TEST_BENCH=2, TEST_RECALL_PAD=4};
static const float pitch_tolerance=.010f, height_tolerance=.022f;
static const char spawn_prefix[]="runtime-spawn-";
static const char ec530_suffix[]="-volvo-ec530el";
static const char ec950_suffix[]="-volvo-ec950el";

/* The first word is a single atomic render snapshot. The rest belongs to the
   vehicle tick, including the unrounded values used by private verification. */
struct Control {
    volatile LONG screen;
    uint32_t enabled, was_bench, ticks, grade_ticks, manual_ticks, recall_ticks, needs_recall;
    float grade, height, saved_pitch, pitch, boom, stick, bucket;
    float boom_target, boom_command, bucket_command, stick_rate, previous_stick;
    uint32_t previous_status, pad;
    ULONGLONG next_pad_scan;
    uint32_t was_screen_button, panel_recall;
    uint16_t grade_saved, machine_kind;
    float arm_command;
};
_Static_assert(sizeof(struct Control)==112,"Control overlaps native resolver state");

static float clamp(float x,float lo,float hi) {
    return fmaxf(lo,fminf(x,hi));
}

static const unsigned char *selected_kind(const unsigned char *ctx,const char *model_suffix,unsigned kind) {
    if (!ctx || U8(ctx,0x100c)) return NULL;
    uint64_t index=U64(ctx,0x3178), count=U64(ctx,0x2e58);
    const unsigned char *fleet=(const unsigned char *)U64(ctx,0x2e50);
    if (!fleet || index>=count) return NULL;
    const unsigned char *m=fleet+index*0x620;
    const char *id=(const char *)U64(m,8);
    const size_t prefix_length=sizeof(spawn_prefix)-1, suffix_length=strlen(model_suffix);
    uint64_t length=U64(m,0x10);
    if (!id || U8(m,0x616)!=kind || length<=prefix_length+suffix_length || length>prefix_length+suffix_length+20)
        return NULL;
    uint64_t suffix_start=length-suffix_length;
    if (memcmp(id,spawn_prefix,prefix_length) || memcmp(id+suffix_start,model_suffix,suffix_length))
        return NULL;
    for (size_t pos=prefix_length; pos<suffix_start; ++pos)
        if (id[pos]<'0' || id[pos]>'9') return NULL;
    return m;
}

static const unsigned char *selected_machine(const unsigned char *ctx,const char *suffix) {
    return selected_kind(ctx,suffix,25);
}

static void truck_tick(const unsigned char *ctx,float dt) {
    const unsigned char *loader=selected_kind(ctx,"-volvo-l120h",15);
    loader_audio_update(loader!=NULL,loader?F32(loader,0x594):0,loader?F32(loader,0x59c):0,
                        loader?F32(loader,0x5c8):0,loader?F32(loader,0x5d8):0,dt);
    const unsigned char *m=selected_kind(ctx,"-scania-xt-6x4",18);
    scania_audio_update(m!=NULL,m && U8(ctx,0x31b3)==2,m?F32(m,0x594):0,m?F32(m,0x59c):0,dt);
}

#ifdef GWS_Q52
static const unsigned char *vehicle_tick(const unsigned char *,const unsigned char *,unsigned char *,float);
#else
static const unsigned char *vehicle_tick(const unsigned char *ctx,const unsigned char *input,unsigned char *scratch,float dt) {
    (void)scratch;
    truck_tick(ctx,dt);
    return input;
}
#endif

__declspec(dllexport) const void *scania_input(const unsigned char *ctx,const unsigned char *input,
        struct Control *s,unsigned char *scratch,unsigned test,float dt) {
    (void)s; (void)scratch;
    if(!test) input=vehicle_tick(ctx,input,scratch,dt);
    return input;
}

/* Steam 0.1.4.10 EX-76 joint remap (renderer 0x784bf80, 0x7853fd0).
   The physical angle is offset from the mesh's neutral pose and each
   direction has its own scale. */
static double ec950_joint(double angle,double neutral,double low,double high,
                          double visual_low,double visual_high) {
    if (angle<neutral) return visual_low*fmin(1.,(angle-neutral)/(low-neutral));
    return visual_high*fmin(1.,(angle-neutral)/(high-neutral));
}

static void rotate_pair(double *a,double *b,double angle) {
    double c=cos(angle),s=sin(angle),x=*a,y=*b;
    *a=c*x-s*y;
    *b=s*x+c*y;
}

/* Transform a bucket bind point through the rendered joints, in X,Y,Z order. */
static int ec950_point(double xyz[3],const double *point,const double *rig,
                       const unsigned char *m,const float *body) {
    const double boom=F32(m,0x5c8),stick=F32(m,0x5d4),bucket=F32(m,0x5d8),swing=F32(m,0x5dc);
    if (!isfinite(boom+stick+bucket+swing)) return 0;
    double angles[3]={
        ec950_joint(bucket,-.065488225,-3.05,.15,-2.77,.2),
        ec950_joint(stick,-.080408163,-2.08,.05,-2.3,.15),
        ec950_joint(boom,-.091153845,-.87,.48,-.9,.66)
    };
    double x=point[0],y=point[1],z=point[2];
    for(int i=0;i<3;i++) {
        const double *pivot=rig+3+3*i;
        y-=pivot[1]; z-=pivot[2];
        rotate_pair(&y,&z,angles[i]);
        y+=pivot[1]; z+=pivot[2];
    }
    rotate_pair(&z,&x,swing);
    /* Native transform from 0x784d450, XYZW rotation followed by XYZ
       position, including rotation about a supporting track edge. */
    const double a=body[0],b=body[1],c=body[2],w=body[3];
    const double tx=2.*(b*z-c*y),ty=2.*(c*x-a*z),tz=2.*(a*y-b*x);
    xyz[0]=body[4]+x+w*tx+b*tz-c*ty;
    xyz[1]=body[5]+y+w*ty+c*tx-a*tz;
    xyz[2]=body[6]+z+w*tz+a*ty-b*tx;
    return isfinite(xyz[0]+xyz[1]+xyz[2]);
}

static int sample_named(const unsigned char *p,const char *name) {
    size_t len=strlen(name);
    return U64(p,8) && U64(p,0x10)==len && !memcmp((const char *)U64(p,8),name,len);
}

/* Use the measured inner shell for the native digging bucket. Preserve the
   engine's allocation, sample names and material parameters. Other layouts
   (including older rigs) use the translated original samples below. */
static int ec950_shell(unsigned char *result,unsigned char *samples,
                       const double *rig,const unsigned char *m,const float *body) {
    if (!(rig[12]>0.) || !sample_named(samples,"tooth_1") ||
        !sample_named(samples+3*0x48,"tooth_4") ||
        !sample_named(samples+4*0x48,"cutting_floor") ||
        !sample_named(samples+21*0x48,"top_lip")) return 0;
    double points[20][3];
    for (int i=0;i<20;i++)
        if (!ec950_point(points[i],rig+13+3*i,rig,m,body)) return 0;
    const double width=rig[73];
    if (!(width>0.) || !isfinite(width)) return 0;
    for (int n=0;n<22;n++) {
        unsigned char *p=samples+n*0x48;
        const int index=n<4?0:n-3;
        const double lane=n<4?(n-1.5)*rig[12]/3.:0.;
        for (int i=0;i<3;i++) {
            const double offset=lane*F32(p,0x30+4*i);
            *(float *)(p+0x18+4*i)=(float)(points[index][i]+offset);
            *(float *)(p+0x24+4*i)=(float)(points[index+1][i]+offset);
        }
        if (n>=4) *(float *)(p+0x3c)=(float)width;
    }
    for (int i=0;i<3;i++) {
        const double half=.5*width*F32(samples,0x30+4*i);
        *(float *)(result+0x1c+4*i)=(float)(points[0][i]-half);
        *(float *)(result+0x28+4*i)=(float)(points[0][i]+half);
        *(float *)(result+0x34+4*i)=(float)points[0][i];
    }
    return 1;
}

/* Steam 0.1.4.10 builds the guide, hydraulic probes and both terrain
   paths from the bucket geometry at 0x784e570. Each native sample has two
   world-space endpoints. Move them together before the game computes
   bounds, previous/current motion, material queries and payload credit. */
__declspec(dllexport) int ec950_bucket_geometry(unsigned char *result,const double *rig,
                                               const unsigned char *m,const float *body) {
    double xyz[3],tooth[3]={0},delta[3],edge_delta[3];
    if (!result || !rig || !m || U8(m,0x616)!=25 || U64(result,0)==(UINT64_C(1)<<63)
        || U8(result,0x18)!=1 || !body || !ec950_point(xyz,rig,rig,m,body)) return 0;
    unsigned char *samples=(unsigned char *)U64(result,8);
    const uint64_t count=U64(result,0x10);
    if (count>U64(result,0) || count>1024 || (count && !samples)) return 0;
    size_t teeth=0;
    for (size_t n=0;n<count;n++) {
        const unsigned char *p=samples+0x48*n;
        const char *name=(const char *)U64(p,8);
        if (name && U64(p,0x10)>=6 && !memcmp(name,"tooth_",6)) {
            for (int i=0;i<3;i++) tooth[i]+=F32(p,0x18+4*i);
            ++teeth;
        }
    }
    for (int i=0;i<3;i++) {
        const double centre=F32(result,0x34+4*i);
        edge_delta[i]=xyz[i]-centre;
        delta[i]=teeth ? xyz[i]-tooth[i]/teeth : edge_delta[i];
        if (!isfinite(delta[i]+edge_delta[i]) || fabs(delta[i])>10. || fabs(edge_delta[i])>10.)
            return 0;
    }
    if (count==22 && teeth==4 && ec950_shell(result,samples,rig,m,body)) return 1;
    for (int i=0;i<3;i++) {
        *(float *)(result+0x1c+4*i)+=(float)edge_delta[i];
        *(float *)(result+0x28+4*i)+=(float)edge_delta[i];
        *(float *)(result+0x34+4*i)=(float)xyz[i];
    }
    for (size_t n=0;n<count;n++) {
        unsigned char *p=samples+0x48*n;
        for (int i=0;i<3;i++) {
            *(float *)(p+0x18+4*i)+=(float)delta[i];
            *(float *)(p+0x24+4*i)+=(float)delta[i];
        }
    }
    return 1;
}

static float mapped_action(const unsigned char *input, unsigned char action, int analog) {
    const unsigned char *node=(const unsigned char *)U64(input,analog?ANALOG_ROOT:DIGITAL_ROOT);
    uint64_t height=U64(input,analog?ANALOG_HEIGHT:DIGITAL_HEIGHT);
    unsigned length=analog?0x36:0x0a, keys=analog?0x38:0x0c, children=analog?0x48:0x18;
    while (node && height<8) {
        unsigned n=U16(node,length), j=0;
        if (n>MAX_LEAF_KEYS) break;
        while (j<n && node[keys+j]<action) ++j;
        if (j<n && node[keys+j]==action) return analog?F32(node,8+j*4):1.0f;
        if (!height) break;
        --height;
        node=(const unsigned char *)U64(node,children+j*8);
    }
    return 0;
}

static float action(const unsigned char *input, unsigned char key) {
    return fmaxf(mapped_action(input,key,0),mapped_action(input,key,1));
}

static int foreground(void) {
    DWORD pid=0;
    HWND window=GetForegroundWindow();
    if (window) GetWindowThreadProcessId(window,&pid);
    return pid==GetCurrentProcessId();
}

static int dualsense_l3(struct Control *s) {
    if (s->pad) {
        JOYINFOEX info={0};
        info.dwSize=sizeof(info);
        info.dwFlags=JOY_RETURNBUTTONS;
        if (joyGetPosEx(s->pad-1,&info)==JOYERR_NOERROR) return (info.dwButtons & BIT(10))!=0;
        s->pad=0;
    }
    ULONGLONG now=GetTickCount64();
    if (now>=s->next_pad_scan) {
        s->next_pad_scan=now+2000;
        for (UINT id=0;id<16;++id) {
            JOYCAPSW caps;
            if (joyGetDevCapsW(id,&caps,sizeof(caps))==JOYERR_NOERROR &&
                caps.wMid==0x054c && caps.wPid==0x0ce6) {
                s->pad=id+1;
                break;
            }
        }
    }
    return 0;
}

static float vertical(float y,float z,float angle) {
    return y*cosf(angle)-z*sinf(angle);
}

struct RigPoint { float y,z; };
struct DigRig {
    uint32_t version;
    float boom_min,boom_max,bucket_min,bucket_max;
    struct RigPoint pivot,boom,arm,tooth,heel;
    float edge_bind_pitch;
};
_Static_assert(sizeof(struct DigRig)==64,"Unexpected EC530EL Dig Assist rig layout");

/* The released boom and bucket share the native EX-76 motion envelope. The
   machine's central tooth and heel provide the cutting face reference. */
static const struct DigRig released_rig={
    1,-.87f,.45f,-3.05f,.15f,
    {2.499845f,.032649f},{.104435f,7.747815f},{-2.054904f,-2.908890f},
    {2.104928f,.648619f},{1.5296f,-.9046f},.354f,
};

static float floor_offset(const struct DigRig *rig,float pitch) {
    return fminf(vertical(rig->tooth.y,rig->tooth.z,pitch),vertical(rig->heel.y,rig->heel.z,pitch));
}

static float cutting_height(const struct DigRig *rig,float root_y,float slope,float boom,float stick,float bucket) {
    return root_y+vertical(rig->pivot.y,rig->pivot.z,slope)+vertical(rig->boom.y,rig->boom.z,slope+boom)
        +vertical(rig->arm.y,rig->arm.z,slope+boom+stick)+floor_offset(rig,slope+boom+stick+bucket);
}

static float solve_boom(const struct DigRig *rig,float grade,float root,float slope,float initial,float stick,float bucket_pitch) {
    float target=grade-root-vertical(rig->pivot.y,rig->pivot.z,slope)-floor_offset(rig,bucket_pitch);
    float y=rig->boom.y+vertical(rig->arm.y,rig->arm.z,stick);
    float z=rig->boom.z+rig->arm.y*sinf(stick)+rig->arm.z*cosf(stick);
    float a=initial+slope;
    for (int i=0;i<4;++i) {
        float derivative=-y*sinf(a)-z*cosf(a);
        if (fabsf(derivative)<.7f) break;
        a+=clamp((target-vertical(y,z,a))/derivative,-.22f,.22f);
    }
    return a-slope;
}

static unsigned signed_value(float value) {
    unsigned magnitude=(unsigned)fminf(255.0f,roundf(fabsf(value)));
    return magnitude|((value<0 && magnitude)?BIT(8):0);
}

static void publish(struct Control *s,const struct DigRig *rig,enum Status status) {
    unsigned delta=s->enabled?signed_value((s->height-s->grade)*100):0;
    float angle=remainderf(rig->edge_bind_pitch-s->pitch,3.141592654f);
    float saved=remainderf(rig->edge_bind_pitch-s->saved_pitch,3.141592654f);
    unsigned word=signed_value(angle*57.2957795f)|(delta<<9)|((unsigned)status<<18);
    if (s->enabled) word|=signed_value(saved*57.2957795f)<<21;
    s->previous_status=status;
    InterlockedExchange(&s->screen,(LONG)word);
#ifdef EC530_MIRRORS
    if (s->machine_kind==950 || s->machine_kind==30 || s->machine_kind==46) ec950_assist_sample((LONG)word);
#endif
}

static void set_value(unsigned char *leaf,unsigned *length,unsigned char key,float value) {
    unsigned j=0,n=*length;
    while (j<n && leaf[0x38+j]<key) ++j;
    if (j==n || leaf[0x38+j]!=key) {
        if (value==0 || n==MAX_LEAF_KEYS) return;
        memmove(leaf+8+(j+1)*4,leaf+8+j*4,(n-j)*4);
        memmove(leaf+0x38+j+1,leaf+0x38+j,n-j);
        ++*length;
    }
    leaf[0x38+j]=key;
    *(float *)(leaf+8+j*4)=value;
}

/* Slowing the arm uses the same analogue action as the operator. If the
   command originated from a key, remove just those two held actions from the
   copied digital leaf so the native tick does not also apply full speed. */
static int replace_digital_arm(const unsigned char *input,unsigned char *scratch,unsigned char *leaf) {
    const unsigned char *root=(const unsigned char *)U64(input,DIGITAL_ROOT);
    if (!root) return 1;
    if (U64(input,DIGITAL_HEIGHT)) return 0;
    unsigned n=U16(root,0x0a), used=0;
    if (n>MAX_LEAF_KEYS) return 0;
    memcpy(leaf,root,0x18);
    for (unsigned i=0;i<n;++i) {
        unsigned char key=root[0x0c+i];
        if (key!=STICK_IN && key!=STICK_OUT) leaf[0x0c+used++]=key;
    }
    *(uint16_t *)(leaf+0x0a)=(uint16_t)used;
    *(uintptr_t *)(scratch+DIGITAL_ROOT)=used?(uintptr_t)leaf:0;
    *(size_t *)(scratch+DIGITAL_SIZE)=used;
    return 1;
}

static const void *merge(const unsigned char *input,unsigned char *scratch,
        float boom,float bucket,int govern_arm,float arm) {
    const unsigned char *current=(const unsigned char *)U64(input,ANALOG_ROOT);
    if (U64(input,ANALOG_HEIGHT)) return NULL;
    unsigned n=current?U16(current,0x36):0;
    if (n>MAX_LEAF_KEYS) return NULL;
    memcpy(scratch,input,INPUT_BYTES);
    unsigned char *leaf=scratch+INPUT_BYTES;
    memset(leaf,0,0xa8);
    if (current) memcpy(leaf,current,0x48);
    if (govern_arm) {
        if (!replace_digital_arm(input,scratch,leaf+0xa8)) return NULL;
        set_value(leaf,&n,STICK_IN,0);
        set_value(leaf,&n,STICK_OUT,0);
    }
    const unsigned char keys[]={boom>0?BOOM_DOWN:BOOM_UP,bucket>0?CURL:DUMP,arm>0?STICK_IN:STICK_OUT};
    const float amounts[]={fabsf(boom),fabsf(bucket),govern_arm?fabsf(arm):0};
    for (int i=0;i<3;++i) {
        if (amounts[i]==0) continue;
        set_value(leaf,&n,keys[i]^1,0);
        set_value(leaf,&n,keys[i],amounts[i]);
        unsigned j=0;
        while (j<n && leaf[0x38+j]!=keys[i]) ++j;
        if (j==n) return NULL;
    }
    *(uint16_t *)(leaf+0x36)=(uint16_t)n;
    *(uintptr_t *)(scratch+ANALOG_ROOT)=(uintptr_t)leaf;
    *(size_t *)(scratch+ANALOG_SIZE)=n;
    return scratch;
}


#ifdef GWS_Q52
// Active return to the cutting plane. Preserve the game's own lift limit,
// hydraulics, toggle and all unrelated axes, only adding bucket valve input.
#include <stdio.h>
extern volatile LONG q52pitch,q52pitchAge,q52pitchIndex;
static int q52Countdown;
static const void *q52Return(const unsigned char*ctx,const unsigned char*m,const unsigned char*input,
                             unsigned char*scratch,float dt){
 static int held,stable;
 static uint64_t owner;
 static DWORD lastTick;
 // Use the game's mapped leveller action, including rebound keys and pads.
 int press=m&&input&&action(input,8)>.12f;
 int edge=press&&!held;held=press;
 DWORD now=GetTickCount(),gap=now-lastTick;lastTick=now;
 if(!m||!input||!scratch||!isfinite(dt)||dt<=0.f||dt>.2f){
  q52Countdown=0;return input;
 }
 uint64_t index=U64(ctx,0x3178);
 if(index!=owner||gap>500){q52Countdown=0;}
 owner=index;
 LONG sample=InterlockedCompareExchange(&q52pitchAge,0,0);
 int fresh=now-(DWORD)sample<250&&InterlockedCompareExchange(&q52pitchIndex,0,0)==(LONG)index;
 float angle=InterlockedCompareExchange(&q52pitch,0,0)*.000001f;
 float manual=fmaxf(action(input,CURL),action(input,DUMP));
 if(edge&&fresh){
  q52Countdown=q52Countdown?0:1+(int)(6.f/fmaxf(.005f,dt));
  stable=0;
 }
 if(!fresh||manual>.05f||!q52Countdown||!isfinite(angle)){
  q52Countdown=0;return input;
 }
 --q52Countdown;
 float cmd=clamp(angle*3.8f,-.83f,.83f);
 if(fabsf(angle)<.010f){cmd=0;stable++;}
 else stable=0;
 if(stable*dt>.32f){q52Countdown=0;return input;}

 if(!cmd)return input;
 const void *result=merge(input,scratch,0,cmd,0,0);
 return result?result:input;
}

/* Only the selected Q52 reaches this path. The signed fleet velocity is the
   integration state, in metres per second. Limit it even while coasting
   downhill or when an overspeed vehicle is restored from a save. */
static const unsigned char *q52_limit_speed(unsigned char *machine,const unsigned char *commands,
                                            unsigned char *scratch) {
    const float maximum=11.176f; /* 25 mph */
    float speed=F32(machine,0x5b4);
    if (!isfinite(speed)) return commands;
    if (fabsf(speed)>maximum) {
        speed=copysignf(maximum,speed);
        memcpy(machine+0x5b4,&speed,sizeof speed);
    }
    const float headroom=maximum-fabsf(speed);
    if (headroom>=.32f || !commands || !scratch) return commands;

    /* Roll off just the direction that would increase speed. Reverse drive,
       brakes, steering and the return-to-level valve remain independent. */
    const unsigned char drive=speed>0.f?15:16;
    const float demand=action(commands,drive);
    if (!(demand>0.f) || U64(commands,DIGITAL_HEIGHT) || U64(commands,ANALOG_HEIGHT))
        return commands;
    const unsigned char *held=(const unsigned char *)U64(commands,DIGITAL_ROOT);
    unsigned keys=held?U16(held,0x0a):0;
    if (keys>MAX_LEAF_KEYS) return commands;
    /* q52Return may already own the scratch copy. Reuse its analogue leaf. */
    if (commands!=scratch && !merge(commands,scratch,0,0,0,0)) return commands;
    unsigned char *axes=scratch+INPUT_BYTES;
    unsigned n=U16(axes,0x36);
    const float x=headroom/.32f;
    set_value(axes,&n,drive,demand*x*x*(3.f-2.f*x));
    *(uint16_t *)(axes+0x36)=(uint16_t)n;
    *(size_t *)(scratch+ANALOG_SIZE)=n;
    if (held) {
        unsigned char *copy=axes+0xa8;
        unsigned used=0;
        memcpy(copy,held,0x18);
        for (unsigned i=0;i<keys;i++)
            if (held[0x0c+i]!=drive) copy[0x0c+used++]=held[0x0c+i];
        *(uint16_t *)(copy+0x0a)=(uint16_t)used;
        *(uintptr_t *)(scratch+DIGITAL_ROOT)=used?(uintptr_t)copy:0;
        *(size_t *)(scratch+DIGITAL_SIZE)=used;
    }
    return scratch;
}

extern void q52controls(const unsigned char*,const unsigned char*,const unsigned char*,float);
extern void q52_audio_update(int,float,float,float,float,float,int,float);
static const unsigned char *vehicle_tick(const unsigned char *ctx,const unsigned char *input,
        unsigned char *scratch,float dt) {
    truck_tick(ctx,dt);
    const unsigned char *m=selected_kind(ctx,"-dunfell-q52",29);
    const unsigned char *commands=q52Return(ctx,m,input,scratch,dt);
    if (m) commands=q52_limit_speed((unsigned char *)m,commands,scratch);
    q52controls(ctx,m,commands,dt);
    q52_audio_update(m!=NULL,m?F32(m,0x594):0,m?F32(m,0x59c):0,
                     m?F32(m,0x5c8):0,m?F32(m,0x5d8):0,dt,
                     m && U8(ctx,0x31b3)==2,m?F32(m,0x3b0):0);
    return commands;
}
#endif

/* Keep a reserve of boom/bucket flow for grade and pitch correction. A
   pull starts slowly while the cutting edge is being brought to the saved
   plane, then follows the stick within the available cylinder travel. */
static float arm_for_grade(const struct DigRig *rig,float arm,float height_error,float b,float a,float slope,float root,
        float grade,float pitch,float boom_at_grade,int *limit) {
    float delta=copysignf(.075f,arm);
    float ahead=solve_boom(rig,grade,root,slope,b,a+delta,pitch);
    float pitch_now=pitch-a-boom_at_grade-slope;
    float pitch_ahead=pitch-(a+delta)-ahead-slope;
    float boom_change=fabsf(ahead-boom_at_grade)/fabsf(delta);
    float bucket_change=fabsf(pitch_ahead-pitch_now)/fabsf(delta);
    float cap=fminf(.44f,fminf(.22f/(.70f*boom_change+.01f),.56f/(.70f*bucket_change+.01f)));
    float recovery=clamp((.22f-height_error)/.15f,0,1)
        *clamp((height_error+.105f)/.07f,0,1);
    float room=1.0f;
    if (ahead<boom_at_grade) room=fminf(room,clamp((boom_at_grade-rig->boom_min)/.065f,0,1));
    if (ahead>boom_at_grade) room=fminf(room,clamp((rig->boom_max-boom_at_grade)/.065f,0,1));
    if (pitch_ahead<pitch_now) room=fminf(room,clamp((pitch_now-rig->bucket_min)/.085f,0,1));
    if (pitch_ahead>pitch_now) room=fminf(room,clamp((rig->bucket_max-pitch_now)/.085f,0,1));
    *limit|=room<.15f;
    /* When cutting above grade, allow a slow peel even if the pile
       prevents the boom from lining up before the material moves. */
    float crawl=height_error>0?.44f*clamp((height_error-.08f)/.14f,0,1):0;
    return copysignf(fminf(fabsf(arm),fmaxf(cap*recovery,crawl)*room),arm);
}

typedef float (*TerrainHeight)(const void *,float,float);
struct Survey {
    volatile LONG revision;
    unsigned fixture_set;
    float x,y,z,heading,swing,payload;
    float elevations[42];
};

/* Private yard replay. Sample the simulator's own terrain query. The
   survey has no write access to the terrain. Only the startup pose is set
   before the bench command in this dedicated test. */
static void survey_yard(const unsigned char *ctx,struct Control *s,const unsigned char *m) {
    if (s->ticks%5!=1 && s->ticks>7) return;
    struct Survey *survey=(struct Survey *)((unsigned char *)s+0x380);
    TerrainHeight ground=(TerrainHeight)((uintptr_t)GetModuleHandleW(NULL)+0x7a40c40);
    InterlockedIncrement(&survey->revision);
    survey->x=F32(m,0x594);
    survey->y=F32(m,0x598);
    survey->z=F32(m,0x59c);
    survey->heading=F32(m,0x5a0);
    survey->swing=F32(m,0x5dc);
    survey->payload=F32(m,0x5e8);
    for (int row=0;row<6;++row)
        for (int column=0;column<7;++column)
            survey->elevations[row*7+column]=ground(ctx+0x1958,-1.5f+.5f*column,6.0f+.5f*row);
    InterlockedIncrement(&survey->revision);
}

static const void *assisted_input(const unsigned char *ctx,const unsigned char *input,
        struct Control *s,unsigned char *scratch,unsigned test,float dt,const struct DigRig *rig,
        const char *machine_suffix,unsigned machine_kind) {
    const unsigned char *m=selected_machine(ctx,machine_suffix);
    if (!m || !input) {
        ec950_audio_off();
        s->enabled=s->was_bench=s->needs_recall=s->panel_recall=s->was_screen_button=s->grade_saved=0;
        if (!(test&TEST_ENABLED)) ec530_panel_hide();
        publish(s,rig,OFF);
        return input;
    }
    if (s->machine_kind!=machine_kind) {
        s->enabled=s->was_bench=s->needs_recall=s->panel_recall=s->was_screen_button=s->grade_saved=0;
        s->ticks=0;
        s->stick_rate=0;
        s->machine_kind=(uint16_t)machine_kind;
        ec530_panel_hide();
    }
    /* Keep both Volvo engines active while their vehicle is selected. */
    if (!(test&TEST_ENABLED)) {
        float demand=0;
        for (unsigned char key=BOOM_UP;key<=DUMP;++key)
            if (key!=RECALL_BUTTON && key!=PANEL_BUTTON)
                demand=fmaxf(demand,action(input,key));
        /* The drivetrain stores the two signed crawler speeds separately.
           A pivot turn moves both tracks with zero chassis translation. */
        const float left=F32(m,0x5c0),right=F32(m,0x5c4);
        const float speed=fmaxf(fabsf(left),fabsf(right));
        const float track=isfinite(speed) && speed>.018f?clamp(speed/1.5f,0,1):0;
        /* The active view is global. Mode 2 is the cab, 0/1 are exterior. */
        const int in_cab=U8(ctx,0x31b3)==2;
        if (machine_kind==30 || machine_kind==46) {
            void (*pilot)(uint64_t,float,float,float,float)=machine_kind==30 ? fw30_pilot : fw46_pilot;
            pilot(U64(ctx,0x3178),action(input,STICK_OUT)-action(input,STICK_IN),
                  action(input,9)-action(input,10),action(input,BOOM_DOWN)-action(input,BOOM_UP),
                  action(input,CURL)-action(input,DUMP));
            fw_valves(fmaxf(action(input,STICK_IN),action(input,STICK_OUT)),action(input,BOOM_DOWN));
        }
        ec950_audio_update(demand,fmaxf(action(input,9),action(input,10)),track,
                           fmaxf(action(input,CURL),action(input,DUMP)),machine_kind,in_cab);
    }
    struct Survey *survey=(struct Survey *)((unsigned char *)s+0x380);
    if ((test&8) && !survey->fixture_set) {
        survey->fixture_set=1;
        unsigned char *fixture=(unsigned char *)m;
        const float arm=-1.68f, pitch=-2.74f, swing=-1.570796327f;
        const float slope=-F32(m,0x5a8);
        const float fill=solve_boom(rig,0.0f,F32(m,0x598),slope,-.17f,arm,pitch);
        *(float *)(fixture+0x5c8)=fill;
        *(float *)(fixture+0x5d4)=arm;
        *(float *)(fixture+0x5d8)=pitch-fill-arm-slope;
        *(float *)(fixture+0x5dc)=swing;
        fixture[0x607]=0;
    }
    float b=F32(m,0x5c8), a=F32(m,0x5d4), k=F32(m,0x5d8), turn=F32(m,0x5dc);
    float slope=F32(m,0x5a4)*cosf(turn)+F32(m,0x5a8)*sinf(turn);
    float root=F32(m,0x598);
    if (!isfinite(b+a+k+slope+root) || fabsf(b+a+k+slope)>12 || fabsf(root)>20000) return input;
    float pitch=b+a+k+slope;
    float height=cutting_height(rig,root,slope,b,a,k);
    float step=isfinite(dt)?clamp(dt,.01f,.05f):.0333f;
    float velocity=s->ticks?clamp((a-s->previous_stick)/step,-1.5f,1.5f):0;
    s->stick_rate=.60f*s->stick_rate+.40f*velocity;
    s->previous_stick=a;
    ++s->ticks;
#ifdef EC530_MIRRORS
    if (machine_kind==530 && !(test&TEST_ENABLED)) ec530_mirror_sample(ctx,m,s->ticks);
#endif
    if (test&8) survey_yard(ctx,s,m);
    s->height=height; s->pitch=pitch; s->boom=b; s->stick=a; s->bucket=k;
    s->boom_target=b;
    s->boom_command=s->bucket_command=s->arm_command=0;
    int focus=!(test&TEST_ENABLED) && foreground();
    int ctrl=focus && (GetAsyncKeyState(VK_CONTROL)&0x8000);
    if (focus && !ec530_panel_visible()) ec530_panel_watch_keys(GetForegroundWindow());
    int bench=(test&TEST_BENCH)!=0 || (ctrl && (GetAsyncKeyState('T')&0x8000));
    int show_screen=!(test&TEST_ENABLED) && (action(input,PANEL_BUTTON)>.12f ||
        ec530_panel_take_hotkey() || (ctrl && (GetAsyncKeyState('M')&0x8000)));
    if (show_screen && !s->was_screen_button && !ec530_panel_visible() && focus)
        ec530_panel_toggle(GetForegroundWindow(),&s->screen,machine_kind==530?0:machine_kind);
    s->was_screen_button=show_screen;
    LONG panel_keys=ec530_panel_take_command();
    int recall=action(input,RECALL_BUTTON)>.12f || (test&TEST_RECALL_PAD)!=0
        || (focus && ((ctrl && (GetAsyncKeyState('R')&0x8000)) || dualsense_l3(s)));
    if ((bench && !s->was_bench) || (panel_keys&PANEL_SET_GRADE) || (panel_keys&PANEL_SWITCH_GRADE)) {
        s->enabled=(panel_keys&PANEL_SET_GRADE)?1:!s->enabled;
        if (s->enabled && (!(panel_keys&PANEL_SWITCH_GRADE) || !s->grade_saved)) {
            s->grade=height;
            s->saved_pitch=pitch;
            s->grade_saved=1;
            s->needs_recall=0;
        }
        s->panel_recall=0;
    }
    s->was_bench=bench;
    if ((panel_keys&PANEL_SAVE_ANGLE) && s->enabled) {
        s->saved_pitch=pitch;
        s->needs_recall=0;
    }
    if (panel_keys&PANEL_RECALL) s->panel_recall=s->enabled;
    recall|=s->panel_recall;
    if (ec530_panel_visible()) {
        publish(s,rig,s->enabled?(s->needs_recall?SAVED_ANGLE:READY):OFF);
        memcpy(scratch,input,INPUT_BYTES);
        memset(scratch+DIGITAL_ROOT,0,0x60);
        return scratch;
    }
    if (!s->enabled) { publish(s,rig,OFF); return input; }
    if (action(input,CURL)>.12f || action(input,DUMP)>.12f) {
        s->needs_recall=1;
        s->panel_recall=0;
        ++s->manual_ticks;
        publish(s,rig,MANUAL);
        return input;
    }
    for (unsigned char key=11;key<=19;++key) {
        if (action(input,key)>.12f) { publish(s,rig,STANDBY); return input; }
    }
    float arm=action(input,STICK_IN)-action(input,STICK_OUT);
    int moving=fabsf(arm)>.10f;
    int boom_manual=action(input,BOOM_UP)>.12f || action(input,BOOM_DOWN)>.12f;
    int run_grade=(moving || s->previous_status==GRADE || s->previous_status==LIMIT)
        && !boom_manual && !s->needs_recall && !recall;
    if (s->needs_recall && !recall) { publish(s,rig,SAVED_ANGLE); return input; }
    if (!recall && !run_grade) { publish(s,rig,boom_manual?MANUAL:READY); return input; }

    float requested_k=s->saved_pitch-a-b-slope;
    float target_k=clamp(requested_k,rig->bucket_min,rig->bucket_max);
    float e_k=target_k-k;
    float boom_command=0, bucket_command=0, feed_boom=0, applied_arm=arm;
    int limit=fabsf(requested_k-target_k)>pitch_tolerance;
    if (run_grade) {
        float desired_b=solve_boom(rig,s->grade,root,slope,b,a,s->saved_pitch);
        if (!isfinite(desired_b)) { publish(s,rig,STANDBY); return input; }
        s->boom_target=clamp(desired_b,rig->boom_min,rig->boom_max);
        if (moving) applied_arm=arm_for_grade(rig,arm,height-s->grade,b,a,slope,root,s->grade,s->saved_pitch,desired_b,&limit);
        float future_b=solve_boom(rig,s->grade,root,slope,s->boom_target,a+s->stick_rate*.12f,s->saved_pitch);
        feed_boom=(clamp(future_b,rig->boom_min,rig->boom_max)-s->boom_target)/.12f;
        float error_b=s->boom_target-b;
        limit|=fabsf(desired_b-s->boom_target)>.012f;
        if (moving || fabsf(height-s->grade)>height_tolerance)
            boom_command=clamp(15.0f*error_b+feed_boom/.29f,-.83f,.83f);
        if (fabsf(boom_command)<.06f) boom_command=0;
    }
    if (fabsf(e_k)>pitch_tolerance || moving)
        bucket_command=clamp(8.5f*e_k-(s->stick_rate+feed_boom)/.76f,-.86f,.86f);
    if (fabsf(bucket_command)<.065f) bucket_command=0;
    if (recall) {
        ++s->recall_ticks;
        if (!limit && fabsf(e_k)<.025f && !moving) s->needs_recall=s->panel_recall=0;
        publish(s,rig,limit?LIMIT:RECALL);
    } else {
        ++s->grade_ticks;
        publish(s,rig,limit?LIMIT:(moving || boom_command || bucket_command?GRADE:READY));
    }
    int govern_arm=run_grade && moving && fabsf(applied_arm-arm)>.0001f;
    if (boom_command==0 && bucket_command==0 && !govern_arm) return input;
    const void *assisted=merge(input,scratch,boom_command,bucket_command,govern_arm,applied_arm);
    if (!assisted) { publish(s,rig,STANDBY); return input; }
    s->arm_command=applied_arm;
    s->boom_command=boom_command;
    s->bucket_command=bucket_command;
    return assisted;
}

__declspec(dllexport) const void *ec530_input(const unsigned char *ctx,const unsigned char *input,
        struct Control *s,unsigned char *scratch,unsigned test,float dt) {
    if(!test) input=vehicle_tick(ctx,input,scratch,dt);
    return assisted_input(ctx,input,s,scratch,test,dt,&released_rig,ec530_suffix,530);
}

__declspec(dllexport) const void *ec530_input_with_rig(const unsigned char *ctx,const unsigned char *input,
        struct Control *s,unsigned char *scratch,unsigned test,float dt,const struct DigRig *rig) {
    if(!test) input=vehicle_tick(ctx,input,scratch,dt);
    return assisted_input(ctx,input,s,scratch,test,dt,rig && rig->version==1?rig:&released_rig,
                          ec530_suffix,530);
}


#ifdef EC530_MIRRORS
__declspec(dllexport) const void *ec530_input_with_cameras(const unsigned char *ctx,const unsigned char *input,
        struct Control *s,unsigned char *scratch,unsigned test,float dt,const struct DigRig *rig,
        const struct CameraConfig *cameras) {
    if(!test) input=vehicle_tick(ctx,input,scratch,dt);
    /* CameraConfig + DigRig is a packed table in the runtime, in the
       fixed order X96, FW30X, FW46X. Resolve by numbered spawn, never
       by the common EX-76 simulator kind. */
    struct CameraSlot { struct CameraConfig camera; struct DigRig rig; };
    _Static_assert(sizeof(struct CameraSlot)==104,"Unexpected camera stride");
    const struct CameraSlot *slots=(const struct CameraSlot *)cameras;
    const char *suffixes[]={ec950_suffix,"-fellward-f30x","-fellward-f46x"};
    const unsigned models[]={950,30,46};
    for(unsigned i=0; i<3; ++i) {
        const unsigned char *machine=selected_machine(ctx,suffixes[i]);
        if (!machine) continue;
        if (slots[i].rig.version!=1) break;
        if (!(test&TEST_ENABLED)) {
            fw_select(models[i]);
            ec950_camera_sample(ctx,machine,&slots[i].camera.ec950_rear);
        }
        return assisted_input(ctx,input,s,scratch,test,dt,&slots[i].rig,suffixes[i],models[i]);
    }
    if (!(test&TEST_ENABLED)) fw_select(0);
    if (!cameras->ec530_enabled) {
        if (!(test&TEST_ENABLED)) ec530_panel_hide();
        s->machine_kind=0;
        s->enabled=s->grade_saved=0;
        ec950_audio_off();
        return input;
    }
    return assisted_input(ctx,input,s,scratch,test,dt,rig && rig->version==1?rig:&released_rig,
                          ec530_suffix,530);
}
#endif
