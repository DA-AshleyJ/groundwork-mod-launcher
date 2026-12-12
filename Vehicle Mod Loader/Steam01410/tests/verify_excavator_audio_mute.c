#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <assert.h>
#include <stdio.h>

static ULONGLONG fixture_now=1000;
static ULONGLONG WINAPI fixture_tick(void) { return fixture_now; }
#define GetTickCount64 fixture_tick
#include "../EC530EL/ec950_audio.c"

static void demand(void) {
    /* Feed the same state as the controller without opening a playback device. */
    InterlockedExchange(&requested_hydraulic,600);
    InterlockedExchange(&requested_slew,750);
    InterlockedExchange64(&last_update_ms,(LONG64)fixture_now);
    InterlockedExchange(&requested_active,1);
}
static unsigned peak(void) {
    int16_t pcm[SAMPLES];
    unsigned max=0;
    ec950_audio_render(pcm,SAMPLES);
    for(unsigned i=0;i<SAMPLES;++i) {
        unsigned n=(unsigned)abs(pcm[i]);
        if(n>max) max=n;
    }
    return max;
}
int main(void) {
    wchar_t exe[1024],profile_file[1024],expected[1024];
    assert(GetModuleFileNameW(NULL,exe,1024)>0);
    wchar_t *slash=wcsrchr(exe,L'\\');
    assert(slash);
    *slash=0;
    assert(swprintf_s(profile_file,1024,L"%ls\\save-profile.txt",exe)>0);
    HANDLE sidecar=CreateFileW(profile_file,GENERIC_WRITE,0,NULL,CREATE_ALWAYS,FILE_ATTRIBUTE_NORMAL,NULL);
    assert(sidecar!=INVALID_HANDLE_VALUE);
    const char profile[]="gws-map-123456abcdef\n";
    DWORD written=0;
    assert(WriteFile(sidecar,profile,sizeof(profile)-1,&written,NULL) && written==sizeof(profile)-1);
    CloseHandle(sidecar);
    assert(SetEnvironmentVariableW(L"APPDATA",L"C:\\GroundworkAudioTestRoaming"));
    assert(resolve_settings_path());
    assert(swprintf_s(expected,1024,L"C:\\GroundworkAudioTestRoaming\\gws-map-123456abcdef\\gws-map-123456abcdef\\config\\settings.ron")>0);
    assert(!wcscmp(settings_path,expected));
    assert(output_device("audio_output_device: None,")==WAVE_MAPPER);
    assert(output_device("audio_output_device: Some(\"no such playback device\"),")==WAVE_MAPPER);
    LONG volume=-1;
    const char *normal="sound_muted: false,\nmaster_volume: 0.25,\nvehicle_volume: 0.8,\n";
    const char *muted="sound_muted: true,\nmaster_volume: 0.25,\nvehicle_volume: 0.8,\n";
    assert(settings_volume(normal,&volume) && volume==200);
    assert(settings_volume(muted,&volume) && volume==0);
    assert(!settings_volume("sound_muted: false,\nmaster_volume: 4.0,\nvehicle_volume: 1.0,\n",&volume));
    assert(!settings_volume("sound_muted: false,\nmaster_volume: 1.0,\n",&volume));
    assert(!profile_name("../wrong-profile"));
    assert(profile_name("gws-map-1b3546c67f23"));
    /* With missing resources, no custom audio may mask the native engine. */
    demand();
    assert(start(NULL,NULL,NULL));
    assert(ec950_audio_ready()==0);
    assert(peak()==0);
    ec950_audio_off();
    /* Keep this standalone test independent of a DLL resource section. */
    static int16_t fixture[LOOP_FRAMES];
    for(unsigned i=0;i<LOOP_FRAMES;++i)
        fixture[i]=(int16_t)(((int)(i%256)-128)*96);
    recording_idle=fixture;
    recording_work=fixture;
    assert(ec950_audio_ready()==0);
    demand();
    assert(ec950_audio_ready()==0);
    InterlockedExchange(&device_ready,1);
    assert(ec950_audio_ready()==1);
    fixture_now+=500;
    assert(ec950_audio_ready()==0);
    demand();
    assert(ec950_audio_ready()==1);
    ec950_audio_off();
    assert(ec950_audio_ready()==0);
    InterlockedExchange(&device_ready,0);
    unsigned last=0;
    assert(peak()==0);
    demand();
    for(unsigned i=0;i<10;++i) last=peak();
    assert(last>1000);
    fixture_now+=499;
    assert(peak()>1000);
    ++fixture_now;
    for(unsigned i=0;i<18;++i) last=peak();
    assert(last==0);
    demand();
    assert(peak()>1000);
    ec950_audio_off();
    for(unsigned i=0;i<18;++i) last=peak();
    assert(last==0);
    /* Silence both engine takes to isolate a known optional track loop. */
    memset(fixture,0,sizeof fixture);
    demand();
    InterlockedExchange(&requested_track,1000);
    assert(peak()==0); /* Older packages without track PCM. */
    InterlockedExchange(&requested_track,0);
    const int16_t tread[]={12000,6000,-6000,-12000};
    recording_tracks=tread;
    track_frames=4;
    assert(peak()==0 && track_frame==0); /* Slew without travel. */
    InterlockedExchange(&requested_slew,0);
    InterlockedExchange(&requested_hydraulic,0);
    assert(peak()==0 && track_frame==0);
    InterlockedExchange(&requested_track,300);
    for(unsigned i=0;i<12;++i) last=peak();
    assert(last>500 && last<1800);
    const double slow=track_frame;
    int16_t sample;
    ec950_audio_render(&sample,1);
    double delta=track_frame-slow;
    if(delta<0) delta+=4;
    assert(delta>.64 && delta<.66);
    InterlockedExchange(&requested_track,1000);
    for(unsigned i=0;i<16;++i) last=peak();
    assert(last>2000);
    track_frame=3.5;
    ec950_audio_render(&sample,1);
    assert(sample==0 && track_frame>.49 && track_frame<.51); /* Interpolated seam. */
    InterlockedExchange(&requested_track,0);
    assert(peak()>0); /* Short fade, no abrupt cut. */
    for(unsigned i=0;i<16;++i) last=peak();
    assert(last==0 && track_speed==0);
    const double parked=track_frame;
    assert(peak()==0 && track_frame==parked);
    /* Distinct, constant samples make each view and gain measurable. */
    static int16_t outside[LOOP_FRAMES];
    for(unsigned i=0;i<LOOP_FRAMES;++i) {
        fixture[i]=10000;
        outside[i]=5000;
    }
    recording_load=0;
    exterior_idle=outside;
    assert(abs((int)peak()-4300)<3); /* Ignore incomplete exterior pair. */
    exterior_work=outside;
    assert(abs((int)peak()-4730)<3); /* .43 * (.8 * 10000 + .6 * 5000) */
    InterlockedExchange(&requested_cab,1);
    ec950_audio_render(&sample,1);
    assert(sample>4720 && sample<=4730);
    for(unsigned i=0;i<5;++i) last=peak();
    assert(exterior_mix==0 && abs((int)last-4300)<3);
    const int16_t constant[]={10000,10000};
    recording_tracks=constant;
    track_frames=2;
    track_frame=0;
    InterlockedExchange(&requested_track,1000);
    recording_load=1;
    for(unsigned i=0;i<16;++i) last=peak();
    assert(abs((int)last-6396)<3); /* Cabin attenuates track layer only. */
    InterlockedExchange(&requested_cab,0);
    for(unsigned i=0;i<6;++i) last=peak();
    assert(exterior_mix==1 && abs((int)last-7525)<3);
    puts("PASS cab motor, optional exterior mix, view fade and track isolation.");
    puts("PASS optional track PCM, slew at rest, speed, interpolation and stop.");
    puts("PASS profile and volume parser, master mute, production waveform fade and stale update silence.");
}
