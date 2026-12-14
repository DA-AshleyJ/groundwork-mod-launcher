#define WIN32_LEAN_AND_MEAN
#include "cab_panel.h"
#include <wchar.h>
#include <stdlib.h>

#define W 616
#define H 380
#define SHOW_PANEL (WM_APP+40)
#define HIDE_PANEL (WM_APP+41)
enum Button {SET_GRADE=101,SAVE_ANGLE,SWITCH_GRADE,RETURN_DIG,CLOSE_SCREEN};

static const COLORREF bg=RGB(18,29,39), card=RGB(24,41,53), edge=RGB(60,82,95);
static const COLORREF ink=RGB(230,241,245), dim=RGB(164,187,198), cyan=RGB(118,214,239);
static const wchar_t *const labels[]={L"Set grade",L"Save bucket angle",L"Grade assist on / off",L"Return to Dig",L"Close display"};
static const wchar_t *const states[]={L"OFF",L"READY",L"GRADE HOLD",L"MANUAL",L"RECALLING",L"REACH LIMIT",L"STANDBY",L"ANGLE SAVED"};
static HWND game,screen;
static HANDLE thread;
static volatile LONG commands,shown,pointer_key;
static HHOOK input_hook;
static HWND input_window;
static volatile LONG *panel_snapshot;
static volatile LONG panel_ec950;
static HFONT title_font,label_font,number_font,button_font;
static LONG previous_word=-1;
static RECT previous_clip;
static BOOL previous_clip_valid;

static void fill(HDC dc,RECT r,COLORREF colour) {
    HBRUSH brush=CreateSolidBrush(colour);
    FillRect(dc,&r,brush);
    DeleteObject(brush);
}

static void text(HDC dc,int x,int y,const wchar_t *value,HFONT font,COLORREF colour) {
    HGDIOBJ old=SelectObject(dc,font);
    SetBkMode(dc,TRANSPARENT);
    SetTextColor(dc,colour);
    TextOutW(dc,x,y,value,(int)wcslen(value));
    SelectObject(dc,old);
}

static void line(HDC dc,int x0,int y0,int x1,int y1,COLORREF colour,int weight) {
    HPEN pen=CreatePen(PS_SOLID,weight,colour);
    HGDIOBJ old=SelectObject(dc,pen);
    MoveToEx(dc,x0,y0,NULL);
    LineTo(dc,x1,y1);
    SelectObject(dc,old);
    DeleteObject(pen);
}

static LONG sample(void) {
    return panel_snapshot?InterlockedCompareExchange(panel_snapshot,0,0):0;
}

static int signed_field(unsigned field) {
    return (field&256)?-(int)(field&255):(int)(field&255);
}

static void paint(HDC target) {
    HDC dc=CreateCompatibleDC(target);
    HBITMAP bitmap=CreateCompatibleBitmap(target,W,H);
    HGDIOBJ saved=SelectObject(dc,bitmap);
    unsigned word=(unsigned)sample(), status=(word>>18)&7;
    int grade=signed_field(word>>9), current=signed_field(word), saved_angle=signed_field(word>>21);
    wchar_t value[80];
    fill(dc,(RECT){0,0,W,H},bg);
    fill(dc,(RECT){0,0,W,3},cyan);
    text(dc,23,20,L"Grade control",title_font,ink);
    text(dc,25,54,panel_ec950==30?L"FW30X  /  ACTIVE CONTROL":
                  panel_ec950==46?L"FW46X  /  ACTIVE CONTROL":
                  panel_ec950?L"X96  /  ACTIVE CONTROL":L"X54  /  ACTIVE CONTROL",label_font,dim);
    text(dc,410,29,states[status],button_font,status==5?RGB(247,172,125):cyan);
    fill(dc,(RECT){24,90,263,226},card);
    text(dc,40,103,L"CUTTING EDGE TO GRADE",label_font,dim);
    if (status) swprintf_s(value,_countof(value),L"%+d cm",grade);
    else wcscpy_s(value,_countof(value),L"\x2014 cm");
    text(dc,39,125,value,number_font,ink);
    swprintf_s(value,_countof(value),L"Bucket angle  %d deg",current);
    text(dc,41,183,value,label_font,ink);
    if (status) {
        swprintf_s(value,_countof(value),L"Saved angle   %d deg",saved_angle);
        text(dc,41,202,value,label_font,dim);
    }
    fill(dc,(RECT){277,90,593,226},card);
    for (int y=113;y<222;y+=22) line(dc,289,y,582,y,RGB(37,59,73),1);
    for (int x=307;x<582;x+=33) line(dc,x,100,x,218,RGB(37,59,73),1);
    line(dc,289,160,582,160,RGB(95,175,137),2);
    line(dc,327,180,370,180,dim,3);
    line(dc,349,177,375,134,dim,3);
    line(dc,375,134,425,119,dim,3);
    int offset=grade>48?48:grade< -48?-48:grade;
    int tool=160-offset;
    line(dc,425,119,493,tool-5,dim,3);
    line(dc,493,tool-5,515,tool,cyan,4);
    line(dc,515,tool,543,tool,cyan,3);
    text(dc,292,199,L"Target grade",label_font,dim);
    text(dc,24,348,(panel_ec950==30 || panel_ec950==46)?L"Esc   Back to cab       * / Shift+8   Next screen       +/-   Density":L"Esc or Ctrl+M returns to the cab",label_font,dim);
    BitBlt(target,0,0,W,H,dc,0,0,SRCCOPY);
    SelectObject(dc,saved);
    DeleteObject(bitmap);
    DeleteDC(dc);
}

