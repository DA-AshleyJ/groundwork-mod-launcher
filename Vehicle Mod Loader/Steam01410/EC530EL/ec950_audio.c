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
#define LOOP_FRAMES (24*RATE)

/* Pump, swing, travel and bucket demand crossfade the two recorded takes. */
static volatile LONG requested_hydraulic,requested_slew,requested_track,requested_bucket,requested_active;
static volatile LONG requested_volume=1000;
static volatile LONG loader_idle_level=700,loader_pressure_level=780,loader_lift_level=820;
static volatile LONG requested_cab;
static volatile LONG device_ready;
static volatile LONG64 last_update_ms;
static ULONGLONG last_settings_check_ms;
static wchar_t settings_path[1024];
static INIT_ONCE once=INIT_ONCE_STATIC_INIT;
static INIT_ONCE recording_once=INIT_ONCE_STATIC_INIT;
static const int16_t *recording_idle,*recording_work;
static volatile LONG requested_machine=950;
struct FellwardTakes {
    const int16_t *idle,*work,*tracks,*exterior_idle,*exterior_work;
    const int16_t *pressure,*flow,*release,*middle_in,*middle_out;
};
static struct FellwardTakes fw_takes[2];
static const int16_t *exterior_idle,*exterior_work;
static float exterior_mix;
static const int16_t *recording_tracks;
static unsigned track_frames;
static double recording_frame,track_frame;
static float track_speed;
static float recording_load,recording_gain,drift;
static uint32_t speed_seed=0x5e3ab721u;

static float smooth(float value,float target,float rate) {
    return value+(target-value)*rate;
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
    float idle=.7f,pressure=.78f,lift=.82f;
    int muted_idle=0;
    setting_float(text,"idle_volume",&idle);
    setting_float(text,"hydraulic_volume",&pressure);
    setting_float(text,"boom_volume",&lift);
    setting_bool(text,"idle_sound_muted",&muted_idle);
    InterlockedExchange(&loader_idle_level,muted_idle?0:(LONG)lrintf(idle*1000));
    InterlockedExchange(&loader_pressure_level,(LONG)lrintf(pressure*1000));
    InterlockedExchange(&loader_lift_level,(LONG)lrintf(lift*1000));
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

static const int16_t *resource_pcm(HMODULE module,unsigned id,unsigned *length) {
    HRSRC clip=FindResourceW(module,MAKEINTRESOURCEW(id),MAKEINTRESOURCEW(10));
    DWORD bytes=clip?SizeofResource(module,clip):0;
    if(bytes<2*sizeof(int16_t) || bytes%sizeof(int16_t)!=0) return NULL;
    const unsigned frames=(unsigned)(bytes/sizeof(int16_t));
    if(!length && frames!=LOOP_FRAMES) return NULL;
    HGLOBAL data=LoadResource(module,clip);
    const int16_t *pcm=data?(const int16_t *)LockResource(data):NULL;
    if(pcm && length) *length=frames;
    return pcm;
}

static BOOL CALLBACK load_recording(PINIT_ONCE marker,void *parameter,void **context) {
    (void)marker;
    (void)parameter;
    (void)context;
    HMODULE module=NULL;
    if(!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS|
                           GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                           (LPCWSTR)(const void *)&requested_volume,&module)) return TRUE;
    /* Both FW packages have ten 24-second mono takes. Keep the banks
       immutable and use the existing device, volume and pause handling. */
    for (unsigned i=0;i<2;++i) {
        unsigned base=i?300:200;
        fw_takes[i]=(struct FellwardTakes){
            resource_pcm(module,base+1,NULL),resource_pcm(module,base+2,NULL),
            resource_pcm(module,base+3,NULL),resource_pcm(module,base+4,NULL),
            resource_pcm(module,base+5,NULL),resource_pcm(module,base+6,NULL),
            resource_pcm(module,base+7,NULL),resource_pcm(module,base+8,NULL),
            resource_pcm(module,base+9,NULL),resource_pcm(module,base+10,NULL)};
    }
    recording_idle=resource_pcm(module,101,NULL);
    recording_work=resource_pcm(module,102,NULL);
    /* Older packages may not include tracks or the exterior pair. */
    recording_tracks=resource_pcm(module,103,&track_frames);
    exterior_idle=resource_pcm(module,104,NULL);
    exterior_work=resource_pcm(module,105,NULL);
    return TRUE;
}

