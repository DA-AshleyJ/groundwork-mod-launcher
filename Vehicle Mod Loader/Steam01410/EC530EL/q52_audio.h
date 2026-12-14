/* The renderer owns the six cursors. The controller publishes only the
   filtered vehicle motion, implement demand and time of the last live tick. */
static ScaniaClip q52_clips[6];
static INIT_ONCE q52_once=INIT_ONCE_STATIC_INIT;
static volatile LONG64 q52_timestamp;
static volatile LONG q52_motion,q52_pressure,q52_lift;
static volatile LONG q52cab,q52rpm;
static float q52_view;
static float q52_gain,q52_power,q52_pump,q52_arms;

static BOOL CALLBACK load_q52(PINIT_ONCE marker,void *data,void **context) {
    (void)marker; (void)data; (void)context;
    wchar_t path[1024];
    DWORD n=GetModuleFileNameW(NULL,path,1024);
    if(!n || n>=1024) return TRUE;
    wchar_t *name=wcsrchr(path,L'\\');
    if(!name || wcscpy_s(name,1024-(name-path),L"\\q52.pcm")) return TRUE;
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
    if(!memcmp(raw,"GWSWLPCM",8)) {
        for(unsigned i=0;i<6;i++) {
            unsigned count;
            memcpy(&count,raw+8+i*4,4);
            if(count<RATE/10 || count>(size-offset)/2) break;
            clips[i].pcm=(const int16_t *)(raw+offset);
            clips[i].frames=count;
            offset+=2*count;
        }
    }
    if(offset!=size || !clips[5].frames) UnmapViewOfFile(raw);
    else memcpy(q52_clips,clips,sizeof clips);
    return TRUE;
}

static int q52_active(void) {
    ULONGLONG last=(ULONGLONG)InterlockedCompareExchange64(&q52_timestamp,0,0);
    return last && GetTickCount64()-last<280;
}

static void mix_q52(int16_t *out,size_t count) {
    int on=q52_active();
    if(!on && q52_gain<.00001f) return;
    const float volume=InterlockedCompareExchange(&requested_volume,0,0)*.001f;
    const float idle=InterlockedCompareExchange(&loader_idle_level,0,0)*.001f;
    const float motion=InterlockedCompareExchange(&q52_motion,0,0)*.001f;
    const float pressure=InterlockedCompareExchange(&q52_pressure,0,0)*.001f;
    const float lift=InterlockedCompareExchange(&q52_lift,0,0)*.001f;
    const float pump=InterlockedCompareExchange(&loader_pressure_level,0,0)*.001f;
    const float arms=InterlockedCompareExchange(&loader_lift_level,0,0)*.001f;
    const float rev=fminf(1.f,fmaxf(0.f,(InterlockedCompareExchange(&q52rpm,0,0)-715.f)/1130.f));
    const float target=fmaxf(rev,fmaxf(.64f*motion,.65f*pressure));
    const float view=InterlockedCompareExchange(&q52cab,0,0)?1.f:0.f;
    for(size_t i=0;i<count;i++) {
        q52_gain=smooth(q52_gain,on?.43f*volume:0,.0005f);
        q52_power=smooth(q52_power,target,target>q52_power?.00019f:.000095f);
        q52_pump=smooth(q52_pump,pressure,.00025f);
        q52_arms=smooth(q52_arms,lift,.00025f);
        float engine=idle*sqrtf(1-q52_power)*next_truck_sample(q52_clips,1.)
                    +.78f*sqrtf(q52_power)*next_truck_sample(q52_clips+1,.89+.18*q52_power);
        q52_view=smooth(q52_view,view,.00035f);
        float inside=idle*sqrtf(1-q52_power)*next_truck_sample(q52_clips+4,1.)
                    +.78f*sqrtf(q52_power)*next_truck_sample(q52_clips+5,.9+.16*q52_power);
        engine=sqrtf(1-q52_view)*engine+sqrtf(q52_view)*inside;
        float hydraulics=.37f*pump*q52_pump*next_truck_sample(q52_clips+2,1.)
                         +.46f*arms*q52_arms*next_truck_sample(q52_clips+3,1.);
        out[i]=(int16_t)lrintf(fmaxf(-32768,fminf(32767,out[i]+q52_gain*(engine+(1-.52f*q52_view)*hydraulics))));
    }
}