static void draw_button(const DRAWITEMSTRUCT *item) {
    BOOL pressed=(item->itemState&ODS_SELECTED)!=0, focus=(item->itemState&ODS_FOCUS)!=0;
    RECT r=item->rcItem;
    fill(item->hDC,r,focus?cyan:edge);
    InflateRect(&r,-1,-1);
    fill(item->hDC,r,pressed?RGB(44,87,105):(item->CtlID==SET_GRADE?RGB(31,64,78):card));
    HGDIOBJ old=SelectObject(item->hDC,button_font);
    SetBkMode(item->hDC,TRANSPARENT);
    SetTextColor(item->hDC,ink);
    DrawTextW(item->hDC,labels[item->CtlID-SET_GRADE],-1,&r,DT_CENTER|DT_VCENTER|DT_SINGLELINE);
    SelectObject(item->hDC,old);
}

static void close_panel(HWND window) {
    if (!InterlockedExchange(&shown,0)) return;
    ShowWindow(window,SW_HIDE);
    if (IsWindow(game)) {
        SetForegroundWindow(game);
        if (previous_clip_valid) ClipCursor(&previous_clip);
    }
}

static void show_panel(HWND window) {
    RECT r;
    if (!IsWindow(game) || !GetWindowRect(game,&r)) return;
    int x=r.left+((r.right-r.left)-W)/2, y=r.top+((r.bottom-r.top)-H)/2;
    previous_clip_valid=GetClipCursor(&previous_clip);
    InterlockedExchange(&shown,1);
    SetWindowPos(window,HWND_TOP,x,y,W,H,SWP_SHOWWINDOW);
    SetForegroundWindow(window);
    ClipCursor(NULL);
    SetCursor(LoadCursorW(NULL,MAKEINTRESOURCEW(32512)));
    SetCursorPos(x+W/2,y+H/2);
    InvalidateRect(window,NULL,FALSE);
}

static HFONT font(int height,int weight) {
    return CreateFontW(height,0,0,0,weight,FALSE,FALSE,FALSE,DEFAULT_CHARSET,0,0,CLEARTYPE_QUALITY,0,L"Bahnschrift");
}

