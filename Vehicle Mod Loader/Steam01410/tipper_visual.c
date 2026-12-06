
#include "steam_01410_cargo_layout.h"

#include <stdint.h>
#include <string.h>
#include <xmmintrin.h>

int _fltused=0;

typedef struct {
    float q[4];
    float xyz[3];
} TipperPose;

typedef struct {
    float phase;
    uint32_t reserved;
    const unsigned char *trailer;
} TipperPhase;

static uint64_t read_u64(const unsigned char *p) {
    uint64_t result;
    memcpy(&result,p,sizeof result);
    return result;
}

static int matches(const char *text,const char *expected,unsigned length) {
    for (unsigned index=0;index<length;++index)
        if (text[index]!=expected[index]) return 0;
    return 1;
}

static int valid_phase(float phase) {
    return phase>=0 && phase<=1;
}

static int uk_identity(const unsigned char *record) {
    static const char prefix[]="runtime-aggregate-tipper-";
    if (!record || record[0x230]!=1) return 0;
    const uint64_t size=read_u64(record+0x50);
    const char *id=(const char *)(uintptr_t)read_u64(record+0x48);
    const unsigned prefix_size=sizeof prefix-1;
    if (!id || size<=prefix_size || size>prefix_size+20 || !matches(id,prefix,prefix_size))
        return 0;
    for (unsigned index=prefix_size;index<size;++index)
        if (id[index]<'0' || id[index]>'9') return 0;
    return 1;
}

static float bounded(float value,float maximum) {
    return value<0?0:value>maximum?maximum:value;
}

static void angle(float value,float *sine,float *cosine) {
    const float square=value*value;
    *sine=value*(1+square*(-.1666666667f+square*(.0083333333f-square*(.0001984127f-square*.0000027557319f))));
    *cosine=1+square*(-.5f+square*(.0416666667f-square*(.0013888889f-square*.0000248015873f)));
}

static float square_root(float value) {
    return _mm_cvtss_f32(_mm_sqrt_ss(_mm_set_ss(value)));
}

static void rotate_x(TipperPose *pose,float radians) {
    float s,c;
    angle(radians*.5f,&s,&c);
    const float x=pose->q[0],y=pose->q[1],z=pose->q[2],w=pose->q[3];
    pose->q[0]=c*x+s*w;
    pose->q[1]=c*y-s*z;
    pose->q[2]=c*z+s*y;
    pose->q[3]=c*w-s*x;
}

static void ram_pose(TipperPose *pose,unsigned stage,float s,float c) {
    static const float stage_start[]={
        .76845485f,.77970481f,.78595483f,.79220486f,.79845482f,.80470484f,.81095481f
    };
    const float stage_stroke=1.28787736f;
    const float lower_y=1.3f,lower_z=5.978f;
    const float dy=1.358f+c*1.442f+s*9.8f-lower_y;
    const float dz=-3.352f+c*9.8f-s*1.442f-lower_z;
    const float length=square_root(dy*dy+dz*dz);
    const float axis=length+dy;
    const float divisor=square_root(2*length*axis);
    const float travel=bounded(length-1.57190967f-stage*stage_stroke,stage_stroke);
    const float distance=(stage_start[stage]+travel)/length;
    pose->q[0]=dz/divisor;
    pose->q[1]=pose->q[2]=0;
    pose->q[3]=axis/divisor;
    pose->xyz[0]=0;
    pose->xyz[1]=lower_y+dy*distance;
    pose->xyz[2]=lower_z+dz*distance;
}

__declspec(dllexport) int TipperVisualNode(const unsigned char *record,
        const char *name,uint64_t name_length,const TipperPose *bind,
        const TipperPhase *private_phase,TipperPose *output) {
    static const char node_prefix[]="Platform_Trailer_Ramp_";
    if (name_length!=sizeof node_prefix || !name || !bind || !output
            || !matches(name,node_prefix,sizeof node_prefix-1) || !uk_identity(record))
        return 0;
    const char node=name[name_length-1];
    if (node!='L' && node!='R' && (node<'0' || node>'6')) return 0;

    float phase;
    memcpy(&phase,record+GW_TRAILER_BED_PHASE,sizeof phase);
    if (private_phase && private_phase->trailer==record && valid_phase(private_phase->phase))
        phase=private_phase->phase;
    if (!valid_phase(phase)) phase=1;

    memcpy(output,bind,sizeof *output);
    const float travel=1-phase,bed_angle=travel*.8552113335f;
    if (node=='L') {
        rotate_x(output,-bed_angle);
        return 1;
    }

    float s,c;
    angle(bed_angle,&s,&c);
    if (node=='R') {
        const float dy=2.042f,dz=-.032f;
        output->xyz[1]+=(c-1)*dy+s*dz;
        output->xyz[2]+=(c-1)*dz-s*dy;
        const float release=read_u64(record)==1?bounded((travel-.12f)/.35f,1):0;
        const float opening=release*release*(3-2*release);
        rotate_x(output,-bed_angle+opening*(bed_angle+travel*.1570796327f));
        return 1;
    }
    ram_pose(output,(unsigned)(node-'0'),s,c);
    return 1;
}
