#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <assert.h>
#include <stdio.h>

static BOOL focused=TRUE;
static unsigned starts,stops,current_kind;
static float current_hydraulic,current_slew,current_track,current_bucket;
static HWND WINAPI fixture_foreground(void) { return focused?(HWND)(UINT_PTR)1:NULL; }
static DWORD WINAPI fixture_window_process(HWND window,LPDWORD process) {
    (void)window;
    *process=GetCurrentProcessId();
    return 1;
}
static SHORT WINAPI fixture_key(int key) { (void)key; return 0; }
#define GetForegroundWindow fixture_foreground
#define GetWindowThreadProcessId fixture_window_process
#define GetAsyncKeyState fixture_key
#define EC530_MIRRORS
#include "../EC530EL/ec530_levelling.c"

void ec950_audio_update(float hydraulic,float slew,float track,float bucket,unsigned kind) {
    ++starts; current_hydraulic=hydraulic; current_slew=slew;
    current_track=track; current_bucket=bucket; current_kind=kind;
}
void ec950_audio_off(void) { ++stops; current_hydraulic=current_slew=0; }
void ec530_panel_toggle(HWND w,volatile LONG *s,int m) { (void)w; (void)s; (void)m; }
LONG ec530_panel_take_command(void) { return 0; }
BOOL ec530_panel_visible(void) { return FALSE; }
void ec530_panel_hide(void) {}
void ec530_panel_watch_keys(HWND w) { (void)w; }
BOOL ec530_panel_take_hotkey(void) { return FALSE; }
void ec530_mirror_sample(const unsigned char *a,const unsigned char *b,unsigned c) {
    (void)a; (void)b; (void)c;
}
void ec950_camera_sample(const unsigned char *a,const unsigned char *b,const struct RearCamera *c) {
    (void)a; (void)b; (void)c;
}
void ec950_assist_sample(LONG status) { (void)status; }

static unsigned char context[0x4000], machine[0x620], input[INPUT_BYTES], scratch[INPUT_BYTES], analog[0x48];
static union { struct Control control; unsigned char bytes[0x700]; } state;
static struct { struct CameraConfig camera; struct DigRig rig; } config;
static void set_id(const char *name) {
    const uint64_t len=strlen(name);
    memcpy(machine+8,&name,sizeof name);
    memcpy(machine+16,&len,sizeof len);
}
static void set_actions(void) {
    const void *leaf=analog;
    const unsigned short count=4;
    const float demand[4]={.6f,1.f,.4f,.75f};
    memcpy(input+ANALOG_ROOT,&leaf,sizeof leaf);
    memcpy(analog+0x36,&count,sizeof count);
    memcpy(analog+8,demand,sizeof demand);
    analog[0x38]=BOOM_UP;
    analog[0x39]=PANEL_BUTTON;
    analog[0x3a]=CURL;
    analog[0x3b]=9;
}
static void tick(const void *controls) {
    ec530_input_with_cameras(context,controls,&state.control,scratch,0,.033f,NULL,&config.camera);
}
int main(void) {
    const void *fleet=machine;
    const uint64_t one=1;
    memcpy(context+0x2e50,&fleet,sizeof fleet);
    memcpy(context+0x2e58,&one,sizeof one);
    machine[0x616]=25;
    config.camera.ec530_enabled=1;
    config.rig=released_rig;
    set_id("runtime-spawn-0-volvo-ec530el");
    ec530_input(context,input,&state.control,scratch,0,.033f);
    assert(starts==1 && current_kind==530 && stops==0 && current_hydraulic==0 && current_slew==0);
    set_actions();
    tick(input);
    assert(starts==2 && current_kind==530 && stops==0 && current_hydraulic==.6f && current_slew==.75f);
    focused=FALSE;
    tick(input);
    assert(starts==3 && stops==0 && current_hydraulic==.6f && current_slew==.75f);
    focused=TRUE;
    context[0x100c]=1; /* Not running in-world (menu/free mode). */
    tick(input);
    assert(starts==3 && stops==1);
    context[0x100c]=0;
    tick(NULL);
    assert(starts==3 && stops==2);
    set_id("runtime-spawn-1-volvo-ec950el");
    tick(input);
    assert(starts==4 && current_kind==950 && stops==2 && current_hydraulic==.6f && current_slew==.75f);
    focused=FALSE; /* The existing EC950 has always updated regardless of foreground. */
    tick(input);
    assert(starts==5 && current_kind==950 && stops==2);
    focused=TRUE;
    config.rig.version=0;
    tick(input);
    assert(starts==5 && stops==3);
    config.rig=released_rig;
    set_id("runtime-spawn-2-man-hooklift");
    tick(input);
    assert(starts==5 && stops==4);
    set_id("runtime-spawn-0-volvo-ec530el");
    config.camera.ec530_enabled=0;
    tick(input);
    assert(starts==5 && stops==5);
    config.camera.ec530_enabled=1;
    tick(input);
    const float x=.04f;
    memcpy(machine+0x594,&x,sizeof x);
    tick(input);
    if (!(current_track>.5f && current_bucket==.4f))
        fprintf(stderr,"track %.3f bucket %.3f starts %u stops %u\n",
                current_track,current_bucket,starts,stops);
    assert(current_track>.5f && current_bucket==.4f);
    puts("PASS EC530 standalone/fleet and EC950 audio routing, neutral and working controls, menu/seat loss, invalid rig, disabled EC530.");
}
