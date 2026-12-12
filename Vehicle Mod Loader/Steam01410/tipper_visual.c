
#include "steam_01410_cargo_layout.h"

#include <stdint.h>
#include <string.h>
#include <xmmintrin.h>
#include "tipper_rig.h"
#include "uk_soil_identity.h"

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

static void lift_bed(TipperPose *pose,float radians) {
    float s,c;
    angle(radians*.5f,&s,&c);
    const float x=pose->q[0],y=pose->q[1],z=pose->q[2],w=pose->q[3];
    /* The tub's front is along its local -Z. Rotate around its own hinge
       axis so the lift matches the trailer-space ram and cargo transforms. */
    pose->q[0]=c*x+s*w;
    pose->q[1]=c*y+s*z;
    pose->q[2]=c*z-s*y;
    pose->q[3]=c*w-s*x;
}

static void ram_pose(TipperPose *pose,unsigned stage,float s,float c) {
    const float stage_stroke=TipperRig.stage_stroke;
    const float lower_y=TipperRig.lower_y,lower_z=TipperRig.lower_z;
    const float dy=TipperRig.hinge_y+c*TipperRig.upper_y+s*TipperRig.upper_z-lower_y;
    const float dz=TipperRig.hinge_z+c*TipperRig.upper_z-s*TipperRig.upper_y-lower_z;
    const float length=square_root(dy*dy+dz*dz);
    const float axis=length+dy;
    const float divisor=square_root(2*length*axis);
    /* Each inner section inherits the extension of every outer section.
       Stage zero stays anchored to the chassis. */
    const float travel=bounded(length-TipperRig.hoist_rest,stage*stage_stroke);
    const float distance=(TipperRig.stage_start[stage]+travel)/length;
    pose->q[0]=dz/divisor;
    pose->q[1]=pose->q[2]=0;
    pose->q[3]=axis/divisor;
    pose->xyz[0]=0;
    pose->xyz[1]=lower_y+dy*distance;
    pose->xyz[2]=lower_z+dz*distance;
}

__declspec(dllexport) int TipperVisualNode(const unsigned char *record,
        const char *name,uint64_t name_length,const TipperPose *bind,
        TipperPhase *private_phase,TipperPose *output) {
    static const char node_prefix[]="Platform_Trailer_Ramp_";
    if (name_length!=sizeof node_prefix || !name || !bind || !output
            || !matches(name,node_prefix,sizeof node_prefix-1) || !uk_identity(record))
        return 0;
    const char node=name[name_length-1];
    if (node=='7') {
        if (!private_phase) return 0;
        unsigned char *bed=(unsigned char *)private_phase+0x80;
        if (!read_u64(bed+248)) return 0;
        const SoilKey key=uk_soil_key(record);
        for (unsigned i=0;i<sizeof key.pairs;++i)
            if (key.pairs[i]!=bed[236+i]) return 0;
        uint16_t draws;
        memcpy(&draws,bed+246,2);
        ++draws;
        memcpy(bed+246,&draws,2);
        memcpy(output->xyz,bed+208,sizeof output->xyz);
        memcpy(output->q,bed+220,sizeof output->q);
        return 1;
    }
    if (node!='L' && node!='R' && (node<'0' || node>'6')) return 0;

    float phase;
    memcpy(&phase,record+GW_TRAILER_BED_PHASE,sizeof phase);
    if (private_phase && private_phase->trailer==record && valid_phase(private_phase->phase))
        phase=private_phase->phase;
    if (!valid_phase(phase)) phase=1;

    memcpy(output,bind,sizeof *output);
    const float travel=1-phase,bed_angle=travel*TipperRig.max_angle;
    if (node=='L') {
        lift_bed(output,bed_angle);
        return 1;
    }

    float s,c;
    angle(bed_angle,&s,&c);
    if (node=='R') {
        const float dy=TipperRig.tailgate_y,dz=TipperRig.tailgate_z;
        output->xyz[1]+=(c-1)*dy+s*dz;
        output->xyz[2]+=(c-1)*dz-s*dy;
        const float release=read_u64(record)==1?bounded((travel-.12f)/.35f,1):0;
        const float opening=release*release*(3-2*release);
        rotate_x(output,-bed_angle+opening*(bed_angle+travel*TipperRig.tailgate_travel));
        return 1;
    }
    ram_pose(output,(unsigned)(node-'0'),s,c);
    return 1;
}