static LRESULT CALLBACK panel_proc(HWND window,UINT message,WPARAM wparam,LPARAM lparam) {
    switch(message) {
    case WM_CREATE: {
        static const RECT buttons[]={{24,244,300,282},{315,244,592,282},{24,291,300,329},
                                     {315,291,592,329},{469,339,592,369}};
        title_font=font(-29,FW_SEMIBOLD);
        label_font=font(-14,FW_NORMAL);
        number_font=font(-42,FW_SEMIBOLD);
        button_font=font(-16,FW_SEMIBOLD);
        for (int i=0;i<5;++i) {
            RECT r=buttons[i];
            CreateWindowW(L"BUTTON",labels[i],WS_CHILD|WS_VISIBLE|WS_TABSTOP|BS_OWNERDRAW,
                          r.left,r.top,r.right-r.left,r.bottom-r.top,window,(HMENU)(INT_PTR)(SET_GRADE+i),NULL,NULL);
        }
        SetTimer(window,1,85,NULL);
        return 0;
    }
    case WM_TIMER:
        if (ec530_panel_visible()) {
            LONG word=sample();
            if (!IsWindow(game)) { DestroyWindow(window); return 0; }
            if (GetForegroundWindow()==window) ClipCursor(NULL);
            if (word!=previous_word) {
                previous_word=word;
                InvalidateRect(window,NULL,FALSE);
            }
        }
        return 0;
    case WM_ERASEBKGND:
        return 1;
    case WM_PAINT: {
        PAINTSTRUCT ps;
        HDC dc=BeginPaint(window,&ps);
        paint(dc);
        EndPaint(window,&ps);
        return 0;
    }
    case WM_DRAWITEM:
        draw_button((const DRAWITEMSTRUCT *)lparam);
        return TRUE;
    case WM_SETCURSOR:
        SetCursor(LoadCursorW(NULL,MAKEINTRESOURCEW(32512)));
        return TRUE;
    case WM_COMMAND:
        if (HIWORD(wparam)==BN_CLICKED) {
            const unsigned id=LOWORD(wparam);
            if (id>=SET_GRADE && id<=RETURN_DIG) {
                InterlockedOr(&commands,1L<<(id-SET_GRADE));
                if (id==RETURN_DIG) close_panel(window);
            } else if (id==CLOSE_SCREEN) close_panel(window);
        }
        return 0;
    case SHOW_PANEL:
        if (ec530_panel_visible()) close_panel(window);
        else show_panel(window);
        return 0;
    case WM_CLOSE:
    case HIDE_PANEL:
        close_panel(window);
        return 0;
    case WM_DESTROY:
        KillTimer(window,1);
        DeleteObject(title_font);
        DeleteObject(label_font);
        DeleteObject(number_font);
        DeleteObject(button_font);
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProcW(window,message,wparam,lparam);
}

static DWORD WINAPI run_panel(void *unused) {
    (void)unused;
    HINSTANCE instance=GetModuleHandleW(NULL);
    WNDCLASSW cls={0};
    cls.hInstance=instance;
    cls.lpszClassName=L"EC530EL.ActiveControl";
    cls.lpfnWndProc=panel_proc;
    cls.hCursor=LoadCursorW(NULL,MAKEINTRESOURCEW(32512));
    RegisterClassW(&cls);
    HWND window=CreateWindowExW(WS_EX_TOOLWINDOW,cls.lpszClassName,L"Grade control",
                                 WS_POPUP|WS_CLIPCHILDREN,0,0,W,H,game,NULL,instance,NULL);
    if (!window) return 0;
    InterlockedExchangePointer((void *volatile *)&screen,window);
    show_panel(window);
    MSG msg;
    while (GetMessageW(&msg,NULL,0,0)>0) {
        if ((msg.message==WM_KEYDOWN || msg.message==WM_SYSKEYDOWN) &&
            (msg.wParam==VK_ESCAPE || (msg.wParam=='M' && (GetKeyState(VK_CONTROL)&0x8000)))) {
            close_panel(window);
            continue;
        }
        if (!IsDialogMessageW(window,&msg)) {
            TranslateMessage(&msg);
            DispatchMessageW(&msg);
        }
    }
    InterlockedExchangePointer((void *volatile *)&screen,NULL);
    return 0;
}

void ec530_panel_toggle(HWND game_window,volatile LONG *snapshot,int ec950) {
    HWND window=InterlockedCompareExchangePointer((void *volatile *)&screen,NULL,NULL);
    if (window) {
        PostMessageW(window,SHOW_PANEL,0,0);
        return;
    }
    if (thread && WaitForSingleObject(thread,0)!=WAIT_OBJECT_0) return;
    if (thread) CloseHandle(thread);
    game=game_window;
    panel_snapshot=snapshot;
    InterlockedExchange(&panel_ec950,ec950);
    thread=CreateThread(NULL,0,run_panel,NULL,0,NULL);
}

void ec530_panel_hide(void) {
    HWND window=InterlockedCompareExchangePointer((void *volatile *)&screen,NULL,NULL);
    if (window && ec530_panel_visible()) PostMessageW(window,HIDE_PANEL,0,0);
}

LONG ec530_panel_take_command(void) { return InterlockedExchange(&commands,0); }
BOOL ec530_panel_visible(void) { return InterlockedCompareExchange(&shown,0,0)!=0; }

/* Observe only the simulator window's message queue. A short keypress can
   start and end between physics ticks, so latch Ctrl+M until the next tick. */
static LRESULT CALLBACK game_message(int code,WPARAM type,LPARAM payload) {
    if (code==HC_ACTION && type==PM_REMOVE) {
        const MSG *m=(const MSG *)payload;
        if (m->hwnd==input_window && m->message==WM_KEYDOWN && m->wParam=='M'
                && !(m->lParam & (1L<<30)) && (GetKeyState(VK_CONTROL)&0x8000))
            InterlockedExchange(&pointer_key,1);
    }
    return CallNextHookEx(NULL,code,type,payload);
}

void ec530_panel_watch_keys(HWND game_window) {
    if (input_hook || !game_window) return;
    DWORD pid=0;
    DWORD thread_id=GetWindowThreadProcessId(game_window,&pid);
    if (pid!=GetCurrentProcessId() || !thread_id) return;
    input_window=game_window;
    input_hook=SetWindowsHookExW(WH_GETMESSAGE,game_message,NULL,thread_id);
}

BOOL ec530_panel_take_hotkey(void) { return InterlockedExchange(&pointer_key,0)!=0; }
