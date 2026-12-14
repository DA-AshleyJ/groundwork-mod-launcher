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

/* Pump, swing, travel and bucket inputs drive the engine and hydraulic mix. */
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
static const int16_t *exterior_idle,*exterior_work;
static float exterior_mix;
static const int16_t *recording_tracks;
static unsigned track_frames;
static double recording_frame,track_frame;
static const int16_t *pressure_take,*flow_take,*release_take;
static float track_speed;
static float recording_load,recording_gain;
static const int16_t *mid_in,*mid_out;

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
    mid_in=resource_pcm(module,109,NULL);
    mid_out=resource_pcm(module,110,NULL);
    pressure_take=resource_pcm(module,106,NULL);
    flow_take=resource_pcm(module,107,NULL);
    release_take=resource_pcm(module,108,NULL);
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
#include "scania_audio.h"
#include "l120h_audio.h"

/* Run the recorded track loop from actual tread speed. Smooth both
   the rate and gain, then park the cursor in silence when stopped. */

static double pump_pos,flow_pos,spill_pos;
static float next_take(const int16_t *data,double *pos,double rate){
    unsigned i=(unsigned)*pos;
    float v=take_sample(data,i,(i+1)%LOOP_FRAMES,(float)(*pos-i));
    *pos+=rate;
    if(*pos>=LOOP_FRAMES)*pos-=LOOP_FRAMES;
    return v;
}
static double middle_pos,high_pos;
static float pilot,pump_load,oil,arm_valve,tool_valve,gravity,rotation,tail,load_memory;
static float pressure_trim=.78f,lift_trim=.82f,inside_filter,track_filter;
static volatile LONG cmd_arm,cmd_down;
void fw_valves(float arm,float down){
    InterlockedExchange(&cmd_arm,(LONG)lrintf(1000*fminf(1,fabsf(arm))));
    InterlockedExchange(&cmd_down,(LONG)lrintf(1000*fminf(1,fabsf(down))));
}
#ifdef EC950_AUDIO_TEST
__declspec(dllexport) void fw_actions(int arm,int down,int volume){
    fw_valves(arm*.001f,down*.001f);
    InterlockedExchange(&requested_volume,volume);
}
#endif
static float follow(float v,float goal,float rise,float fall){
    return smooth(v,goal,goal>v?rise:fall);
}
static float sigmoid(float x){
    x=fmaxf(0,fminf(1,x));
    return x*x*(3.f-2.f*x);
}
static float layer(const int16_t *a,const int16_t *b,double *pos,double step,float outside){
    const unsigned i=(unsigned)*pos,j=i+1==LOOP_FRAMES?0:i+1;
    const float f=(float)(*pos-i);
    float x=take_sample(a,i,j,f),y=take_sample(b,i,j,f);
    *pos+=step;
    if(*pos>=LOOP_FRAMES)*pos-=LOOP_FRAMES;
    return ((1-outside)*x+outside*y)*(1.f+1.04f*outside*(1.f-outside));
}
static float hydraulics(float demand,float crowd,float slew,float arm,float down,float exterior,float pressure,float flow) {
    if(!pressure_take || !flow_take || !release_take)return 0;
    // Valve actuation precedes pump loading. Pressure drops more slowly on release.
    arm_valve=follow(arm_valve,arm,.00031f,.00019f);
    tool_valve=follow(tool_valve,crowd,.00039f,.00021f);
    gravity=follow(gravity,down,.00038f,.00021f);
    rotation=follow(rotation,slew,.0002f,.00011f);
    pilot=follow(pilot,demand,.00044f,.00028f);
    float force=fmaxf(pilot*(1.f-.41f*gravity-.12f*tool_valve),.51f*rotation);
    pump_load=follow(pump_load,force,.000165f,.000093f);
    oil=follow(oil,fmaxf(pilot,.30f*rotation),.00021f,.00015f);
    tail=follow(tail,fmaxf(0,pump_load-fmaxf(pilot,.51f*rotation)),.00056f,.000117f);
    pressure_trim=smooth(pressure_trim,pressure,.0006f);
    lift_trim=smooth(lift_trim,flow,.0006f);
    if(oil<.00003f && pump_load<.00003f && tail<.00003f)return 0;
    float whine=next_take(pressure_take,&pump_pos,.77+.16*recording_load+.085*pump_load+.066*arm_valve+.11*tool_valve-.09*rotation);
    float valve=next_take(flow_take,&flow_pos,.73+.15*oil+.125*gravity+.08*arm_valve-.064*tool_valve);
    float release=next_take(release_take,&spill_pos,.78+.14*tail+.04*gravity);
    float a=(.71f+.15f*exterior)*pressure_trim*pump_load*whine;
    float b=(.38f+.17f*exterior)*lift_trim*oil*(.88f+.28f*gravity+.11f*arm_valve+.08f*tool_valve)*valve;
    float c=(.41f+.12f*exterior)*pressure_trim*tail*release;
    inside_filter=smooth(inside_filter,a+b+c,.184f);
    return (1-exterior)*inside_filter+exterior*(a+b+c);
}


