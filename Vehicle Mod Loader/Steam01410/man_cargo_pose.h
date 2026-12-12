#pragma once
/* A single transformation for geometry, contacts and restrained cargo. */
static void flatbed_rotate(const float q[4],const float v[3],float result[3]) {
    const float tx=2*(q[1]*v[2]-q[2]*v[1]);
    const float ty=2*(q[2]*v[0]-q[0]*v[2]);
    const float tz=2*(q[0]*v[1]-q[1]*v[0]);
    result[0]=v[0]+q[3]*tx+q[1]*tz-q[2]*ty;
    result[1]=v[1]+q[3]*ty+q[2]*tx-q[0]*tz;
    result[2]=v[2]+q[3]*tz+q[0]*ty-q[1]*tx;
}

static void flatbed_multiply(const float a[4],const float b[4],float out[4]) {
    out[0]=a[3]*b[0]+a[0]*b[3]+a[1]*b[2]-a[2]*b[1];
    out[1]=a[3]*b[1]-a[0]*b[2]+a[1]*b[3]+a[2]*b[0];
    out[2]=a[3]*b[2]+a[0]*b[1]-a[1]*b[0]+a[2]*b[3];
    out[3]=a[3]*b[3]-a[0]*b[0]-a[1]*b[1]-a[2]*b[2];
}

static void man_deck_pose(const float *rotation,const float *translation,float q[4],float xyz[3]) {
    const float bind_inverse[4]={-.019115714f,0,0,.999817312f};
    const float axle[3]={0,.08911515f,-.83f};
    float rotated[3];
    flatbed_multiply(rotation,bind_inverse,q);
    flatbed_rotate(q,axle,rotated);
    for (unsigned i=0;i<3;++i) xyz[i]=translation[i]-rotated[i];
}
