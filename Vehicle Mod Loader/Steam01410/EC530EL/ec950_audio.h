#pragma once

#include <stddef.h>
#include <stdint.h>

void ec950_audio_update(float hydraulic,float slew,float track,float bucket,unsigned machine_kind,int in_cab);
void ec950_audio_off(void);
#ifdef EC950_AUDIO_TEST
__declspec(dllexport)
#endif
void ec950_audio_render(int16_t *samples,size_t count);