static float track_sample(float target) {
    if(!recording_tracks || !track_frames) return 0;
    track_speed=smooth(track_speed,target,target>track_speed?.00023f:.000134f);
    if(track_speed<.0001f) {
        if(target==0) track_speed=0;
        return 0;
    }
    const unsigned frame=(unsigned)track_frame;
    const unsigned next=frame+1==track_frames?0:frame+1;
    const float sample=recording_tracks[frame]+(float)(track_frame-frame)*
                       (recording_tracks[next]-recording_tracks[frame]);
    track_frame+=.44+.56*track_speed;
    if(track_frame>=track_frames) track_frame-=track_frames;
    return .64f*track_speed*(1.5f-.5f*track_speed)*sample;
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
    if(!mid_in || !mid_out || !exterior_idle || !exterior_work || !recording_idle || !recording_work || (!active && recording_gain<.0001f)) {
        memset(samples,0,count*sizeof(*samples));
        mix_loader(samples,count);
        mix_truck(samples,count);
        return;
    }
    const float demand=(float)InterlockedCompareExchange(&requested_hydraulic,0,0)/1000.0f;
    const float swing=(float)InterlockedCompareExchange(&requested_slew,0,0)/1000.0f;
    const float track=(float)InterlockedCompareExchange(&requested_track,0,0)/1000.0f;
    const float bucket=(float)InterlockedCompareExchange(&requested_bucket,0,0)/1000.0f;
    const float volume=(float)InterlockedCompareExchange(&requested_volume,0,0)/1000.0f;
    const float pressure=(float)InterlockedCompareExchange(&loader_pressure_level,0,0)/1000.f;
    const float flow=(float)InterlockedCompareExchange(&loader_lift_level,0,0)/1000.f;
    const float arm=.001f*(float)InterlockedCompareExchange(&cmd_arm,0,0);
    const float down=.001f*(float)InterlockedCompareExchange(&cmd_down,0,0);
    float tool=fmaxf(demand,bucket);
    float lug=tool*(.71f-.23f*down-.11f*bucket-.055f*arm);
    float target=fminf(1,fmaxf(fmaxf(lug,.58f*swing),.92f*track)+.18f*fminf(tool,swing+track)+.085f*fminf(arm+bucket,tool));
    const int cab=InterlockedCompareExchange(&requested_cab,0,0)!=0;
    if(recording_gain<.0001f) exterior_mix=cab?0.0f:1.0f;
    for(size_t i=0;i<count;++i) {
        recording_gain=smooth(recording_gain,active?.43f*volume:0.0f,.00045f);
        // Hold some revs between operations instead of repeatedly restarting the idle.
        load_memory=follow(load_memory,active?target:0,.00016f,.000033f);
        recording_load=follow(recording_load,load_memory,.000097f,.000062f);
        float n=recording_load;
        exterior_mix=smooth(exterior_mix,cab?0.f:1.f,.000225f);
        float ext=sigmoid(exterior_mix);
        float m=sigmoid(n/.56f),h=sigmoid((n-.45f)/.55f);
        float lo=(1-m),hi=h,mid=m-h;
        float level=1.f/sqrtf(lo*lo+mid*mid+hi*hi);
        double rate=1+.91*n;
        float idle=layer(recording_idle,exterior_idle,&recording_frame,fmin(1.245,rate),ext);
        float body=layer(mid_in,mid_out,&middle_pos,fmax(.78,fmin(1.21,rate/1.5)),ext);
        float work=layer(recording_work,exterior_work,&high_pos,fmax(.79,rate/1.91),ext);
        float mixed=(lo*idle+mid*body+hi*work)*level;
        float wet=hydraulics(active?tool:0,active?bucket:0,active?swing:0,active?arm:0,active?down:0,ext,pressure,flow);
        float tread=track_sample(active?track:0);
        track_filter=smooth(track_filter,tread,.153f);
        float mix=mixed+wet+(.61f*(1-ext)*track_filter+ext*tread);
        float y=mix*recording_gain;
        if(fabsf(y)>26400.f)y=copysignf(26400.f+6250.f*tanhf((fabsf(y)-26400.f)/6250.f),y);
        samples[i]=(int16_t)lrintf(y);
    }


    mix_loader(samples,count);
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
    fw_valves(0,0);
    InterlockedExchange(&requested_active,0);
    InterlockedExchange(&requested_hydraulic,0);
    InterlockedExchange(&requested_slew,0);
    InterlockedExchange(&requested_track,0);
    InterlockedExchange(&requested_bucket,0);
}

#ifdef EC950_AUDIO_TEST
__declspec(dllexport) void fw_levels(int p,int l,int b) {
    InterlockedExchange(&loader_pressure_level,p);
    InterlockedExchange(&loader_lift_level,l);
    InterlockedExchange(&requested_bucket,b);
}
__declspec(dllexport) double ec950_audio_test_frame(void) {
    return recording_frame;
}
__declspec(dllexport) int ec950_audio_test_recording(void) {
    InitOnceExecuteOnce(&recording_once,load_recording,NULL,NULL);
    return recording_idle && recording_work && mid_in && mid_out && pressure_take && flow_take && release_take;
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
    InterlockedExchange(&requested_machine,kind==530?530:950);
}
__declspec(dllexport) void ec950_audio_test_levels(float hydraulic,float slew,int active) {
    InterlockedExchange(&requested_hydraulic,(LONG)lrintf(fmaxf(0,fminf(1,hydraulic))*1000));
    InterlockedExchange(&requested_slew,(LONG)lrintf(fmaxf(0,fminf(1,slew))*1000));
    InterlockedExchange(&requested_active,active);
    InterlockedExchange64(&last_update_ms,(LONG64)GetTickCount64());
}
#endif
