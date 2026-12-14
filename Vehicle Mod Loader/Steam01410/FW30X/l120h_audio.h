/* The renderer owns the four cursors. The controller publishes only the
   filtered vehicle motion, implement demand and time of the last live tick. */
static ScaniaClip loader_clips[4];
static INIT_ONCE loader_once=INIT_ONCE_STATIC_INIT;
static volatile LONG64 loader_timestamp;
static volatile LONG loader_motion,loader_pressure,loader_lift;
static float loader_gain,loader_power,loader_pump,loader_arms;

static BOOL CALLBACK load_loader(PINIT_ONCE marker,void *data,void **context) {
    (void)marker; (void)data; (void)context;
    wchar_t path[1024];
    DWORD n=GetModuleFileNameW(NULL,path,1024);
    if(!n || n>=1024) return TRUE;
    wchar_t *name=wcsrchr(path,L'\\');
    if(!name || wcscpy_s(name,1024-(name-path),L"\\l120h.pcm")) return TRUE;
    HANDLE file=CreateFileW(path,GENERIC_READ,FILE_SHARE_READ,NULL,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,NULL);
    if(file==INVALID_HANDLE_VALUE) return TRUE;
    DWORD size=GetFileSize(file,NULL);
    HANDLE map=size>24 && size<=32*1024*1024?CreateFileMappingW(file,NULL,PAGE_READONLY,0,0,NULL):NULL;
    CloseHandle(file);
    if(!map) return TRUE;
    const unsigned char *raw=MapViewOfFile(map,FILE_MAP_READ,0,0,0);
    CloseHandle(map);
    if(!raw) return TRUE;
    unsigned offset=24;
    ScaniaClip clips[4]={0};
    if(!memcmp(raw,"GWSWLPCM",8)) {
        for(unsigned i=0;i<4;i++) {
            unsigned count;
            memcpy(&count,raw+8+i*4,4);
            if(count<RATE/10 || count>(size-offset)/2) break;
            clips[i].pcm=(const int16_t *)(raw+offset);
            clips[i].frames=count;
            offset+=2*count;
        }
    }
    if(offset!=size || !clips[3].frames) UnmapViewOfFile(raw);
    else memcpy(loader_clips,clips,sizeof clips);
    return TRUE;
}

static int loader_active(void) {
    ULONGLONG last=(ULONGLONG)InterlockedCompareExchange64(&loader_timestamp,0,0);
    return last && GetTickCount64()-last<280;
}

static void mix_loader(int16_t *out,size_t count) {
    int on=loader_active();
    if(!on && loader_gain<.00001f) return;
    const float volume=InterlockedCompareExchange(&requested_volume,0,0)*.001f;
    const float idle=InterlockedCompareExchange(&loader_idle_level,0,0)*.001f;
    const float motion=InterlockedCompareExchange(&loader_motion,0,0)*.001f;
    const float pressure=InterlockedCompareExchange(&loader_pressure,0,0)*.001f;
    const float lift=InterlockedCompareExchange(&loader_lift,0,0)*.001f;
    const float pump=InterlockedCompareExchange(&loader_pressure_level,0,0)*.001f;
    const float arms=InterlockedCompareExchange(&loader_lift_level,0,0)*.001f;
    const float target=fmaxf(motion,.65f*pressure);
    for(size_t i=0;i<count;i++) {
        loader_gain=smooth(loader_gain,on?.43f*volume:0,.0005f);
        loader_power=smooth(loader_power,target,target>loader_power?.00019f:.000095f);
        loader_pump=smooth(loader_pump,pressure,.00025f);
        loader_arms=smooth(loader_arms,lift,.00025f);
        float engine=idle*sqrtf(1-loader_power)*next_truck_sample(loader_clips,1.)
                    +.78f*sqrtf(loader_power)*next_truck_sample(loader_clips+1,1.);
        float hydraulics=.37f*pump*loader_pump*next_truck_sample(loader_clips+2,1.)
                         +.46f*arms*loader_arms*next_truck_sample(loader_clips+3,1.);
        out[i]=(int16_t)lrintf(fmaxf(-32768,fminf(32767,out[i]+loader_gain*(engine+hydraulics))));
    }
}
