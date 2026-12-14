#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <mmsystem.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>

#define RATE 48000
#define SAMPLES 768
#define BUFFERS 3
#define LOOP_FRAMES (24*RATE)
static volatile LONG requested_active,requested_volume,idle_level=700,rolling_level=760,device_ready;
static volatile LONG64 last_update_ms;
static ULONGLONG last_settings_check_ms;
static wchar_t settings_path[1024];
static INIT_ONCE once=INIT_ONCE_STATIC_INIT,recording_once=INIT_ONCE_STATIC_INIT;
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
            if(!isfinite(parsed) || end==value || parsed<0.0f || parsed>1.0f) return 0;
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
    float rolling=.76f;
    setting_float(text,"track_volume",&rolling);
    InterlockedExchange(&rolling_level,(LONG)lrintf(rolling*1000));
    float idle=.7f;
    int no_idle=0;
    setting_float(text,"idle_volume",&idle);
    setting_bool(text,"idle_sound_muted",&no_idle);
    InterlockedExchange(&idle_level,no_idle?0:(LONG)lrintf(idle*1000));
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

