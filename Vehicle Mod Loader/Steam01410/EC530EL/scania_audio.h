/* Six independent, uninterrupted cursors. Each view keeps advancing even
   when inaudible, so camera swaps and throttle changes never restart a loop. */
typedef struct {
    const int16_t *pcm;
    unsigned frames;
    double cursor;
} ScaniaClip;
static ScaniaClip truck[6];
static INIT_ONCE truck_once=INIT_ONCE_STATIC_INIT;
static volatile LONG truck_cab,truck_motion,truck_load;
static volatile LONG64 truck_timestamp;
static float truck_gain,truck_view,truck_speed,truck_demand;
static BOOL CALLBACK load_truck(PINIT_ONCE once_arg,void *data,void **context) {
    (void)once_arg; (void)data; (void)context;
    wchar_t path[1024];
    DWORD n=GetModuleFileNameW(NULL,path,1024);
    if(!n || n>=1024) return TRUE;
    wchar_t *name=wcsrchr(path,L'\\');
    if(!name || wcscpy_s(name,1024-(name-path),L"\\scania-v8.pcm")) return TRUE;
    HANDLE file=CreateFileW(path,GENERIC_READ,FILE_SHARE_READ,NULL,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,NULL);
    if(file==INVALID_HANDLE_VALUE) return TRUE;
    DWORD size=GetFileSize(file,NULL);
    HANDLE map=size>32 && size<=32*1024*1024?CreateFileMappingW(file,NULL,PAGE_READONLY,0,0,NULL):NULL;
    CloseHandle(file);
    if(!map) return TRUE;
    const unsigned char *raw=MapViewOfFile(map,FILE_MAP_READ,0,0,0);
    CloseHandle(map);
    if(!raw) return TRUE;
    unsigned offset=32;
    ScaniaClip clips[6]={0};
    if(!memcmp(raw,"GWSV8PCM",8)) {
        for(unsigned i=0;i<6;i++) {
            unsigned count;
            memcpy(&count,raw+8+i*4,4);
            if(count<RATE || count>(size-offset)/2) break;
            clips[i].pcm=(const int16_t *)(raw+offset);
            clips[i].frames=count;
            offset+=2*count;
        }
    }
    if(offset!=size || !clips[5].frames) UnmapViewOfFile(raw);
    else memcpy(truck,clips,sizeof truck);
    return TRUE;
}

static int truck_active(void) {
    ULONGLONG last=(ULONGLONG)InterlockedCompareExchange64(&truck_timestamp,0,0);
    return last && GetTickCount64()-last<280;
}

__declspec(dllexport) int scania_audio_ready(void) {
    /* Existing callback ABI, discriminator 1 for Scania, 2 for L120H, 3 for Q52. */
    if(!InterlockedCompareExchange(&device_ready,0,0)) return 0;
    return truck_active()?1:(loader_active()?2:(q52_active()?3:0));
}

static float next_truck_sample(ScaniaClip *clip,double step) {
    unsigned i=(unsigned)clip->cursor;
    float sample=take_sample(clip->pcm,i,i+1==clip->frames?0:i+1,(float)(clip->cursor-i));
    clip->cursor+=step;
    if(clip->cursor>=clip->frames) clip->cursor-=clip->frames;
    return sample;
}

static void mix_truck(int16_t *out,size_t count) {
    const int on=truck_active();
    if(!on && truck_gain<.00001f) return;
    const float volume=(float)InterlockedCompareExchange(&requested_volume,0,0)*.001f;
    const float view=(float)InterlockedCompareExchange(&truck_cab,0,0);
    const float moving=(float)InterlockedCompareExchange(&truck_motion,0,0)*.001f;
    const float load=(float)InterlockedCompareExchange(&truck_load,0,0)*.001f;
    if(truck_gain<.00001f) truck_view=view;
    for(size_t j=0;j<count;j++) {
        truck_gain=smooth(truck_gain,on?.52f*volume:0,.00038f);
        truck_view=smooth(truck_view,view,.00026f);
        truck_speed=smooth(truck_speed,moving,moving>truck_speed?.00013f:.000075f);
        truck_demand=smooth(truck_demand,load,load>truck_demand?.00016f:.00008f);
        const float power=fmaxf(truck_speed,truck_demand);
        const float travel=fminf(1,2.5f*power);
        const float accel=fminf(1,fmaxf(0,(power-.4f)*1.6666667f));
        const float w0=sqrtf(1-travel),w1=sqrtf(travel*(1-accel)),w2=sqrtf(travel*accel);
        const double speed=.97+.09*power;
        float mix=0;
        for(int k=0;k<2;++k) {
            ScaniaClip *clips=truck+3*k;
            float idle=next_truck_sample(clips,1.);
            float rolling=next_truck_sample(clips+1,speed);
            float pulling=next_truck_sample(clips+2,speed);
            mix+=(idle*w0+rolling*w1+pulling*w2)*sqrtf(k?truck_view:1-truck_view);
        }
        out[j]=(int16_t)lrintf(fminf(32767,fmaxf(-32768,out[j]+mix*truck_gain)));
    }
}
