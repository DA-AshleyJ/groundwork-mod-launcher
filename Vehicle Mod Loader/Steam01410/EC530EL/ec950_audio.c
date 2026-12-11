#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <mmsystem.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>
#include "ec950_audio.h"

#define RATE 48000
#define SAMPLES 4096
#define BUFFERS 4
#define TAU 6.283185307179586f
#define LOOP_FRAMES (7*RATE)

/* Continuous engine and hydraulic synthesis with crossfaded recorded cab
   texture. The independent noise sequences do not expose a short loop. */
static volatile LONG requested_hydraulic,requested_slew,requested_track,requested_bucket,requested_active;
static volatile LONG requested_volume=1000;
static volatile LONG device_ready;
static volatile LONG64 last_update_ms;
static ULONGLONG last_settings_check_ms;
static wchar_t settings_path[1024];
static INIT_ONCE once=INIT_ONCE_STATIC_INIT;
static INIT_ONCE recording_once=INIT_ONCE_STATIC_INIT;
static const int16_t *recording_idle,*recording_work;
static unsigned recording_frame;
static float recording_load;
static struct {
    float rpm,gain,hydraulic,slew,track,bucket,combustion,pump,swing,track_phase,bucket_phase,exhaust,air,wander;
    uint32_t noise_a,noise_b,noise_c;
} voice={.rpm=800.0f,.noise_a=0x5e3ab721u,.noise_b=0x8cd42913u,.noise_c=0x41af209du};

static float smooth(float value,float target,float rate) {
    return value+(target-value)*rate;
}

static float noise(uint32_t *state) {
    *state=*state*1664525u+1013904223u;
    return ((float)(*state>>8)*(1.0f/8388608.0f))-1.0f;
}

static int read_small_file(const wchar_t *path,char *buffer,DWORD capacity) {
    HANDLE file=CreateFileW(path,GENERIC_READ,FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,
                            NULL,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,NULL);
    if(file==INVALID_HANDLE_VALUE) return 0;
    DWORD size=GetFileSize(file,NULL),read=0;
    int ok=size!=INVALID_FILE_SIZE && size<capacity && ReadFile(file,buffer,size,&read,NULL) && read==size;
    CloseHandle(file);
    if(ok) buffer[read]=0;
    return ok;
}

static int profile_name(const char *name) {
    size_t length=strlen(name);
    if(length<1 || length>63) return 0;
    for(size_t i=0;i<length;++i)
        if(!((name[i]>='a' && name[i]<='z') || (name[i]>='A' && name[i]<='Z') ||
             (name[i]>='0' && name[i]<='9') || name[i]=='-' || name[i]=='_')) return 0;
    return 1;
}

static int resolve_settings_path(void) {
    wchar_t exe[1024],profile_file[1024],roaming[512],profile_w[64];
    char profile[128];
    DWORD length=GetModuleFileNameW(NULL,exe,1024);
    if(length==0 || length>=1024) return 0;
    wchar_t *slash=wcsrchr(exe,L'\\');
    if(!slash) return 0;
    *slash=0;
    if(swprintf_s(profile_file,1024,L"%ls\\save-profile.txt",exe)<0 ||
       !read_small_file(profile_file,profile,sizeof(profile))) return 0;
    profile[strcspn(profile,"\r\n")]=0;
    if(!profile_name(profile)) return 0;
    if(MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,profile,-1,profile_w,64)==0) return 0;
    DWORD root=GetEnvironmentVariableW(L"APPDATA",roaming,512);
    if(root==0 || root>=512) return 0;
    return swprintf_s(settings_path,1024,L"%ls\\%ls\\%ls\\config\\settings.ron",
                      roaming,profile_w,profile_w)>0;
}

static int setting_float(const char *text,const char *key,float *out) {
    size_t key_length=strlen(key);
    const char *line=text;
    while(*line) {
        while(*line==' ' || *line=='\t') ++line;
        if(!strncmp(line,key,key_length) && line[key_length]==':') {
            const char *value=line+key_length+1;
            while(*value==' ' || *value=='\t') ++value;
            char *end;
            float parsed=strtof(value,&end);
            if(end==value || parsed<0.0f || parsed>1.0f) return 0;
            while(*end==' ' || *end=='\t') ++end;
            if(*end!=',') return 0;
            *out=parsed;
            return 1;
        }
        line=strchr(line,'\n');
        if(!line) break;
        ++line;
    }
    return 0;
}

static int setting_bool(const char *text,const char *key,int *out) {
    size_t key_length=strlen(key);
    const char *line=text;
    while(*line) {
        while(*line==' ' || *line=='\t') ++line;
        if(!strncmp(line,key,key_length) && line[key_length]==':') {
            const char *value=line+key_length+1;
            while(*value==' ' || *value=='\t') ++value;
            if(!strncmp(value,"true,",5)) { *out=1; return 1; }
            if(!strncmp(value,"false,",6)) { *out=0; return 1; }
            return 0;
        }
        line=strchr(line,'\n');
        if(!line) break;
        ++line;
    }
    return 0;
}

