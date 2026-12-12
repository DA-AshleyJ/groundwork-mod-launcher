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
#define SAMPLES 1536
#define BUFFERS 3
#define TAU 6.283185307179586f
#define LOOP_FRAMES (7*RATE)

/* Recorded engine loops with independent hydraulic and travel layers. */
static volatile LONG requested_hydraulic,requested_slew,requested_track,requested_bucket,requested_active;
static volatile LONG requested_volume=1000;
static volatile LONG device_ready;
static volatile LONG64 last_update_ms;
static ULONGLONG last_settings_check_ms;
static wchar_t settings_path[1024];
static INIT_ONCE once=INIT_ONCE_STATIC_INIT;
static INIT_ONCE recording_once=INIT_ONCE_STATIC_INIT;
static const int16_t *recording_idle,*recording_work;
static volatile LONG requested_machine=950;
static double recording_frame,idle_frame;
static float steady_idle[LOOP_FRAMES];
static float recording_load;
static struct {
    float rpm,gain,hydraulic,slew,track,bucket,combustion,pump,swing,track_phase,bucket_phase,exhaust,air,wander;
    float firing,knock,breath,scatter;
    float chest[2],block[2],valves[2];
    uint32_t noise_a,noise_b,noise_c;
} voice={.rpm=800.0f,.noise_a=0x5e3ab721u,.noise_b=0x8cd42913u,.noise_c=0x41af209du};

static float smooth(float value,float target,float rate) {
    return value+(target-value)*rate;
}

static float noise(uint32_t *state) {
    *state=*state*1664525u+1013904223u;
    return ((float)(*state>>8)*(1.0f/8388608.0f))-1.0f;
}

/* Each injection excites a short, damped ring in the exhaust and block.
   Coefficients are 2*r*cos(2*pi*f/RATE), r squared, and input gain.
   Keep the resonance frequencies fixed as the firing rate changes. */
static float ring(float state[2],float impulse,float pole,float decay,float gain) {
    float sample=pole*state[0]-decay*state[1]+gain*impulse;
    state[1]=state[0];
    state[0]=sample;
    return sample;
}

static float diesel(float load,float air) {
    voice.air=smooth(voice.air,air,.006f);
    const float rate=3.0f*voice.rpm/(60.0f*RATE);
    voice.combustion+=rate*(1.0f+voice.scatter+.022f*voice.air);
    float injection=0.0f;
    if(voice.combustion>=1.0f) {
        voice.combustion-=1.0f;
        voice.scatter=.023f*noise(&voice.noise_a);
        injection=1.0f+.11f*noise(&voice.noise_a);
        voice.knock=injection;
        voice.breath=injection;
    }
    /* Stagger the rise of the pressure wave and the sharper injector knock. */
    voice.knock*=.992f;
    voice.breath*=.997f;
    voice.firing=smooth(voice.firing,voice.breath,.035f);
    voice.exhaust=smooth(voice.exhaust,voice.firing,.0012f);
    const float hit=voice.knock*air;
    const float rumble=ring(voice.chest,voice.firing*air,1.98456f,.98605f,.0051f);
    const float clack=ring(voice.block,hit+2.2f*injection,1.96065f,.97023f,.023f);
    const float tick=ring(voice.valves,hit+1.7f*injection,1.87922f,.93409f,.071f);
    return (.21f*(voice.firing-voice.exhaust)+.024f*rumble+.181f*clack+.136f*tick)
           *(1.0f+.32f*load);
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

/* Groundwork stores the selected Windows endpoint's friendly name in RON.
   WinMM truncates it to MAXPNAMELEN-1. Only accept a unique match. */
static UINT requested_device=WAVE_MAPPER;
static UINT output_device(const char *text) {
    const char *value=strstr(text,"audio_output_device:");
    if (!value) return WAVE_MAPPER;
    value+=strlen("audio_output_device:");
    value+=strspn(value," \t");
    if (strncmp(value,"Some(\"",6)) return WAVE_MAPPER;
    value+=6;
    const char *end=strstr(value,"\")");
    if (!end || end==value || end-value>1023) return WAVE_MAPPER;
    wchar_t name[1024];
    int n=MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,value,(int)(end-value),name,1023);
    if (!n) return WAVE_MAPPER;
    name[n]=0;
    UINT selected=WAVE_MAPPER,count=waveOutGetNumDevs();
    for (UINT i=0;i<count;++i) {
        WAVEOUTCAPSW caps;
        if (waveOutGetDevCapsW(i,&caps,sizeof(caps))!=MMSYSERR_NOERROR) continue;
        if (wcsncmp(caps.szPname,name,MAXPNAMELEN-1)) continue;
        if (selected!=WAVE_MAPPER) return WAVE_MAPPER;
        selected=i;
    }
    return selected;
}

