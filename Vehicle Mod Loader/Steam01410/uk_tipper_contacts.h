#pragma once

#include "tipper_rig.h"

/* The fixed legs are at trailer Z=2.418 m. Beyond their pads the frame
   steps up to the kingpin at 5.278 m, leaving room for the tractor tandem. */
#define UK_LEG_FRONT 2.65f

static int uk_tipper_identity(const unsigned char *body) {
    static const char prefix[]="runtime-aggregate-tipper-";
    return body && body[0x230]==1 &&
        man_numbered_id((const unsigned char *)(uintptr_t)read64(body+0x48),
                        read64(body+0x50),prefix,sizeof prefix-1);
}

static void uk_tipper_geometry(const unsigned char *body,FlatbedBox boxes[6]) {
    float phase;
    memcpy(&phase,body+GW_TRAILER_BED_PHASE,sizeof phase);
    if (!(phase>=0 && phase<=1)) phase=1;
    const float pitch=(1-phase)*TipperRig.max_angle;
    float sine,cosine,half_sine,half_cosine;
    angle(pitch,&sine,&cosine);
    angle(pitch*.5f,&half_sine,&half_cosine);
    for (unsigned i=0;i<5;++i) {
        const TipperRigBox *source=&TipperRig.bed[i];
        const float y=source->centre.y-TipperRig.hinge_y;
        const float z=source->centre.z-TipperRig.hinge_z;
        boxes[i].centre[0]=source->centre.x;
        boxes[i].centre[1]=TipperRig.hinge_y+cosine*y+sine*z;
        boxes[i].centre[2]=TipperRig.hinge_z-sine*y+cosine*z;
        boxes[i].half[0]=source->half.x;
        boxes[i].half[1]=source->half.y;
        boxes[i].half[2]=source->half.z;
        boxes[i].q[0]=-half_sine;
        boxes[i].q[1]=boxes[i].q[2]=0;
        boxes[i].q[3]=half_cosine;
    }
    const TipperRigBox *frame=&TipperRig.chassis[0];
    memcpy(boxes[5].centre,&frame->centre,sizeof boxes[5].centre);
    memcpy(boxes[5].half,&frame->half,sizeof boxes[5].half);
    /* Do not extend the lower full-depth rail through the fifth wheel.
       Keep the overhead bed, bulkhead and sides as solid collision boxes. */
    const float rear=frame->centre.z-frame->half.z;
    if (rear<UK_LEG_FRONT && frame->centre.z+frame->half.z>UK_LEG_FRONT) {
        boxes[5].centre[2]=(rear+UK_LEG_FRONT)*.5f;
        boxes[5].half[2]=(UK_LEG_FRONT-rear)*.5f;
    }
    boxes[5].q[0]=boxes[5].q[1]=boxes[5].q[2]=0;
    boxes[5].q[3]=1;
}

__declspec(dllexport) int UkTipperSolids(const unsigned char *body,FlatbedBoxes *output) {
    if (!uk_tipper_identity(body) || !output || !output->data ||
            output->capacity<6 || output->length<6) return 0;
    FlatbedBox boxes[6];
    float body_q[4],body_xyz[3];
    memcpy(body_q,body+0x178,sizeof body_q);
    memcpy(body_xyz,body+0x188,sizeof body_xyz);
    for (unsigned i=0;i<4;++i) if (!(body_q[i]>=-1 && body_q[i]<=1)) return 0;
    uk_tipper_geometry(body,boxes);
    for (unsigned i=0;i<6;++i) {
        unsigned char *record=output->data+i*0x3c;
        float centre[3],rotation[4];
        flatbed_rotate(body_q,boxes[i].centre,centre);
        for (unsigned j=0;j<3;++j) centre[j]+=body_xyz[j];
        flatbed_multiply(body_q,boxes[i].q,rotation);
        memcpy(record+0x10,centre,sizeof centre);
        memcpy(record+0x1c,rotation,sizeof rotation);
        memcpy(record+0x2c,boxes[i].half,sizeof boxes[i].half);
    }
    output->length=6;
    return 1;
}

__declspec(dllexport) int UkTipperSurface(const unsigned char *body,
        float x,float z,float *height) {
    if (!uk_tipper_identity(body)) return -1;
    FlatbedBox boxes[6];
    float body_q[4],body_xyz[3];
    memcpy(body_q,body+0x178,sizeof body_q);
    memcpy(body_xyz,body+0x188,sizeof body_xyz);
    /* The native driveable-surface query only supplies X/Z. Reporting the
       top of the tub above the approach path lifts reversing tyres onto
       the floor (or the side wall). Project onto the trailer's forward
       axis so turning and coupled trailers retain the same clearance. */
    const float forward[3]={0,0,1};
    float axis[3];
    flatbed_rotate(body_q,forward,axis);
    if ((x-body_xyz[0])*axis[0]+(z-body_xyz[2])*axis[2]>UK_LEG_FRONT)
        return 0;
    uk_tipper_geometry(body,boxes);
    int found=0;
    for (unsigned i=0;i<6;++i) {
        float centre[3],q[4],normal[3],surface[3];
        const float up[3]={0,1,0};
        flatbed_rotate(body_q,boxes[i].centre,centre);
        for (unsigned j=0;j<3;++j) centre[j]+=body_xyz[j];
        flatbed_multiply(body_q,boxes[i].q,q);
        flatbed_rotate(q,up,normal);
        if (!(normal[1]>.05f)) continue;
        for (unsigned j=0;j<3;++j) surface[j]=centre[j]+normal[j]*boxes[i].half[1];
        const float y=surface[1]-(normal[0]*(x-surface[0])+normal[2]*(z-surface[2]))/normal[1];
        const float delta[3]={x-centre[0],y-centre[1],z-centre[2]};
        const float inverse[4]={-q[0],-q[1],-q[2],q[3]};
        float local[3];
        flatbed_rotate(inverse,delta,local);
        if (!(local[0]>=-boxes[i].half[0]-.002f && local[0]<=boxes[i].half[0]+.002f &&
              local[2]>=-boxes[i].half[2]-.002f && local[2]<=boxes[i].half[2]+.002f)) continue;
        if (!found || y>*height) *height=y;
        found=1;
    }
    return found;
}