static int settings_volume(const char *text,LONG *volume) {
    float master,vehicle;
    int muted;
    if(!setting_bool(text,"sound_muted",&muted) ||
       !setting_float(text,"master_volume",&master) ||
       !setting_float(text,"vehicle_volume",&vehicle)) return 0;
    *volume=muted?0:(LONG)lrintf(master*vehicle*1000.0f);
    return 1;
}

static void refresh_settings(void) {
#ifndef EC950_AUDIO_TEST
    ULONGLONG now=GetTickCount64();
    if(now-last_settings_check_ms<500) return;
    last_settings_check_ms=now;
    if(!settings_path[0] && !resolve_settings_path()) return;
    char text[65536];
    LONG volume;
    if(read_small_file(settings_path,text,sizeof(text)) && settings_volume(text,&volume))
        InterlockedExchange(&requested_volume,volume);
#endif
}

static BOOL CALLBACK load_recording(PINIT_ONCE marker,void *parameter,void **context) {
    (void)marker;
    (void)parameter;
    (void)context;
    HMODULE module=NULL;
    if(!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS|
                           GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                           (LPCWSTR)(const void *)&requested_volume,&module)) return TRUE;
    HRSRC idle=FindResourceW(module,MAKEINTRESOURCEW(101),MAKEINTRESOURCEW(10));
    HRSRC work=FindResourceW(module,MAKEINTRESOURCEW(102),MAKEINTRESOURCEW(10));
    if(!idle || !work || SizeofResource(module,idle)!=LOOP_FRAMES*sizeof(int16_t) ||
       SizeofResource(module,work)!=LOOP_FRAMES*sizeof(int16_t)) return TRUE;
    HGLOBAL a=LoadResource(module,idle),b=LoadResource(module,work);
    if(!a || !b) return TRUE;
    const int16_t *first=(const int16_t *)LockResource(a);
    const int16_t *second=(const int16_t *)LockResource(b);
    if(first && second) { recording_idle=first; recording_work=second; }
    return TRUE;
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
    const float track=(float)InterlockedCompareExchange(&requested_track,0,0)/1000.0f;
    const float bucket=(float)InterlockedCompareExchange(&requested_bucket,0,0)/1000.0f;
    const float volume=(float)InterlockedCompareExchange(&requested_volume,0,0)/1000.0f;
    const float target_rpm=800.0f+550.0f*fminf(1.0f,demand/.65f)
                           +450.0f*fmaxf(0,(demand-.65f)/.35f);
    for(size_t i=0;i<count;++i) {
        voice.gain=smooth(voice.gain,active?.43f*volume:0.0f,.00013f);
        const float raw_air=noise(&voice.noise_a);
        voice.wander=smooth(voice.wander,raw_air,.00002f);
        voice.rpm=smooth(voice.rpm,target_rpm*(1.0f+15.0f*voice.wander),.000055f);
        voice.hydraulic=smooth(voice.hydraulic,demand,.00011f);
        voice.slew=smooth(voice.slew,swing,.00009f);
        voice.track=smooth(voice.track,track,.00009f);
        voice.bucket=smooth(voice.bucket,bucket,.00012f);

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
        /* Ground-contact track rumble and bucket pin/valve load follow real
           motion. Independent noise prevents a repeating short sample. */
        voice.track_phase+=(61.0f+25.0f*voice.track)/RATE;
        if(voice.track_phase>=1.0f) voice.track_phase-=1.0f;
        voice.bucket_phase+=(310.0f+125.0f*voice.bucket)/RATE;
        if(voice.bucket_phase>=1.0f) voice.bucket_phase-=1.0f;
        const float raw_track=noise(&voice.noise_c);
        const float track_motor=(.063f*sinf(TAU*voice.track_phase)+.022f*raw_track)*voice.track;
        const float bucket_valve=(.036f*sinf(TAU*voice.bucket_phase)+.015f*raw_valve)*voice.bucket;
        /* The recorded cab rumble is a soft texture underneath the responsive
           engine and pump model. It is optional: the synth remains the fallback. */
        float recorded=0.0f;
        if(recording_idle && recording_work) {
            recording_load=smooth(recording_load,fminf(1.0f,voice.hydraulic/.75f),.00007f);
            const float idle=(float)recording_idle[recording_frame]/32768.0f;
            const float work=(float)recording_work[recording_frame]/32768.0f;
            recorded=(idle+(work-idle)*recording_load)*.36f;
            if(++recording_frame==LOOP_FRAMES) recording_frame=0;
        }
        const float mixed=(engine+pump+slew_motor+track_motor+bucket_valve+recorded)*voice.gain;
        const float bounded=fmaxf(-.95f,fminf(.95f,mixed));
        samples[i]=(int16_t)lrintf(bounded*32767.0f);
    }
}