static float take_sample(const int16_t *pcm,unsigned frame,unsigned next,float t) {
    return pcm[frame]+t*(pcm[next]-pcm[frame]);
}

static int loader_active(void);
static int q52_active(void);
#include "scania_audio.h"
#include "l120h_audio.h"
#include "q52_audio.h"

/* Run the recorded track loop from actual tread speed. Smooth both
   the rate and gain, then park the cursor in silence when stopped. */
static float track_sample(float target) {
    if(!recording_tracks || !track_frames) return 0;
    track_speed=smooth(track_speed,target,target>track_speed?.0008f:.00055f);
    if(track_speed<.0001f) {
        if(target==0) track_speed=0;
        return 0;
    }
    const unsigned frame=(unsigned)track_frame;
    const unsigned next=frame+1==track_frames?0:frame+1;
    const float sample=recording_tracks[frame]+(float)(track_frame-frame)*
                       (recording_tracks[next]-recording_tracks[frame]);
    track_frame+=.5+.5*track_speed;
    if(track_frame>=track_frames) track_frame-=track_frames;
    return .65f*track_speed*(1.5f-.5f*track_speed)*sample;
}

#include "fellward_audio.h"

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
    static LONG previous_model;
    const LONG model=InterlockedCompareExchange(&requested_machine,0,0);
    if (model!=previous_model) {
        /* X54 and X96 share the same clock and recorded takes. */
        if ((model!=530 && model!=950) || (previous_model!=530 && previous_model!=950))
            reset_excavator_mix();
        previous_model=model;
    }
    if (model==30 || model==46) {
        fw_render(samples,count,active,&fw_takes[model==46]);
        return;
    }
    if(!recording_idle || !recording_work || (!active && recording_gain<.0001f)) {
        memset(samples,0,count*sizeof(*samples));
        mix_loader(samples,count);
        mix_q52(samples,count);
        mix_truck(samples,count);
        return;
    }
    const float demand=(float)InterlockedCompareExchange(&requested_hydraulic,0,0)/1000.0f;
    const float swing=(float)InterlockedCompareExchange(&requested_slew,0,0)/1000.0f;
    const float track=(float)InterlockedCompareExchange(&requested_track,0,0)/1000.0f;
    const float bucket=(float)InterlockedCompareExchange(&requested_bucket,0,0)/1000.0f;
    const float volume=(float)InterlockedCompareExchange(&requested_volume,0,0)/1000.0f;
    const int small=model==530;
    const float load=fmaxf(fmaxf(demand,.85f*swing),fmaxf(.9f*track,.7f*bucket));
    const float target=fminf(1.0f,load/.85f);
    const double speed=small?1.075:1.0;
    const int cab=InterlockedCompareExchange(&requested_cab,0,0)!=0;
    if(recording_gain<.0001f) exterior_mix=cab?0.0f:1.0f;
    const float view_step=1.0f/(.10f*RATE);
    for(size_t i=0;i<count;++i) {
        recording_gain=smooth(recording_gain,active?.43f*volume:0.0f,.00045f);
        /* Bring in the working engine over ~200 ms, easing off more slowly. */
        recording_load=smooth(recording_load,target,target>recording_load?.00011f:.00006f);
        const unsigned frame=(unsigned)recording_frame;
        const unsigned next=frame+1==LOOP_FRAMES?0:frame+1;
        const float t=(float)(recording_frame-frame);
        const float low=sqrtf(1.0f-recording_load),high=sqrtf(recording_load);
        float mix=low*take_sample(recording_idle,frame,next,t)
                 +high*take_sample(recording_work,frame,next,t);
        /* Fade the outside pair over 100 ms while retaining the cab motor.
           At either end the mix is exact, including zero exterior in cab. */
        exterior_mix=cab?fmaxf(0,exterior_mix-view_step):fminf(1,exterior_mix+view_step);
        if(exterior_mix>0 && exterior_idle && exterior_work) {
            const float outside=low*take_sample(exterior_idle,frame,next,t)
                               +high*take_sample(exterior_work,frame,next,t);
            mix=(1.0f-.2f*exterior_mix)*mix+.60f*exterior_mix*outside;
        }
        mix+=(.75f+.25f*exterior_mix)*track_sample(active?track:0);
        samples[i]=(int16_t)lrintf(fmaxf(-32768.f,fminf(32767.f,mix*recording_gain)));

        /* Drift only the sample clock, by at most 0.4%. Both takes retain
           their own recorded engine and hydraulic sounds. */
        speed_seed=speed_seed*1664525u+1013904223u;
        const float motion=(float)(speed_seed>>8)*(1.0f/8388608.0f)-1.0f;
        drift=smooth(drift,motion,.000015f);
        recording_frame+=speed*(1.0+fminf(.004f,fmaxf(-.004f,drift)));
        if(recording_frame>=LOOP_FRAMES) recording_frame-=LOOP_FRAMES;
    }
    mix_loader(samples,count);
    mix_q52(samples,count);
    mix_truck(samples,count);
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
    const LONG model=InterlockedCompareExchange(&requested_machine,0,0);
    if ((model==30 || model==46) && !fw_complete(&fw_takes[model==46])) return 0;
    return last && now-last<500;
}

