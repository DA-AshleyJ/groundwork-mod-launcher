#ifndef EC950_INSTRUMENT_H
#define EC950_INSTRUMENT_H

#include <stdlib.h>
#include <wchar.h>
#include <math.h>

/* Same sign/magnitude fields as ec530_levelling.c::publish. */
static int ec950_field(unsigned word, unsigned shift) {
    unsigned field=(word>>shift)&511;
    int magnitude=(int)(field&255);
    return (field&256)?-magnitude:magnitude;
}

static void monitor_text(HDC dc,HFONT font,int x,int y,COLORREF colour,const wchar_t *text) {
    SelectObject(dc,font);
    SetTextColor(dc,colour);
    TextOutW(dc,x,y,text,(int)wcslen(text));
}

static void monitor_line(HDC dc,int x,int y,int x2,int y2,COLORREF colour) {
    SetDCPenColor(dc,colour);
    MoveToEx(dc,x,y,NULL);
    LineTo(dc,x2,y2);
}

/* Side view of the cutting edge relative to grade. The hinge turns with the
   bucket, while the teeth move above/below the fixed target line. */
static void monitor_profile(HDC dc,int angle,int delta,int enabled,COLORREF accent) {
    const COLORREF grid=RGB(42,67,82);
    for(int x=142;x<248;x+=17) monitor_line(dc,x,31,x,84,grid);
    for(int y=37;y<84;y+=12) monitor_line(dc,133,y,248,y,grid);
    int offset=delta>24?24:delta< -24?-24:delta;
    int y=60-offset/3;
    if(enabled)
        for(int x=133;x<246;x+=8) monitor_line(dc,x,60,x+5,60,RGB(112,200,154));
    double slope=sin(angle*.0174532925199433);
    int tip=(int)lround(9*slope);
    POINT shape[]={{153,y-6-tip},{162,y-14-tip},{184,y-14},{205,y-3},
                   {224,y+tip},{187,y+tip},{168,y+4-tip},{153,y-6-tip}};
    SetDCPenColor(dc,accent);
    Polyline(dc,shape,(int)(sizeof(shape)/sizeof(shape[0])));
    monitor_line(dc,160,y-9-tip,187,y-20,accent);
    monitor_line(dc,176,y-14,185,y-20,accent);
    monitor_line(dc,186,y+tip+1,225,y+tip+1,accent);
    monitor_line(dc,225,y+tip-2,225,y+tip+2,accent);
}

