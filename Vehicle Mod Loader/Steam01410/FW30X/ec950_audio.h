#pragma once

#include <stddef.h>
#include <stdint.h>

void fw_valves(float arm,float down);
void ec950_audio_update(float hydraulic,float slew,float track,float bucket,unsigned machine_kind,int in_cab);
void ec950_audio_off(void);
void loader_audio_update(int active,float x,float z,float lift,float tilt,float dt);
void scania_audio_update(int active,int cab,float x,float z,float dt);
#ifdef EC950_AUDIO_TEST
__declspec(dllexport)
#endif
void ec950_audio_render(int16_t *samples,size_t count);
