
#include "steam_01410_cargo_layout.h"
#include "man_equipment_identity.h"
#include <stdint.h>
#include <string.h>
#include <xmmintrin.h>

int _fltused=0;
typedef struct { float q[4],xyz[3]; } DrawPose;
typedef struct { float q[4],xyz[3],padding; } TransferPose;
static const char body_id[]="runtime-low-loader-0",truck_id[]="runtime-spawn-0-man8";
static const char body_prefix[]="runtime-man-hooklift-tipper-";
static const float axle_y=.9115999341f,axle_z=6.009101868f;
static const float hinge_y=.17f,hinge_z=.10f;

static uint64_t read64(const unsigned char *p) {
    uint64_t result;
    memcpy(&result,p,sizeof result);
    return result;
}
static int same(const char *a,const char *b,unsigned size) {
    if (!a) return 0;
    for (unsigned i=0;i<size;++i) if (a[i]!=b[i]) return 0;
    return 1;
}
static int identity(const unsigned char *p,unsigned offset,const char *value,unsigned length) {
    return read64(p+offset+8)==length
        && same((const char *)(uintptr_t)read64(p+offset),value,length);
}
static void angle(float value,float *sine,float *cosine) {
    const float square=value*value;
    *sine=value*(1+square*(-.1666666667f+square*(.0083333333f-square*(.0001984127f-square*.0000027557319f))));
    *cosine=1+square*(-.5f+square*(.0416666667f-square*(.0013888889f-square*.0000248015873f)));
}
static float root(float value) {
    return _mm_cvtss_f32(_mm_sqrt_ss(_mm_set_ss(value)));
}

#include "man_flatbed.h"
#include "uk_tipper_contacts.h"

static void move_with_skid(DrawPose *out,const TransferPose *rest,const TransferPose *pose) {
    const float half_sine=pose->q[0],half_cosine=pose->q[3];
    const float pitch_sine=2*half_sine*half_cosine;
    const float pitch_cosine=1-2*half_sine*half_sine;
    const float y=out->xyz[1]-axle_y,z=out->xyz[2]-axle_z;
    out->xyz[0]+=pose->xyz[0]-rest->xyz[0];
    out->xyz[1]=axle_y+pose->xyz[1]-rest->xyz[1]+pitch_cosine*y-pitch_sine*z;
    out->xyz[2]=axle_z+pose->xyz[2]-rest->xyz[2]+pitch_sine*y+pitch_cosine*z;
    const float s=out->q[0],c=out->q[3];
    out->q[0]=half_sine*c+half_cosine*s;
    out->q[3]=half_cosine*c-half_sine*s;
}

__declspec(dllexport) int ManTipperDraw(const unsigned char *body,const char *node,
        uint64_t length,const unsigned char *world,DrawPose *out,const TransferPose *transfer) {
    static const char prefix[]="Lowboy_Trailer_ArmAnim";
    static const char ramp_name[]="Lowboy_Trailer_Ramp";
    static const char root_name[]="Lowboy_Trailer";
    if (out && flatbed_identity(body)) {
        if (length==sizeof root_name-1 && same(node,root_name,sizeof root_name-1))
            return flatbed_transfer(body,transfer,out);
        if (length==sizeof ramp_name-1 && same(node,ramp_name,sizeof ramp_name-1)) {
            DrawPose pose;
            flatbed_ramp_pose(body,out);
            if (flatbed_transfer(body,transfer,&pose)) flatbed_move(&pose,out->xyz,out->q);
            return 1;
        }
    }
    const int root_node=length==sizeof root_name-1 && same(node,root_name,sizeof root_name-1);
    if (!body || !world || !out || (!root_node && (length!=sizeof prefix+1 || !same(node,prefix,sizeof prefix-1)))
            || body[0x230]!=0 || body[0x232]<2 || body[0x232]>5 || read64(body)!=1
            || !(identity(body,0x48,body_id,sizeof body_id-1)
                 || man_numbered_id((const unsigned char *)(uintptr_t)read64(body+0x48),
                                    read64(body+0x50),body_prefix,sizeof body_prefix-1))) return 0;
    const unsigned first=root_node ? 1 : (unsigned char)node[length-2]-'0';
    const unsigned last=root_node ? 0 : (unsigned char)node[length-1]-'0';
    if (first>2 || last>9) return 0;
    const unsigned role=10*first+last;
    if (role<10 || role>21) return 0;
    const uint64_t owner=read64(body+8),count=read64(world+GW_WORLD_FLEET_COUNT);
    const unsigned char *fleet=(const void *)(uintptr_t)read64(world+GW_WORLD_FLEET);
    if (!fleet || count>512 || owner>=count) return 0;
    const unsigned char *truck=fleet+owner*0x620;
    if (truck[0x616]!=9 || (read64(truck)>>63)!=0
            || !identity(truck,8,truck_id,sizeof truck_id-1)) return 0;
    /* Slot 10 is baked into the tub root. Its roller frame must follow
     * the same travel as the loose hydraulic and tailgate nodes. */
    if (root_node && transfer) return flatbed_transfer(body,transfer,out);
    const TransferPose *lift=0;
    float phase=0;
    if (body[0x232]==2) {
        if (role==10) return 0;
        memcpy(&phase,truck+0x5e4,sizeof phase);
    } else {
        float height;
        memcpy(&height,body+0x1e4,sizeof height);
        if (!transfer || !(height>=0 && height<=1)) return 0;
        lift=transfer+(unsigned)(height*1024+.5f);
    }
    if (!(phase>=0 && phase<=1)) phase=0;
    const float pitch=phase*.837758041f; /* 48 degrees is the authored motion limit. */
    float s,c;
    angle(pitch,&s,&c);
    out->xyz[0]=0;
    out->q[1]=out->q[2]=0;
    if (role<=12 || role==21) {
        float local_y=role==10 ? 0 : hinge_y,local_z=role==10 ? 0 : hinge_z;
        if (role==21) {
            float volume;
            memcpy(&volume,(const unsigned char*)out+sizeof *out,sizeof volume);
            if (!(volume>.01f && volume<=11.52f)) return 0;
            const float height=.34f+.090f*volume;
            local_y+=c*height;
            local_z-=s*height;
        }
        if (role==12) {
            local_y+=c*1.42f-s*.075f;
            local_z-=s*1.42f+c*.075f;
        }
        out->xyz[1]=axle_y+local_y;
        out->xyz[2]=axle_z+local_z;
        /* The top-hinged tailgate hangs upright as the tub tips. */
        angle(role==12 ? 0 : -pitch*.5f,&out->q[0],&out->q[3]);
        if (lift) move_with_skid(out,transfer,lift);
        return 1;
    }
    const float bottom_y=.105f,bottom_z=2.52f;
    const float dy=hinge_y+c*.103f+s*3.7f-bottom_y;
    const float dz=hinge_z-s*.103f+c*3.7f-bottom_z;
    const float span=root(dy*dy+dz*dz);
    const unsigned stage=(role-13)%4;
    const float extension=stage*(span-1.1f)/(3*span);
    out->xyz[0]=role<17?.79f:-.79f;
    out->xyz[1]=axle_y+bottom_y+dy*extension;
    out->xyz[2]=axle_z+bottom_z+dz*extension;
    out->q[3]=root(.5f+.5f*dz/span);
    out->q[0]=-dy/(2*span*out->q[3]);
    if (lift) move_with_skid(out,transfer,lift);
    return 1;
}
