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
    puts("PASS profile and volume parser, master mute, production waveform fade and stale update silence.");
}
