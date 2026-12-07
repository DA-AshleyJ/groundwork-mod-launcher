#ifndef GROUNDWORK_STEAM_01410_TIPPER_RIG_H
#define GROUNDWORK_STEAM_01410_TIPPER_RIG_H

#include <stdint.h>

typedef struct { float x,y,z; } TipperRigVec;
typedef struct { TipperRigVec centre,half; } TipperRigBox;
typedef struct {
    uint32_t version;
    float hinge_y,hinge_z,max_angle;
    float cargo_left,cargo_right,cargo_rear,cargo_front;
    float cargo_floor,cargo_top,discharge_lip,discharge_drop;
    float stage_start[7],stage_stroke,hoist_rest;
    float lower_y,lower_z,upper_y,upper_z;
    float tailgate_y,tailgate_z,tailgate_travel;
    TipperRigBox bed[5],chassis[8];
} TipperRigData;

_Static_assert(sizeof(TipperRigData)==4+105*4,"Unexpected UK Tipper rig layout");

/* Launcher copies the package rig over this data before it binds the DLL.
   These initial values preserve the behaviour of already installed packages. */
__declspec(dllexport) TipperRigData TipperRig={
    1,
    1.358f,-3.352f,.8552113335f,
    -1.145f,1.145f,-3.33f,5.51f,
    1.555f,3.55f,-3.30f,-3.62f,
    {.76845485f,.77970481f,.78595483f,.79220486f,.79845482f,.80470484f,.81095481f},
    1.28787736f,1.57190967f,
    1.3f,5.978f,1.442f,9.8f,
    2.042f,-.032f,.1570796327f,
    {
        {{0,1.48f,1.108f},{1.17f,.075f,4.45f}},
        {{1.19f,2.50f,1.153f},{.0475f,.99f,4.415f}},
        {{-1.19f,2.50f,1.153f},{.0475f,.99f,4.415f}},
        {{0,2.50f,5.588f},{1.16f,.985f,.05f}},
        {{0,2.47f,-3.372f},{1.175f,.965f,.05f}},
    },
    {
        {{0,1.04f,1.298f},{.53f,.13f,4.65f}},
        {{0,.51f,-3.587f},{1.20f,.085f,.10f}},
        {{.84f,.775f,-3.503f},{.32f,.093f,.087f}},
        {{-.84f,.775f,-3.503f},{.32f,.093f,.087f}},
        {{.79f,.76f,-3.432f},{.055f,.115f,.145f}},
        {{-.79f,.76f,-3.432f},{.055f,.115f,.145f}},
        {{.49f,.73f,-3.422f},{.08f,.28f,.12f}},
        {{-.49f,.73f,-3.422f},{.08f,.28f,.12f}},
    },
};

#endif
