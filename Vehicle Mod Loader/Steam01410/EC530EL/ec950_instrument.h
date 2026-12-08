#ifndef EC950_INSTRUMENT_H
#define EC950_INSTRUMENT_H

/* The simulator tick publishes Dig Assist status alongside native bucket load. */
static void draw_ec950_instrument(uint32_t *canvas,int payload,int angle,LONG assist) {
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
        heading=CreateFontW(-17,0,0,0,FW_BOLD,0,0,0,DEFAULT_CHARSET,0,0,
                            ANTIALIASED_QUALITY,0,L"Segoe UI");
        small=CreateFontW(-12,0,0,0,FW_NORMAL,0,0,0,DEFAULT_CHARSET,0,0,
                          ANTIALIASED_QUALITY,0,L"Segoe UI");
        big=CreateFontW(-27,0,0,0,FW_BOLD,0,0,0,DEFAULT_CHARSET,0,0,
                        ANTIALIASED_QUALITY,0,L"Consolas");
        SetBkMode(dc,TRANSPARENT);
    }

    HBRUSH border=CreateSolidBrush(RGB(53,78,92));
    RECT surface={0,0,WIDTH,HEIGHT}, frame={5,5,251,155};
    RECT top_rule={14,34,242,35}, bottom_rule={14,118,242,119};
    HBRUSH background=CreateSolidBrush(RGB(17,30,38));
    FillRect(dc,&surface,background);
    FrameRect(dc,&frame,border);
    FillRect(dc,&top_rule,border);
    FillRect(dc,&bottom_rule,border);
    DeleteObject(background);
    DeleteObject(border);

    SelectObject(dc,heading);
    SetTextColor(dc,RGB(217,237,245));
    TextOutW(dc,13,9,L"BUCKET MONITOR",14);
    SelectObject(dc,small);
    SetTextColor(dc,RGB(171,195,207));
    TextOutW(dc,204,14,L"EC950EL",7);
    TextOutW(dc,14,46,L"BUCKET LOAD",11);
    TextOutW(dc,137,46,L"BUCKET ANGLE",12);
    static const wchar_t *const states[]={L"ASSIST OFF",L"GRADE READY",L"HOLDING GRADE",
        L"MANUAL OVERRIDE",L"RETURN TO DIG",L"REACH LIMIT",L"STANDBY",L"ANGLE SAVED"};
    unsigned state=((unsigned)assist>>18)&7;
    int delta=((unsigned)assist>>9)&511;
    if (delta&256) delta=-(delta&255);
    else delta&=255;
    TextOutW(dc,14,126,states[state],(int)wcslen(states[state]));
    wchar_t grade[24];
    int grade_length=swprintf_s(grade,sizeof(grade)/sizeof(grade[0]),L"%+d cm",delta);
    if(state && grade_length>0) TextOutW(dc,178,126,grade,grade_length);

    SelectObject(dc,big);
    SetTextColor(dc,RGB(233,245,250));
    wchar_t load_label[16],angle_label[16];
    int load_length=swprintf_s(load_label,sizeof(load_label)/sizeof(load_label[0]),L"%d.%d m\x00B3",payload/10,payload%10);
    int angle_length=swprintf_s(angle_label,sizeof(angle_label)/sizeof(angle_label[0]),L"%d\x00B0",angle);
    if (load_length>0) TextOutW(dc,14,69,load_label,load_length);
    if (angle_length>0) TextOutW(dc,137,69,angle_label,angle_length);
    GdiFlush();

    for (unsigned i=0;i<WIDTH*HEIGHT;++i) {
        uint32_t bgra=pixels[i];
        canvas[i]=0xff000000|(bgra&0x00ff00)|((bgra&255)<<16)|((bgra>>16)&255);
    }
}
#endif
