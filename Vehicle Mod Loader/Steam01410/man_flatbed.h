#pragma once

typedef struct { float centre[3], half[3], q[4]; } FlatbedBox;
typedef struct { uint64_t capacity; unsigned char *data; uint64_t length; } FlatbedBoxes;

static int flatbed_identity(const unsigned char *body) {
    static const char legacy[]="runtime-low-loader-1";
    return body && body[0x230]==0 &&
        (identity(body,0x48,legacy,sizeof legacy-1) ||
         man_cargo_style((const unsigned char *)(uintptr_t)read64(body+0x48),read64(body+0x50)));
}

/* A seated or lifting body is part of the carrier. Registering those same
 * shapes as a second trailer makes the chassis climb its own load. Keep
 * independent contacts for loose decks and drawbar cargo only. */
static int man_carried_body(const unsigned char *body) {
    return body && body[0x230]==0 && read64(body)==1 && body[0x232]>=2 && body[0x232]<=5 &&
        (flatbed_identity(body) || identity(body,0x48,body_id,sizeof body_id-1) ||
         man_numbered_id((const unsigned char *)(uintptr_t)read64(body+0x48),
                         read64(body+0x50),body_prefix,sizeof body_prefix-1));
}

#include "man_cargo_pose.h"

static void flatbed_ramp_pose(const unsigned char *body,DrawPose *pose) {
    /* Released bodies provide a loading ramp. Coupling folds it for transfer. */
    const float pitch=read64(body)==0 ? -.318f : 1.570796327f;
    angle(pitch*.5f,&pose->q[0],&pose->q[3]);
    pose->q[1]=pose->q[2]=0;
    pose->xyz[0]=0;
    pose->xyz[1]=.532f;
    pose->xyz[2]=-.82f;
}

/* The native trailer keeps its hitch datum behind the MAN. Transform the
 * parked deck, ramp and contact boxes from their shared axle onto the track. */
static int flatbed_transfer(const unsigned char *body,const TransferPose *track,DrawPose *out) {
    if (!track || read64(body)!=1 || body[0x232]<2 || body[0x232]>5) return 0;
    float phase;
    memcpy(&phase,body+0x1e4,sizeof phase);
    if (!(phase>=0 && phase<=1)) return 0;
    if (body[0x232]==2) phase=0;
    const TransferPose *sample=track+(unsigned)(phase*1024+.5f);
    man_deck_pose(sample->q,sample->xyz,out->q,out->xyz);
    return 1;
}

static void flatbed_move(const DrawPose *pose,float *xyz,float *q) {
    float rotated[3],rotation[4];
    flatbed_rotate(pose->q,xyz,rotated);
    flatbed_multiply(pose->q,q,rotation);
    for (unsigned i=0;i<3;++i) xyz[i]=pose->xyz[i]+rotated[i];
    memcpy(q,rotation,sizeof rotation);
}

