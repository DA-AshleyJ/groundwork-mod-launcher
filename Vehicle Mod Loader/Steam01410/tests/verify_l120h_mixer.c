/* Compile with cl /O2 /std:c17 verify_l120h_mixer.c winmm.lib.
   Run beside the prepared l120h.pcm. No resources or output device required. */
#define EC950_AUDIO_TEST
#include "../EC530EL/ec950_audio.c"
#include <assert.h>

int main(void) {
    int16_t samples[800];
    float x=0,lift=0,tilt=0;
    assert(!scania_audio_ready());
    for(int frame=0;frame<660;frame++) {
        int section=frame/120;
        if(section==1) x+=.1f;
        if(section==2) lift+=.02f;
        if(section==3) tilt+=.02f;
        loader_audio_update(section<5,x,0,lift,tilt,1.f/60);
        if(!frame) {
            assert(!scania_audio_ready() && loader_active());
            InterlockedExchange(&device_ready,1);
        }
        assert(scania_audio_ready()==(section<5?2:0));
        if(section<5) {
            assert((loader_motion>0)==(section==1));
            assert((loader_lift>0)==(section==2));
            assert((loader_pressure>0)==(section==2 || section==3));
        }
        unsigned index=(unsigned)loader_clips[0].cursor;
        ec950_audio_render(samples,800);
        if(frame%120==119 || frame==659) {
            double energy=0,recording=0,cross=0;
            for(unsigned i=0;i<800;i++) {
                float v=samples[i];
                float u=loader_clips[0].pcm[(index+i)%loader_clips[0].frames];
                energy+=v*v;
                recording+=u*u;
                cross+=u*v;
            }
            if(section<5) assert(energy>800*500.0);
            else assert(!energy);
            if(section==0 || section==4) assert(cross/sqrt(energy*recording)>.999);
            printf("Section %d RMS %.1f\n",section,sqrt(energy/800));
        }
    }
    loader_audio_update(1,0,0,0,0,.01f);
    InterlockedExchange(&device_ready,0);
    assert(!scania_audio_ready());
    puts("PASS loader idle PCM, motion, lift, curl, fade and device fallback.");
    return 0;
}
