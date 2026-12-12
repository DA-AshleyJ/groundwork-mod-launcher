/* Windows native test for the exact pixels sent to the EC950EL cab screen. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdint.h>
#include <stdio.h>
#include <assert.h>
#define WIDTH 256
#define HEIGHT 160
#include "../EC530EL/ec950_instrument.h"

static uint32_t canvas[WIDTH*HEIGHT], baseline[WIDTH*HEIGHT];

static int changed(int x0,int y0,int x1,int y1) {
    int n=0;
    for(int y=y0;y<y1;y++)for(int x=x0;x<x1;x++)
        n+=canvas[y*WIDTH+x]!=baseline[y*WIDTH+x];
    return n;
}

int main(void) {
    assert(ec950_field(256|37,0)==-37);
    assert(ec950_field((256|255)<<9,9)==-255);
    assert(ec950_field((256|89)<<21,21)==-89);
    draw_ec950_instrument(baseline,0,60,31|256);
    DWORD objects=GetGuiResources(GetCurrentProcess(),GR_GDIOBJECTS);
    for(int s=0;s<80;s++) {
        LONG assist=42|256|((256|12)<<9)|((s%8)<<18)|((256|35)<<21);
        draw_ec950_instrument(canvas,39,-106,assist);
        if(s%8) {
            assert(changed(10,46,122,79)>10);
            assert(changed(135,100,248,131)>10);
        }
        assert(changed(10,100,122,131)>10);
        assert(changed(132,31,248,80)>10);
        assert(changed(98,135,202,156)>10);
        for(int i=0;i<WIDTH*HEIGHT;i++) assert((canvas[i]>>24)==255);
    }
    assert(GetGuiResources(GetCurrentProcess(),GR_GDIOBJECTS)==objects);
    draw_ec950_instrument(canvas,39,-106,42|256|((256|12)<<9)|(2<<18)|((256|35)<<21));
    FILE *file=NULL;
    assert(!fopen_s(&file,"ec950-instrument.rgba","wb"));
    assert(fwrite(canvas,1,sizeof(canvas),file)==sizeof(canvas));
    assert(!fclose(file));
    puts("PASS EC950 grade, angles, profile, bucket load, eight states and stable GDI usage");
    return 0;
}