static unsigned flatbed_geometry(const unsigned char *body,FlatbedBox boxes[12],const TransferPose *track,uint64_t limit) {
    const FlatbedBox fixed[5]={
        {{0,.408f,1.701f},{1.231f,.034f,2.471f},{.019115714f,0,0,.999817312f}},
        {{0,1.132f,4.320f},{1.155f,.399f,.224f},{0,0,0,1}},
        {{0,.225f,-.889f},{1.203f,.316f,.121f},{0,0,0,1}},
        {{-.85f,.16f,1.72f},{.075f,.13f,2.42f},{.019115714f,0,0,.999817312f}},
        {{.85f,.16f,1.72f},{.075f,.13f,2.42f},{.019115714f,0,0,.999817312f}}
    };
    memcpy(boxes,fixed,sizeof fixed);
    DrawPose ramp;
    flatbed_ramp_pose(body,&ramp);
    const float centre[3]={0,-.035f,-.85f};
    flatbed_rotate(ramp.q,centre,boxes[5].centre);
    for (unsigned i=0;i<3;++i) boxes[5].centre[i]+=ramp.xyz[i];
    boxes[5].half[0]=1.231f;
    boxes[5].half[1]=.035f;
    boxes[5].half[2]=.85f;
    memcpy(boxes[5].q,ramp.q,sizeof ramp.q);
    const int style=man_cargo_style((const unsigned char *)(uintptr_t)read64(body+0x48),read64(body+0x50));
    unsigned count=6;
    if (style>=MAN_DROPSIDE) {
        /* Reuse the runner slots. Keep the centre open for secured loads. */
        const float top=style==MAN_CAGE ? 1.52f : style==MAN_BOLSTER ? 1.69f : .58f;
        const float deck[4]={.019115714f,0,0,.999817312f};
        const float stations[4]={-.5f,1.f,2.5f,3.99f};
        const unsigned pairs=style==MAN_BOLSTER && limit>=12 ? 4 : 1;
        for (unsigned j=0;j<pairs;++j) for (unsigned k=0;k<2;++k) {
            FlatbedBox *rail=boxes+(j ? count++ : 3+k);
            const float side=style==MAN_BOLSTER ? 1.167f : 1.183f;
            const float at[3]={k ? side : -side,top*.5f,pairs==4 ? stations[j] : 1.72f};
            flatbed_rotate(deck,at,rail->centre);
            rail->centre[1]+=.50709f;
            rail->half[0]=style==MAN_BOLSTER ? .053f : .045f;
            rail->half[1]=top*.5f;
            rail->half[2]=pairs==4 ? .055f : 2.44f;
            memcpy(rail->q,deck,sizeof deck);
        }
    }
    DrawPose pose;
    if (flatbed_transfer(body,track,&pose))
        for (unsigned i=0;i<count;++i) flatbed_move(&pose,boxes[i].centre,boxes[i].q);
    return count;
}

__declspec(dllexport) int ManFlatbedSolids(const unsigned char *body,FlatbedBoxes *output,const TransferPose *track) {
    if (output && man_carried_body(body)) {
        output->length=0;
        return 1;
    }
    if (!flatbed_identity(body) || !output || !output->data ||
            output->capacity<output->length || output->length<6) return 0;
    FlatbedBox boxes[12];
    float body_q[4],body_xyz[3];
    memcpy(body_q,body+0x178,sizeof body_q);
    memcpy(body_xyz,body+0x188,sizeof body_xyz);
    for (unsigned i=0;i<4;++i) if (!(body_q[i]>=-1 && body_q[i]<=1)) return 0;
    const unsigned count=flatbed_geometry(body,boxes,track,output->length);
    for (unsigned i=0;i<count;++i) {
        unsigned char *record=output->data+i*0x3c;
        float centre[3],rotation[4];
        flatbed_rotate(body_q,boxes[i].centre,centre);
        for (unsigned j=0;j<3;++j) centre[j]+=body_xyz[j];
        flatbed_multiply(body_q,boxes[i].q,rotation);
        memcpy(record+0x10,centre,sizeof centre);
        memcpy(record+0x1c,rotation,sizeof rotation);
        memcpy(record+0x2c,boxes[i].half,sizeof boxes[i].half);
    }
    output->length=count;
    return 1;
}

__declspec(dllexport) int ManFlatbedSurface(const unsigned char *body,
        float x,float z,float *height,const TransferPose *track) {
    if (man_carried_body(body)) return 0;
    if (!flatbed_identity(body)) return -1;
    FlatbedBox boxes[12];
    float body_q[4],body_xyz[3];
    memcpy(body_q,body+0x178,sizeof body_q);
    memcpy(body_xyz,body+0x188,sizeof body_xyz);
    const unsigned count=flatbed_geometry(body,boxes,track,12);
    int found=0;
    for (unsigned i=0;i<count;++i) {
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