static BOOL CALLBACK start(PINIT_ONCE marker,void *parameter,void **context) {
    (void)marker;
    (void)parameter;
    (void)context;
    InitOnceExecuteOnce(&recording_once,load_recording,NULL,NULL);
    /* Keep the game mixer in charge if the custom recordings are absent. */
    if(!recording_idle || !recording_work) return TRUE;
    HANDLE thread=CreateThread(NULL,0,play,NULL,0,NULL);
    if(!thread) return FALSE;
    SetThreadPriority(thread,THREAD_PRIORITY_BELOW_NORMAL);
    CloseHandle(thread);
    return TRUE;
}

void loader_audio_update(int active,float x,float z,float lift,float tilt,float dt) {
    static float last_x,last_z,last_lift,last_tilt;
    if(!active || !isfinite(x+z+lift+tilt)) {
        InterlockedExchange64(&loader_timestamp,0);
        return;
    }
    InitOnceExecuteOnce(&loader_once,load_loader,NULL,NULL);
    if(!loader_clips[3].frames) return;
    float speed=0,arms=0,curl=0;
    if(loader_active() && dt>.00001f && dt<.25f) {
        float metres=hypotf(x-last_x,z-last_z);
        if(metres<45.f*dt) speed=fminf(1,fmaxf(0,metres/dt-.08f)*.18f);
        arms=fminf(1,fmaxf(0,fabsf(lift-last_lift)/dt-.01f)*1.8f);
        curl=fminf(1,fmaxf(0,fabsf(tilt-last_tilt)/dt-.01f)*1.3f);
    }
    last_x=x; last_z=z; last_lift=lift; last_tilt=tilt;
    InterlockedExchange(&loader_motion,(LONG)lrintf(speed*1000));
    InterlockedExchange(&loader_lift,(LONG)lrintf(arms*1000));
    InterlockedExchange(&loader_pressure,(LONG)lrintf(fmaxf(arms,curl)*1000));
    InterlockedExchange64(&loader_timestamp,(LONG64)GetTickCount64());
    InitOnceExecuteOnce(&once,start,NULL,NULL);
}

void q52_audio_update(int active,float x,float z,float lift,float tilt,float dt,int cab,float rpm) {
    InterlockedExchange(&q52cab,cab);
    InterlockedExchange(&q52rpm,isfinite(rpm)?(LONG)fminf(3000.f,fmaxf(0.f,rpm)):0);
    static float last_x,last_z,last_lift,last_tilt;
    if(!active || !isfinite(x+z+lift+tilt)) {
        InterlockedExchange64(&q52_timestamp,0);
        return;
    }
    InitOnceExecuteOnce(&q52_once,load_q52,NULL,NULL);
    if(!q52_clips[5].frames) return;
    float speed=0,arms=0,curl=0;
    if(q52_active() && dt>.00001f && dt<.25f) {
        float metres=hypotf(x-last_x,z-last_z);
        if(metres<45.f*dt) speed=fminf(1,fmaxf(0,metres/dt-.08f)*.18f);
        arms=fminf(1,fmaxf(0,fabsf(lift-last_lift)/dt-.01f)*1.8f);
        curl=fminf(1,fmaxf(0,fabsf(tilt-last_tilt)/dt-.01f)*1.3f);
    }
    last_x=x; last_z=z; last_lift=lift; last_tilt=tilt;
    InterlockedExchange(&q52_motion,(LONG)lrintf(speed*1000));
    InterlockedExchange(&q52_lift,(LONG)lrintf(arms*1000));
    InterlockedExchange(&q52_pressure,(LONG)lrintf(fmaxf(arms,curl)*1000));
    InterlockedExchange64(&q52_timestamp,(LONG64)GetTickCount64());
    InitOnceExecuteOnce(&once,start,NULL,NULL);
}

