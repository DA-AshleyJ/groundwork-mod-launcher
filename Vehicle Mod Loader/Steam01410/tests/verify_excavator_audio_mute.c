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
    puts("PASS production waveform: startup silence, positive work audio, 500 ms stale update fade, explicit off fade to silence.");
}
