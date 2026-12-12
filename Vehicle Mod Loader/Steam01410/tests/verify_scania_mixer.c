/* Compile with cl /O2 /std:c17 verify_scania_mixer.c winmm.lib
   and run beside the prepared scania-v8.pcm. No audio device is opened. */
#define EC950_AUDIO_TEST
#include "../EC530EL/ec950_audio.c"
#include <assert.h>

int main(void) {
    static int16_t block[800];
    double level[4]={0};
    int peak=0, delta=0, previous=0;
    float x=0;
    assert(!scania_audio_ready());
    /* The test executable has no recording resources, so start() opens no device. */
    for(int frame=0;frame<60*40;frame++) {
        int segment=frame/600;
        int inside=segment==1 || segment==2;
        float speed=segment<2?0:(segment==2?4:11);
        x+=speed/60;
        scania_audio_update(1,inside,x,(frame&1)?.0005f:0,1.f/60);
        assert(truck_active() && truck[5].frames);
        if(segment<2) assert(truck_motion==0 && truck_load==0);
        ec950_audio_render(block,800);
        for(int i=0;i<800;i++) {
            int v=block[i];
            if(abs(v)>peak) peak=abs(v);
            if(abs(v-previous)>delta) delta=abs(v-previous);
            previous=v;
            if(frame%600>60) level[segment]+=(double)v*v;
        }
        if(frame==599) assert(truck[3].cursor!=0 && truck_view==0);
        if(frame==1199) assert(truck_view>.999f);
    }
    assert(peak<32767 && delta<9000);
    for(int i=0;i<4;i++) {
        double rms=sqrt(level[i]/(539*800));
        assert(rms>300 && rms<12000);
        printf("segment %d RMS %.2f\n",i,rms);
    }
    InterlockedExchange(&device_ready,1);
    assert(scania_audio_ready());
    InterlockedExchange(&requested_volume,0);
    for(int i=0;i<60;i++) ec950_audio_render(block,800);
    for(int i=0;i<800;i++) assert(block[i]==0);
    scania_audio_update(0,0,0,0,0);
    assert(!scania_audio_ready());
    printf("peak %d, max intersample step %d, mute and deselection OK\n",peak,delta);
    return 0;
}