void scania_audio_update(int active,int cab,float x,float z,float dt) {
    static float last_x,last_z,previous_speed;
    if(!active) {
        InterlockedExchange64(&truck_timestamp,0);
        return;
    }
    InitOnceExecuteOnce(&truck_once,load_truck,NULL,NULL);
    if(!truck[0].frames) return;
    float speed=0,load=0;
    if(truck_active() && dt>.00001f && dt<.25f) {
        /* Ignore suspension jitter at rest and filter quantised position
           before differentiating it to drive the acceleration layer. */
        float raw=hypotf(x-last_x,z-last_z)/dt;
        if(isfinite(raw) && raw<=65)
            speed=previous_speed+(fmaxf(0,raw-.10f)-previous_speed)*dt/(.12f+dt);
        load=fminf(1,fmaxf(0,(speed-previous_speed)/dt*.2f))*fminf(1,speed);
    }
    last_x=x; last_z=z; previous_speed=speed;
    InterlockedExchange(&truck_cab,cab!=0);
    InterlockedExchange(&truck_motion,(LONG)lrintf(fminf(1,speed*.095f)*1000));
    InterlockedExchange(&truck_load,(LONG)lrintf(load*1000));
    InterlockedExchange64(&truck_timestamp,(LONG64)GetTickCount64());
    InitOnceExecuteOnce(&once,start,NULL,NULL);
}

void ec950_audio_update(float hydraulic,float slew,float track,float bucket,unsigned machine_kind,int in_cab) {
    InterlockedExchange(&requested_cab,in_cab!=0);
    InterlockedExchange(&requested_machine,(LONG)machine_kind);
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
    InterlockedExchange(&requested_machine,0);
    fw_valves(0,0);
    InterlockedExchange(&requested_hydraulic,0);
    InterlockedExchange(&requested_slew,0);
    InterlockedExchange(&requested_track,0);
    InterlockedExchange(&requested_bucket,0);
}

#ifdef EC950_AUDIO_TEST
__declspec(dllexport) double ec950_audio_test_frame(void) {
    return recording_frame;
}
__declspec(dllexport) int ec950_audio_test_recording(void) {
    InitOnceExecuteOnce(&recording_once,load_recording,NULL,NULL);
    return recording_idle!=NULL && recording_work!=NULL;
}
__declspec(dllexport) int ec950_audio_test_cab(int in_cab) {
    InterlockedExchange(&requested_cab,in_cab!=0);
    return exterior_idle!=NULL && exterior_work!=NULL;
}
__declspec(dllexport) unsigned ec950_audio_test_track(float speed) {
    InterlockedExchange(&requested_track,(LONG)lrintf(fmaxf(0,fminf(1,speed))*1000));
    return track_frames;
}
__declspec(dllexport) void ec950_audio_test_machine(unsigned kind) {
    InterlockedExchange(&requested_machine,(LONG)kind);
}
__declspec(dllexport) void ec950_audio_test_levels(float hydraulic,float slew,int active) {
    InterlockedExchange(&requested_hydraulic,(LONG)lrintf(fmaxf(0,fminf(1,hydraulic))*1000));
    InterlockedExchange(&requested_slew,(LONG)lrintf(fmaxf(0,fminf(1,slew))*1000));
    InterlockedExchange(&requested_active,active);
    InterlockedExchange64(&last_update_ms,(LONG64)GetTickCount64());
}
#endif