/* Called by the single camera worker only when a displayed reading changes. */
static void draw_ec950_instrument(uint32_t *canvas,int payload,int angle,LONG assist,struct FwReadings reading) {
    static HDC dc;
    static HBITMAP bitmap;
    static HFONT heading,small,big;
    static uint32_t *pixels;
    if (!dc) {
        BITMAPINFO format={0};
        format.bmiHeader.biSize=sizeof(format.bmiHeader);
        format.bmiHeader.biWidth=WIDTH;
        format.bmiHeader.biHeight=-HEIGHT;
        format.bmiHeader.biPlanes=1;
        format.bmiHeader.biBitCount=32;
        format.bmiHeader.biCompression=BI_RGB;
        dc=CreateCompatibleDC(NULL);
        if (!dc) return;
        bitmap=CreateDIBSection(dc,&format,DIB_RGB_COLORS,(void **)&pixels,NULL,0);
        if (!bitmap) {DeleteDC(dc);dc=NULL;return;}
        SelectObject(dc,bitmap);
        SelectObject(dc,GetStockObject(DC_PEN));
        heading=CreateFontW(-16,0,0,0,FW_BOLD,0,0,0,DEFAULT_CHARSET,0,0,
                            ANTIALIASED_QUALITY,0,L"Segoe UI");
        small=CreateFontW(-12,0,0,0,FW_SEMIBOLD,0,0,0,DEFAULT_CHARSET,0,0,
                          ANTIALIASED_QUALITY,0,L"Segoe UI");
        big=CreateFontW(-24,0,0,0,FW_BOLD,0,0,0,DEFAULT_CHARSET,0,0,
                        ANTIALIASED_QUALITY,0,L"Consolas");
        SetBkMode(dc,TRANSPARENT);
    }
    const COLORREF rule=RGB(56,82,99),text=RGB(235,246,252),label=RGB(171,199,215);
    static const wchar_t *const states[]={L"OFF",L"READY",L"GRADE HOLD",L"MANUAL",
        L"RECALLING",L"REACH LIMIT",L"STANDBY",L"ANGLE SAVED"};
    unsigned state=((unsigned)assist>>18)&7;
    int delta=ec950_field((unsigned)assist,9);
    int saved=ec950_field((unsigned)assist,21);
    int edge=ec950_field((unsigned)assist,0);
    COLORREF status=state==5?RGB(255,180,70):state==2?RGB(121,231,168):RGB(142,211,246);
    RECT surface={0,0,WIDTH,HEIGHT};
    SetDCBrushColor(dc,RGB(16,30,40));
    FillRect(dc,&surface,(HBRUSH)GetStockObject(DC_BRUSH));
    const COLORREF gold=RGB(255,181,78);
    if (reading.model) {
        monitor_text(dc,heading,9,4,text,reading.model==30?L"FW30X":L"FW46X");
        monitor_text(dc,heading,135,4,gold,reading.page==1?L"LOAD   2/3":reading.page==2?L"REAR   3/3":L"GRADE  1/3");
        monitor_line(dc,8,25,247,25,rule);
    } else {
        monitor_text(dc,heading,10,4,text,L"GRADE");
        monitor_text(dc,small,198,7,label,L"X96");
        monitor_line(dc,9,26,247,26,rule);
    }
    if(reading.page==1){
        wchar_t s[48];
        monitor_text(dc,small,9,30,label,L"BUCKET");
        monitor_text(dc,small,131,30,label,L"EST. MASS");
        swprintf_s(s,48,L"%.2f m\x00b3",reading.litres*.001);
        monitor_text(dc,big,8,44,text,s);
        swprintf_s(s,48,L"%.2f t",reading.litres*reading.density*.000001);
        monitor_text(dc,big,130,44,gold,s);
        monitor_line(dc,8,72,247,72,rule);
        monitor_text(dc,small,9,77,label,L"SHIFT DISCHARGE");
        swprintf_s(s,48,L"%.2f m\x00b3   %.2f t",reading.dropped_l*.001,reading.kg*.001);
        monitor_text(dc,heading,9,92,text,s);
        swprintf_s(s,48,L"+/-    %d kg/m\x00b3",reading.density);
        monitor_text(dc,heading,9,113,gold,s);
        monitor_line(dc,8,134,247,134,rule);
        monitor_text(dc,small,9,138,label,L"*  NEXT SCREEN       SHIFT+8");
    } else {
        monitor_line(dc,128,31,128,130,rule);
        monitor_line(dc,9,81,247,81,rule);
        monitor_line(dc,9,133,247,133,rule);
        monitor_text(dc,small,10,30,label,L"CUTTING EDGE");
        monitor_text(dc,small,10,84,label,L"BUCKET ANGLE");
        monitor_text(dc,small,139,84,label,L"SAVED ANGLE");
        wchar_t value[32];
        swprintf_s(value,sizeof(value)/sizeof(value[0]),L"%+d cm",delta);
        monitor_text(dc,big,14,46,state?status:text,state?value:L"-- cm");
        monitor_profile(dc,angle,delta,state!=0,RGB(175,226,245));
        swprintf_s(value,sizeof(value)/sizeof(value[0]),L"%d\x00b0",edge);
        monitor_text(dc,big,14,100,text,value);
        swprintf_s(value,sizeof(value)/sizeof(value[0]),L"%d\x00b0",saved);
        monitor_text(dc,big,141,100,state?text:label,state?value:L"--");
        monitor_text(dc,small,10,137,status,states[state]);
        swprintf_s(value,sizeof(value)/sizeof(value[0]),L"LOAD  %d.%d m\x00b3",payload/10,payload%10);
        monitor_text(dc,small,101,137,text,value);
        if(reading.model) monitor_text(dc,small,199,137,gold,L"* NEXT");
        else monitor_text(dc,small,204,137,label,L"Ctrl+M");
    }
    GdiFlush();
    for (unsigned i=0;i<WIDTH*HEIGHT;++i) {
        uint32_t bgra=pixels[i];
        canvas[i]=0xff000000|(bgra&0x00ff00)|((bgra&255)<<16)|((bgra>>16)&255);
    }
}
#endif