static DWORD WINAPI play(void *unused) {
    (void)unused;
    WAVEFORMATEX format={WAVE_FORMAT_PCM,1,RATE,RATE*2,2,16,0};
    HANDLE ready=CreateEventW(NULL,FALSE,FALSE,NULL);
    if(!ready) return 1;
    static int16_t buffers[BUFFERS][SAMPLES];
    static WAVEHDR headers[BUFFERS];
    for(;;) {
        HWAVEOUT device=NULL;
        if(waveOutOpen(&device,WAVE_MAPPER,&format,(DWORD_PTR)ready,0,CALLBACK_EVENT)!=MMSYSERR_NOERROR) {
            InterlockedExchange(&device_ready,0);
            WaitForSingleObject(ready,500);
            continue;
        }
        memset(headers,0,sizeof(headers));
        unsigned prepared=0;
        int failed=0;
        for(unsigned i=0;i<BUFFERS;++i) {
            headers[i].lpData=(char *)buffers[i];
            headers[i].dwBufferLength=sizeof(buffers[i]);
            ec950_audio_render(buffers[i],SAMPLES);
            if(waveOutPrepareHeader(device,&headers[i],sizeof(headers[i]))!=MMSYSERR_NOERROR) {
                failed=1;
                break;
            }
            ++prepared;
            if(waveOutWrite(device,&headers[i],sizeof(headers[i]))!=MMSYSERR_NOERROR) {
                failed=1;
                break;
            }
        }
        if(!failed) {
            InterlockedExchange(&device_ready,1);
            for(;;) {
                if(WaitForSingleObject(ready,100)==WAIT_FAILED) break;
                for(unsigned i=0;i<BUFFERS;++i)
                    if(headers[i].dwFlags&WHDR_DONE) {
                        ec950_audio_render(buffers[i],SAMPLES);
                        if(waveOutWrite(device,&headers[i],sizeof(headers[i]))!=MMSYSERR_NOERROR) {
                            failed=1;
                            break;
                        }
                    }
                if(failed) break;
            }
        }
        InterlockedExchange(&device_ready,0);
        waveOutReset(device);
        for(unsigned i=0;i<prepared;++i)
            waveOutUnprepareHeader(device,&headers[i],sizeof(headers[i]));
        waveOutClose(device);
        WaitForSingleObject(ready,500);
    }
}

__declspec(dllexport) int ec950_audio_ready(void) {
    if(!InterlockedCompareExchange(&device_ready,0,0) ||
       !InterlockedCompareExchange(&requested_active,0,0)) return 0;
    const ULONGLONG now=GetTickCount64();
    const ULONGLONG last=(ULONGLONG)InterlockedCompareExchange64(&last_update_ms,0,0);
    return last && now-last<500;
}

static BOOL CALLBACK start(PINIT_ONCE marker,void *parameter,void **context) {
    (void)marker;
    (void)parameter;
    (void)context;
    InitOnceExecuteOnce(&recording_once,load_recording,NULL,NULL);
    HANDLE thread=CreateThread(NULL,0,play,NULL,0,NULL);
    if(!thread) return FALSE;
    SetThreadPriority(thread,THREAD_PRIORITY_BELOW_NORMAL);
    CloseHandle(thread);
    return TRUE;
}

void ec950_audio_update(float hydraulic,float slew,float track,float bucket,unsigned machine_kind) {
    (void)machine_kind;
    refresh_settings();
    const float clamped=fmaxf(0,fminf(1,hydraulic));
    const float clamped_slew=fmaxf(0,fminf(1,slew));
    const float clamped_track=fmaxf(0,fminf(1,track));
    const float clamped_bucket=fmaxf(0,fminf(1,bucket));
    InterlockedExchange(&requested_hydraulic,(LONG)lrintf(clamped*1000));
    InterlockedExchange(&requested_slew,(LONG)lrintf(clamped_slew*1000));
    InterlockedExchange(&requested_track,(LONG)lrintf(clamped_track*1000));
    InterlockedExchange(&requested_bucket,(LONG)lrintf(clamped_bucket*1000));
    InterlockedExchange64(&last_update_ms,(LONG64)GetTickCount64());
    InterlockedExchange(&requested_active,1);
    InitOnceExecuteOnce(&once,start,NULL,NULL);
}

void ec950_audio_off(void) {
    InterlockedExchange(&requested_active,0);
    InterlockedExchange(&requested_hydraulic,0);
    InterlockedExchange(&requested_slew,0);
    InterlockedExchange(&requested_track,0);
    InterlockedExchange(&requested_bucket,0);
}

#ifdef EC950_AUDIO_TEST
__declspec(dllexport) int ec950_audio_test_recording(void) {
    InitOnceExecuteOnce(&recording_once,load_recording,NULL,NULL);
    return recording_idle!=NULL && recording_work!=NULL;
}
__declspec(dllexport) void ec950_audio_test_machine(unsigned kind) {
    (void)kind;
}
__declspec(dllexport) void ec950_audio_test_levels(float hydraulic,float slew,int active) {
    InterlockedExchange(&requested_hydraulic,(LONG)lrintf(fmaxf(0,fminf(1,hydraulic))*1000));
    InterlockedExchange(&requested_slew,(LONG)lrintf(fmaxf(0,fminf(1,slew))*1000));
    InterlockedExchange(&requested_active,active);
    InterlockedExchange64(&last_update_ms,(LONG64)GetTickCount64());
}
#endif
