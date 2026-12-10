#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <mmsystem.h>
#include <math.h>
#include <stdint.h>
#include <string.h>
#include "ec950_audio.h"

#define RATE 48000
#define SAMPLES 4096
#define BUFFERS 4
#define TAU 6.283185307179586f

/* Original continuous synthesis layered quietly over Groundwork's stock
   excavator sound. No external recording or short repeating sample is used.
   The two independent noise sequences repeat only after many hours. */
static volatile LONG requested_hydraulic,requested_slew,requested_active,requested_lighter_engine;
static volatile LONG64 last_update_ms;
static INIT_ONCE once=INIT_ONCE_STATIC_INIT;
static struct {
    float rpm,gain,hydraulic,slew,combustion,pump,swing,exhaust,air,wander;
    uint32_t noise_a,noise_b;
} voice={800.0f,0,0,0,0,0,0,0,0,0,0x5e3ab721u,0x8cd42913u};

static float smooth(float value,float target,float rate) {
    return value+(target-value)*rate;
}

static float noise(uint32_t *state) {
    *state=*state*1664525u+1013904223u;
    return ((float)(*state>>8)*(1.0f/8388608.0f))-1.0f;
}

void ec950_audio_render(int16_t *samples,size_t count) {
#ifndef EC950_AUDIO_TEST
    const ULONGLONG now=GetTickCount64();
    const ULONGLONG last=(ULONGLONG)InterlockedCompareExchange64(&last_update_ms,0,0);
#endif
    /* A paused game stops calling the controller. Fade the separate audio
       device out rather than leaving the last engine demand sounding. */
    const int active=InterlockedCompareExchange(&requested_active,0,0)!=0
#ifndef EC950_AUDIO_TEST
                     && last!=0 && now-last<500
#endif
                     ;
    if(!active && voice.gain<.0001f) {
        memset(samples,0,count*sizeof(*samples));
        return;
    }
    const float demand=(float)InterlockedCompareExchange(&requested_hydraulic,0,0)/1000.0f;
    const float swing=(float)InterlockedCompareExchange(&requested_slew,0,0)/1000.0f;
    const int lighter=InterlockedCompareExchange(&requested_lighter_engine,0,0)!=0;
    const float target_rpm=800.0f+550.0f*fminf(1.0f,demand/.65f)
                           +450.0f*fmaxf(0,(demand-.65f)/.35f);
    for(size_t i=0;i<count;++i) {
        voice.gain=smooth(voice.gain,active?.43f:0.0f,.00013f);
        const float raw_air=noise(&voice.noise_a);
        voice.wander=smooth(voice.wander,raw_air,.00002f);
        voice.rpm=smooth(voice.rpm,target_rpm*(1.0f+15.0f*voice.wander),.000055f);
        voice.hydraulic=smooth(voice.hydraulic,demand,.00011f);
        voice.slew=smooth(voice.slew,swing,.00009f);

        /* Six cylinders produce three combustion pulses per crank revolution.
           The rhythmic engine partials drift with load and independent air
           turbulence, so sustained idle cannot expose a short loop. */
        voice.air=smooth(voice.air,raw_air,.006f);
        const float flutter=1.0f+.024f*voice.air;
        voice.combustion+=3.0f*voice.rpm*flutter/(60.0f*RATE);
        if(voice.combustion>=1.0f) voice.combustion-=1.0f;
        const float bump=.5f+.5f*cosf(TAU*voice.combustion);
        const float pulse=bump*bump*bump*bump;
        const float crank=sinf(TAU*voice.combustion)
                          +.31f*sinf(2.0f*TAU*voice.combustion+.3f);
        voice.exhaust=smooth(voice.exhaust,raw_air,.065f);
        float engine=.13f*crank+.095f*pulse+.095f*voice.exhaust;
        /* EC530 alone loses a little load-weighted fundamental/exhaust growl.
           No level, RPM, pump, slew, or idle adjustment; retain the exact EC950 equation. */
        if(lighter)
            engine-=.15f*voice.hydraulic*(.13f*sinf(TAU*voice.combustion)+.095f*voice.exhaust);
        engine*=1.0f+.24f*voice.hydraulic;

        /* The two main pumps and separate slew circuit have distinct voices.
           Cab filtering removes sharp hiss while retaining motor pitch. */
        voice.pump+=(165.0f+205.0f*voice.hydraulic)/RATE;
        if(voice.pump>=1.0f) voice.pump-=1.0f;
        voice.swing+=(105.0f+95.0f*voice.slew)/RATE;
        if(voice.swing>=1.0f) voice.swing-=1.0f;
        const float raw_valve=noise(&voice.noise_b);
        const float pump=(.095f*sinf(TAU*voice.pump)+.030f*raw_valve)*voice.hydraulic;
        const float slew_motor=.075f*sinf(TAU*voice.swing)*voice.slew;
        const float mixed=(engine+pump+slew_motor)*voice.gain;
        const float bounded=fmaxf(-.95f,fminf(.95f,mixed));
        samples[i]=(int16_t)lrintf(bounded*32767.0f);
    }
}