static void refresh_settings(void) {
#ifndef EC950_AUDIO_TEST
    ULONGLONG now=GetTickCount64();
    if(now-last_settings_check_ms<500) return;
    last_settings_check_ms=now;
    if(!settings_path[0] && !resolve_settings_path()) return;
    char text[65536];
    LONG volume;
    if(read_small_file(settings_path,text,sizeof(text)) && settings_volume(text,&volume)) {
        InterlockedExchange(&requested_volume,volume);
        requested_device=output_device(text);
    }
#endif
}

/* The supplied cab take has a 34 Hz rumble that swells and recedes
   audibly. Subtract its low end with two centred 6.4 ms moving averages.
   The short RMS window follows the remaining swells, with a gain ceiling
   on quiet passages. Wrap both filters so the join stays continuous. */
static void prepare_idle(const int16_t *source) {
    enum { TONE_RADIUS=153, LEVEL_RADIUS=RATE/20 };
    float *scratch=(float *)malloc(LOOP_FRAMES*sizeof(float));
    if(!scratch) {
        for(int i=0;i<LOOP_FRAMES;++i) steady_idle[i]=(float)source[i];
        return;
    }
    for(int i=0;i<LOOP_FRAMES;++i) steady_idle[i]=(float)source[i];
    for(int pass=0;pass<2;++pass) {
        const float *input=pass?scratch:steady_idle;
        float *output=pass?steady_idle:scratch;
        double sum=0;
        for(int i=-TONE_RADIUS;i<=TONE_RADIUS;++i)
            sum+=input[(i+LOOP_FRAMES)%LOOP_FRAMES];
        for(int i=0;i<LOOP_FRAMES;++i) {
            output[i]=(float)(sum/(2*TONE_RADIUS+1));
            sum+=input[(i+TONE_RADIUS+1)%LOOP_FRAMES];
            sum-=input[(i+LOOP_FRAMES-TONE_RADIUS)%LOOP_FRAMES];
        }
    }
    for(int i=0;i<LOOP_FRAMES;++i) {
        steady_idle[i]=source[i]-steady_idle[i];
        scratch[i]=steady_idle[i]*steady_idle[i];
    }
    double power=0;
    for(int i=-LEVEL_RADIUS;i<=LEVEL_RADIUS;++i)
        power+=scratch[(i+LOOP_FRAMES)%LOOP_FRAMES];
    for(int i=0;i<LOOP_FRAMES;++i) {
        /* Target 14% full-scale RMS with a 3% noise floor. */
        steady_idle[i]*=.14f*32768.f/sqrtf((float)(power/(2*LEVEL_RADIUS+1))+983.f*983.f);
        power+=scratch[(i+LEVEL_RADIUS+1)%LOOP_FRAMES];
        power-=scratch[(i+LOOP_FRAMES-LEVEL_RADIUS)%LOOP_FRAMES];
    }
    free(scratch);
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
    if(first && second) {
        prepare_idle(first);
        recording_idle=first;
        recording_work=second;
    }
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
    const int small=InterlockedCompareExchange(&requested_machine,0,0)==530;
    const float load=fmaxf(demand,fmaxf(.85f*swing,.9f*track));
    const float target_rpm=(small?860.0f:800.0f)+550.0f*fminf(1.0f,load/.65f)
                           +450.0f*fmaxf(0,(load-.65f)/.35f);
    for(size_t i=0;i<count;++i) {
        voice.gain=smooth(voice.gain,active?.43f*volume:0.0f,.00045f);
        const float raw_air=noise(&voice.noise_a);
        voice.wander=smooth(voice.wander,raw_air,.00002f);
        voice.rpm=smooth(voice.rpm,target_rpm*(1.0f+6.0f*voice.wander),.00009f);
        voice.hydraulic=smooth(voice.hydraulic,demand,.00011f);
        voice.slew=smooth(voice.slew,swing,.00009f);
        voice.track=smooth(voice.track,track,.00009f);
        voice.bucket=smooth(voice.bucket,bucket,.00012f);

        const float engine=diesel(voice.hydraulic,raw_air);

        /* The two main pumps and separate slew circuit have distinct voices.
           Cab filtering removes sharp hiss while retaining motor pitch. */
        voice.pump+=(165.0f+205.0f*voice.hydraulic)/RATE;
        if(voice.pump>=1.0f) voice.pump-=1.0f;
        voice.swing+=(105.0f+95.0f*voice.slew)/RATE;
        if(voice.swing>=1.0f) voice.swing-=1.0f;
        const float raw_valve=noise(&voice.noise_b);
        const float pump=(.023f*sinf(TAU*voice.pump)+.024f*raw_valve)*voice.hydraulic;
        const float slew_motor=.029f*sinf(TAU*voice.swing)*voice.slew;
        /* Ground-contact track rumble and bucket pin/valve load follow real
           motion. Independent noise prevents a repeating short sample. */
        voice.track_phase+=(61.0f+25.0f*voice.track)/RATE;
        if(voice.track_phase>=1.0f) voice.track_phase-=1.0f;
        voice.bucket_phase+=(310.0f+125.0f*voice.bucket)/RATE;
        if(voice.bucket_phase>=1.0f) voice.bucket_phase-=1.0f;
        const float raw_track=noise(&voice.noise_c);
        const float track_motor=(.063f*sinf(TAU*voice.track_phase)+.022f*raw_track)*voice.track;
        const float bucket_valve=(.013f*sinf(TAU*voice.bucket_phase)+.015f*raw_valve)*voice.bucket;
        /* Retain the low-passed cab take under the firing and clatter layers. */
        float motor=engine;
        if(recording_idle && recording_work) {
            recording_load=smooth(recording_load,fminf(1.0f,load/.75f),.00012f);
            const unsigned frame=(unsigned)recording_frame;
            const unsigned next=frame+1==LOOP_FRAMES?0:frame+1;
            const float phase=(float)(recording_frame-frame);
            const unsigned idle_index=(unsigned)idle_frame;
            const unsigned idle_next=idle_index+1==LOOP_FRAMES?0:idle_index+1;
            const float idle=steady_idle[idle_index]+(float)(idle_frame-idle_index)*
                             (steady_idle[idle_next]-steady_idle[idle_index]);
            const float work=recording_work[frame]+phase*(recording_work[next]-recording_work[frame]);
            const float balance=recording_load;
            const float gain=(small?.86f:.97f)+.24f*balance;
            motor+=(idle*sqrtf(1.0f-balance)+work*sqrtf(balance))*(gain/32768.0f);
            /* Small non-periodic speed changes keep the firing cadence
               from repeating at exactly the duration of the recording. */
            double speed=small?1.075:1.0;
            idle_frame+=speed*(1.0+fminf(.006f,fmaxf(-.006f,voice.wander*1.6f)));
            if(idle_frame>=LOOP_FRAMES) idle_frame-=LOOP_FRAMES;
            recording_frame+=speed*(.7+.3*(voice.rpm/1800.0));
            if(recording_frame>=LOOP_FRAMES) recording_frame-=LOOP_FRAMES;
        }
        const float mixed=(motor+.48f*pump+.60f*slew_motor+track_motor+bucket_valve)*voice.gain;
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
        refresh_settings();
        UINT output=requested_device;
        HWAVEOUT device=NULL;
        if(waveOutOpen(&device,output,&format,(DWORD_PTR)ready,0,CALLBACK_EVENT)!=MMSYSERR_NOERROR) {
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
                refresh_settings();
                if(output!=requested_device) break;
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
        if(output==requested_device) WaitForSingleObject(ready,500);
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
    InterlockedExchange(&requested_machine,machine_kind==530?530:950);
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
    InterlockedExchange(&requested_machine,kind==530?530:950);
}
__declspec(dllexport) void ec950_audio_test_levels(float hydraulic,float slew,int active) {
    InterlockedExchange(&requested_hydraulic,(LONG)lrintf(fmaxf(0,fminf(1,hydraulic))*1000));
    InterlockedExchange(&requested_slew,(LONG)lrintf(fmaxf(0,fminf(1,slew))*1000));
    InterlockedExchange(&requested_active,active);
    InterlockedExchange64(&last_update_ms,(LONG64)GetTickCount64());
}
#endif