static DWORD WINAPI play(void *unused) {
    (void)unused;
    WAVEFORMATEX format={WAVE_FORMAT_PCM,1,RATE,RATE*2,2,16,0};
    HANDLE ready=CreateEventW(NULL,FALSE,FALSE,NULL);
    if(!ready) return 1;
    HWAVEOUT device=NULL;
    if(waveOutOpen(&device,WAVE_MAPPER,&format,(DWORD_PTR)ready,0,CALLBACK_EVENT)!=MMSYSERR_NOERROR) {
        CloseHandle(ready);
        return 1;
    }
    static int16_t buffers[BUFFERS][SAMPLES];
    static WAVEHDR headers[BUFFERS];
    for(unsigned i=0;i<BUFFERS;++i) {
        headers[i].lpData=(char *)buffers[i];
        headers[i].dwBufferLength=sizeof(buffers[i]);
        ec950_audio_render(buffers[i],SAMPLES);
        if(waveOutPrepareHeader(device,&headers[i],sizeof(headers[i]))==MMSYSERR_NOERROR)
            waveOutWrite(device,&headers[i],sizeof(headers[i]));
    }
    for(;;) {
        WaitForSingleObject(ready,100);
        for(unsigned i=0;i<BUFFERS;++i)
            if(headers[i].dwFlags&WHDR_DONE) {
                ec950_audio_render(buffers[i],SAMPLES);
                waveOutWrite(device,&headers[i],sizeof(headers[i]));
            }
    }
}

static BOOL CALLBACK start(PINIT_ONCE marker,void *parameter,void **context) {
    (void)marker;
    (void)parameter;
    (void)context;
    HANDLE thread=CreateThread(NULL,0,play,NULL,0,NULL);
    if(!thread) return FALSE;
    SetThreadPriority(thread,THREAD_PRIORITY_BELOW_NORMAL);
    CloseHandle(thread);
    return TRUE;
}

void ec950_audio_update(float hydraulic,float slew,unsigned machine_kind) {
    InterlockedExchange(&requested_lighter_engine,machine_kind==530);
    const float clamped=fmaxf(0,fminf(1,hydraulic));
    const float clamped_slew=fmaxf(0,fminf(1,slew));
    InterlockedExchange(&requested_hydraulic,(LONG)lrintf(clamped*1000));
    InterlockedExchange(&requested_slew,(LONG)lrintf(clamped_slew*1000));
    InterlockedExchange64(&last_update_ms,(LONG64)GetTickCount64());
    InterlockedExchange(&requested_active,1);
    InitOnceExecuteOnce(&once,start,NULL,NULL);
}

void ec950_audio_off(void) {
    InterlockedExchange(&requested_active,0);
    InterlockedExchange(&requested_hydraulic,0);
    InterlockedExchange(&requested_slew,0);
}

#ifdef EC950_AUDIO_TEST
__declspec(dllexport) void ec950_audio_test_machine(unsigned kind) {
    InterlockedExchange(&requested_lighter_engine,kind==530);
}
__declspec(dllexport) void ec950_audio_test_levels(float hydraulic,float slew,int active) {
    InterlockedExchange(&requested_hydraulic,(LONG)lrintf(fmaxf(0,fminf(1,hydraulic))*1000));
    InterlockedExchange(&requested_slew,(LONG)lrintf(fmaxf(0,fminf(1,slew))*1000));
    InterlockedExchange(&requested_active,active);
    InterlockedExchange64(&last_update_ms,(LONG64)GetTickCount64());
}
#endif
