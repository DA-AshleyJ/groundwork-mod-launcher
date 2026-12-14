#include <algorithm>
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <windowsx.h>
#include <array>
#include <cstring>
#include <mutex>
#include "cab_profile.h"

namespace {
using namespace cab;
std::mutex gate;
Profile profile;
HWND game=nullptr;
WNDPROC original=nullptr;
ULONGLONG lastFrame=0, savedUntil=0, hintUntil=0;
std::array<bool,256> consumed{};
std::wstring ini;
bool started=false;
uintptr_t selected=0;

uintptr_t readWord(const unsigned char* src) {
    uintptr_t v;
    memcpy(&v,src,sizeof v);
    return v;
}

std::wstring wide(const std::string& s) { return {s.begin(),s.end()}; }

std::wstring path() {
    wchar_t root[MAX_PATH]{};
    DWORD n=GetEnvironmentVariableW(L"LOCALAPPDATA",root,MAX_PATH);
    if (!n || n>=MAX_PATH) return {};
    std::wstring dir=std::wstring(root)+L"\\Groundwork Cab Camera";
    if(!CreateDirectoryW(dir.c_str(),nullptr) && GetLastError()!=ERROR_ALREADY_EXISTS) return {};
    return dir+L"\\Profiles.ini";
}

Values load(const std::string& key) {
    wchar_t data[96]{};
    if(ini.empty()) return {};
    auto count=GetPrivateProfileStringW(L"Cab",wide(key).c_str(),L"",data,96,ini.c_str());
    if(count>=95) return {};
    std::string line;
    for(DWORD i=0;i<count;++i) {
        if(data[i]>127) return {};
        line+=static_cast<char>(data[i]);
    }
    return Values::parse(line);
}

void save() {
    if(ini.empty()) ini=path();
    bool ok=!ini.empty() && WritePrivateProfileStringW(L"Cab",wide(profile.key).c_str(),
                                wide(profile.current.encode()).c_str(),ini.c_str());
    profile.commit(ok);
    savedUntil=ok?GetTickCount64()+1400:0;
}

bool live(ULONGLONG now) { return !profile.key.empty() && now-lastFrame<400; }

bool fellward(const std::string &id) {
    return id=="mod-fellward-f30x" || id=="mod-fellward-f46x";
}

bool editKey(unsigned k,bool shift,bool repeat) {
    if(!profile.editing && (profile.key=="mod-dunfell-q52" || fellward(profile.key)) &&
       (k==VK_MULTIPLY || (shift&&k=='8') || k==VK_ADD || k==VK_SUBTRACT)) {
        auto dll=GetModuleHandleW(L"ec530_levelling.dll");
        if(!dll)return false;
        auto symbol=GetProcAddress(dll,fellward(profile.key)?"FwScreenKey":"Q52Page");
        void (*page)(int)=nullptr;
        memcpy(&page,&symbol,sizeof(page));
        if(!page)return false;
        if(!repeat)page(k==VK_ADD?1:k==VK_SUBTRACT?-1:0);
        hintUntil=0;
        return true;
    }
    if (k=='C' && shift) {
        if(!repeat) {
            if(profile.editing) save();
            else { profile.editing=true; savedUntil=0; }
        }
        return true;
    }
    if(!profile.editing) return false;
    Values& v=profile.current;
    const int step=shift?5:1;
    switch(k) {
        case VK_LEFT: v.right=std::max(-80,v.right-step); break;
        case VK_RIGHT: v.right=std::min(80,v.right+step); break;
        case VK_UP: v.forward=std::min(100,v.forward+step); break;
        case VK_DOWN: v.forward=std::max(-100,v.forward-step); break;
        case VK_PRIOR: v.height=std::min(80,v.height+step); break;
        case VK_NEXT: v.height=std::max(-80,v.height-step); break;
        case VK_OEM_MINUS: case VK_SUBTRACT: profile.zoom(-step); break;
        case VK_OEM_PLUS: case VK_ADD: profile.zoom(step); break;
        case VK_HOME: v={}; break;
        case VK_BACK: profile.cancel(); break;
        case VK_RETURN: if(!repeat) save(); break;
        default: return false;
    }
    return true;
}

// Only the game's own window receives this procedure. Never register global keys.
LRESULT CALLBACK input(HWND h,UINT msg,WPARAM k,LPARAM flags) {
    WNDPROC next;
    {
        std::lock_guard<std::mutex> lock(gate);
        next=original;
        if(msg==WM_KILLFOCUS) {
            profile.cancel();
            consumed.fill(false);
        }
        if(k<256 && (msg==WM_KEYDOWN || msg==WM_KEYUP)) {
            bool repeat=(flags&(1LL<<30))!=0;
            if(msg==WM_KEYUP && consumed[k]) {
                consumed[k]=false;
                return 0;
            }
            if(msg==WM_KEYDOWN && repeat && consumed[k] && (k=='C'||!profile.editing)) return 0;
            if(msg==WM_KEYDOWN && GetForegroundWindow()==h && live(GetTickCount64()) &&
               !(GetKeyState(VK_CONTROL)&0x8000) && !(GetKeyState(VK_MENU)&0x8000) &&
               editKey((unsigned)k,(GetKeyState(VK_SHIFT)&0x8000)!=0,repeat)) {
                consumed[k]=true;
                return 0;
            }
        }
    }
    return CallWindowProcW(next,h,msg,k,flags);
}

bool operatorSeat(const void* world, const void* record) {
    using Query = int (*)(const void*, const void*);
    auto panel = GetModuleHandleW(L"GroundworkCranePanel.dll");
    if(!panel) return false;
    auto symbol = GetProcAddress(panel, "GroundworkCraneOperatorSelected");
    Query query = nullptr;
    static_assert(sizeof(symbol)==sizeof(query));
    memcpy(&query, &symbol, sizeof(query));
    return query && query(world,record);
}

std::wstring label(const std::string& id) {
    if(id=="mod-liebherr-ltm1050") return L"C54 driver";
    if(id=="mod-liebherr-ltm1050-operator") return L"C54 operator";
    if(id.rfind("stock-",0)==0) return L"Stock vehicle "+wide(id.substr(6));
    if(id=="mod-man8") return L"Tarwick Hooklift";
    if(id=="mod-johndeere50g") return L"Fellward F06";
    if(id=="mod-volvo-ec530el") return L"Dunfell X54";
    if(id=="mod-volvo-ec950el") return L"Dunfell X96";
    if(id=="mod-volvo-ewr130e") return L"Dunfell W14";
    if(id=="mod-fellward-f30x") return L"Fellward FW30X";
    if(id=="mod-fellward-f46x") return L"Fellward FW46X";
    if(id=="mod-dunfell-q52") return L"Dunfell Q52";
    if(id=="mod-volvo-l120h") return L"Dunfell Q19";
    if(id=="mod-man-hooklift") return L"Tarwick Hooklift";
    if(id=="mod-scania-xt-6x4") return L"Rookden R48 6x4";
    if(id=="mod-dada-low-loader") return L"Redmere Low Loader";
    auto name=wide(id.substr(4));
    for(auto& c:name) c=c==L'-'?L' ':towupper(c);
    return name;
}

constexpr int width=346, height=250;
constexpr COLORREF white=RGB(245,246,241), muted=RGB(186,198,201), amber=RGB(255,190,65);
void fill(HDC dc,int x,int y,int w,int h,COLORREF colour) {
    RECT r{x,y,x+w,y+h};
    SetDCBrushColor(dc,colour);
    FillRect(dc,&r,(HBRUSH)GetStockObject(DC_BRUSH));
}
void text(HDC dc,int x,int y,int w,const std::wstring& s,COLORREF colour,UINT align=DT_LEFT) {
    RECT r{x,y,x+w,y+26};
    SetTextColor(dc,colour);
    DrawTextW(dc,s.c_str(),-1,&r,DT_SINGLELINE|DT_NOPREFIX|DT_END_ELLIPSIS|align);
}
std::wstring cm(int n) { return (n>0?L"+":L"")+std::to_wstring(n)+L" cm"; }

LRESULT CALLBACK panel(HWND h,UINT msg,WPARAM w,LPARAM l) {
    if(msg==WM_NCHITTEST) return HTTRANSPARENT;
    if(msg!=WM_PAINT) return DefWindowProcW(h,msg,w,l);
    Profile p;
    { std::lock_guard<std::mutex> lock(gate); p=profile; }
    PAINTSTRUCT ps;
    HDC screen=BeginPaint(h,&ps);
    HDC dc=CreateCompatibleDC(screen);
    auto bitmap=CreateCompatibleBitmap(screen,width,height);
    auto prev=SelectObject(dc,bitmap);
    fill(dc,0,0,width,height,RGB(23,31,35));
    fill(dc,0,0,4,height,amber);
    SetBkMode(dc,TRANSPARENT);
    HFONT font=CreateFontW(-16,0,0,0,FW_MEDIUM,0,0,0,DEFAULT_CHARSET,0,0,CLEARTYPE_QUALITY,0,L"Segoe UI");
    HFONT bold=CreateFontW(-18,0,0,0,FW_BOLD,0,0,0,DEFAULT_CHARSET,0,0,CLEARTYPE_QUALITY,0,L"Segoe UI");
    auto old=SelectObject(dc,bold);
    text(dc,18,11,164,p.editing?L"Cab camera":L"Profile saved",amber);
    SelectObject(dc,font);
    text(dc,152,13,176,label(p.key),white,DT_RIGHT);
    if(p.editing) {
        auto v=p.current;
        fill(dc,16,44,width-32,1,RGB(68,80,83));
        auto row=[&](int y,const wchar_t* keys,const wchar_t* name,std::wstring value) {
            text(dc,18,y,102,keys,muted);
            text(dc,120,y,128,name,white);
            text(dc,250,y,78,value,amber,DT_RIGHT);
        };
        row(54,L"\u2190   \u2192",L"Left / right",cm(v.right));
        row(84,L"\u2193   \u2191",L"Back / forward",cm(v.forward));
        row(114,L"PgDn  PgUp",L"Height",cm(v.height));
        row(144,L"\u2212   +",L"Field of view",std::to_wstring(v.degrees?v.degrees:p.native)+L"\u00b0");
        fill(dc,16,176,width-32,1,RGB(68,80,83));
        text(dc,18,187,312,p.failed?L"Save failed. Check Profiles.ini":L"Shift   \u00d75 step      Home   Reset",p.failed?amber:muted);
        text(dc,18,215,312,L"Enter   Save          Backspace   Cancel",white);
    }
    BitBlt(screen,0,0,width,height,dc,0,0,SRCCOPY);
    SelectObject(dc,old); SelectObject(dc,prev);
    DeleteObject(font); DeleteObject(bold); DeleteObject(bitmap); DeleteDC(dc);
    EndPaint(h,&ps);
    return 0;
}

// Brief cab-entry hint. Layout uses only client dimensions.
static int legendPitch(HWND target,POINT &pt){
    RECT r{};
    if(!GetClientRect(target,&r)||r.bottom<360||r.right<480||IsIconic(target))return 0;
    const int pitch=std::clamp<int>(r.bottom*34/800,28,54);
    pt={pitch*38/34, std::max<LONG>(10,r.bottom-pitch*368/34)};
    return ClientToScreen(target,&pt)?pitch:0;
}
static void legend(HWND tip,bool visible){
    static POINT last{};static int lastPitch=0;
    POINT pt{};
    int pitch=visible?legendPitch(game,pt):0;
    if(!pitch){if(lastPitch)ShowWindow(tip,SW_HIDE);lastPitch=0;return;}
    if(pt.x==last.x&&pt.y==last.y&&lastPitch==pitch)return;
    last=pt;lastPitch=pitch;
    auto sc=[=](int n){return (n*pitch+17)/34;};
    int w=sc(193),h=sc(28);
    BITMAPINFO bi{};bi.bmiHeader.biSize=sizeof(BITMAPINFOHEADER);
    bi.bmiHeader.biWidth=w;bi.bmiHeader.biHeight=-h;bi.bmiHeader.biPlanes=1;bi.bmiHeader.biBitCount=32;
    HDC dc=CreateCompatibleDC(nullptr);void *bits=nullptr;
    auto bm=CreateDIBSection(dc,&bi,DIB_RGB_COLORS,&bits,nullptr,0);
    if(!bm){DeleteDC(dc);return;}
    auto old=SelectObject(dc,bm);
    SetBkMode(dc,TRANSPARENT);
    SelectObject(dc,GetStockObject(NULL_PEN));SelectObject(dc,GetStockObject(DC_BRUSH));
    SetDCBrushColor(dc,RGB(243,243,243));
    RoundRect(dc,0,0,sc(28),h,sc(14),sc(14));
    auto font=CreateFontW(-sc(14),0,0,0,FW_NORMAL,0,0,0,DEFAULT_CHARSET,0,0,ANTIALIASED_QUALITY,0,L"Segoe UI");
    auto key=CreateFontW(-sc(21),0,0,0,FW_SEMIBOLD,0,0,0,DEFAULT_CHARSET,0,0,ANTIALIASED_QUALITY,0,L"Segoe UI");
    auto prev=SelectObject(dc,key);
    RECT cap{0,sc(3),sc(27),h+sc(4)};
    SetTextColor(dc,RGB(22,22,22));DrawTextW(dc,L"*",1,&cap,DT_SINGLELINE|DT_CENTER|DT_VCENTER);
    SelectObject(dc,font);
    RECT label{sc(33),0,w,h};
    SetTextColor(dc,RGB(255,255,255));DrawTextW(dc,L"Cycle cab screen",-1,&label,DT_SINGLELINE|DT_VCENTER);
    GdiFlush();
    auto pix=static_cast<DWORD*>(bits);
    for(int y=0;y<h;y++)for(int x=0;x<w;x++){
        auto &v=pix[y*w+x];
        if(x<sc(28)){if(v&0xffffff)v|=0xff000000;continue;}
        unsigned a=v&255;
        v=(std::min(255u,105u+a)<<24)|((a*239/255)*0x10101);
        if(!a)v=0;
    }
    // A one-pixel shadow keeps the label legible against snow and sky.
    for(int y=h-1;y>0;y--)for(int x=w-1;x>sc(30);x--)
        if(!pix[y*w+x]&&(pix[(y-1)*w+x-1]&255))pix[y*w+x]=0x85000000;
    SIZE size{w,h};POINT zero{};BLENDFUNCTION blend{AC_SRC_OVER,0,255,AC_SRC_ALPHA};
    UpdateLayeredWindow(tip,nullptr,&pt,&size,dc,&zero,0,&blend,ULW_ALPHA);
    SetWindowPos(tip,HWND_TOPMOST,pt.x,pt.y,w,h,SWP_NOACTIVATE|SWP_SHOWWINDOW);
    SelectObject(dc,prev);SelectObject(dc,old);
    DeleteObject(key);DeleteObject(font);DeleteObject(bm);DeleteDC(dc);
}

DWORD WINAPI hud(void*) {
    WNDCLASSW wc{};
    wc.hInstance=GetModuleHandleW(nullptr); wc.lpfnWndProc=panel;
    wc.lpszClassName=L"GroundworkCabPreview";
    if(!RegisterClassW(&wc)) return 1;
    HWND h=CreateWindowExW(WS_EX_NOACTIVATE|WS_EX_TOOLWINDOW|WS_EX_TRANSPARENT|WS_EX_LAYERED,
        wc.lpszClassName,L"Cab camera",WS_POPUP,0,0,width,height,nullptr,nullptr,wc.hInstance,nullptr);
    if(!h) return 1;
    SetLayeredWindowAttributes(h,0,248,LWA_ALPHA);
    auto tip=CreateWindowExW(WS_EX_NOACTIVATE|WS_EX_TOOLWINDOW|WS_EX_TRANSPARENT|WS_EX_LAYERED,
        L"STATIC",L"Cab screen control",WS_POPUP,0,0,1,1,nullptr,nullptr,wc.hInstance,nullptr);
    ULONGLONG nextPoll=0;
    std::string previous;
    while(IsWindow(game)) {
        MSG msg;
        while(PeekMessageW(&msg,nullptr,0,0,PM_REMOVE)) DispatchMessageW(&msg);
        bool visible, editing, hint;
        std::string state;
        {
            std::lock_guard<std::mutex> lock(gate);
            auto now=GetTickCount64();
            if(!live(now)) profile.cancel();
            editing=profile.editing;
            hint=live(now)&&now<hintUntil&&!editing&&(profile.key=="mod-dunfell-q52"||fellward(profile.key))&&GetForegroundWindow()==game;
            visible=live(now) && (editing||savedUntil>now) && GetForegroundWindow()==game;
            if(visible) state=profile.key+profile.current.encode()+std::to_string(profile.native)
                               +(editing?"open":"saved")+(profile.failed?"error":"");
        }
        if(visible) {
            RECT r{}; GetClientRect(game,&r);
            POINT pt{std::max(0L,r.right-width-22L),std::max(10L,(r.bottom-height)/2)};
            ClientToScreen(game,&pt);
            SetWindowPos(h,HWND_TOPMOST,pt.x,pt.y,width,editing?height:46,SWP_NOACTIVATE|SWP_SHOWWINDOW);
            if(state!=previous) InvalidateRect(h,nullptr,FALSE);
        } else if(IsWindowVisible(h)) ShowWindow(h,SW_HIDE);
        if(tip&&(!hint||GetTickCount64()>=nextPoll)){
            legend(tip,hint);nextPoll=GetTickCount64()+180;
        }
        previous=state;
        MsgWaitForMultipleObjects(0,nullptr,FALSE,visible?32:80,QS_ALLINPUT);
    }
    if(tip) DestroyWindow(tip);
    DestroyWindow(h);
    return 0;
}

void attach() {
    HWND h=GetForegroundWindow();
    DWORD pid=0;
    if(!h || !GetWindowThreadProcessId(h,&pid) || pid!=GetCurrentProcessId() || !IsWindowUnicode(h)) return;
    original=(WNDPROC)SetWindowLongPtrW(h,GWLP_WNDPROC,(LONG_PTR)input);
    if(!original) return;
    game=h;
    HANDLE thread=CreateThread(nullptr,0,hud,nullptr,0,nullptr);
    if(thread) CloseHandle(thread);
    started=true;
}
} // namespace

extern "C" __declspec(dllexport) void CabCamera(const unsigned char* world,
        const unsigned char* record, float* value, unsigned lens) {
    if(!world || !record || !value || world[0x100c] || world[0x31b3]!=2) return;
    auto fleet=readWord(world+0x2e50), count=readWord(world+0x2e58);
    auto address=reinterpret_cast<uintptr_t>(record);
    if(!fleet || address<fleet || (address-fleet)%0x620 || (address-fleet)/0x620>=count) return;
    std::lock_guard<std::mutex> lock(gate);
    if(lens) {
        if(selected==address) profile.fov(*value);
        return;
    }
    if(!started) attach();
    auto id=reinterpret_cast<const char*>(readWord(record+8));
    auto len=readWord(record+16);
    auto key=model(record[0x616],id && len && len<=128?std::string_view(id,len):std::string_view());
    if(key=="mod-liebherr-ltm1050" && operatorSeat(world,record)) key+="-operator";
    const auto now=GetTickCount64();
    if((key=="mod-dunfell-q52"||fellward(key))&&(key!=profile.key||selected!=address||!live(now)))
        hintUntil=now+6500;
    if(key!=profile.key) {
        if(ini.empty()) ini=path();
        Values fallback=load(key);
        if(key=="mod-dunfell-q52" && fallback.encode()=="0 0 0 0")fallback=Values{1,-7,-14,94};
        profile.select(key,fallback);
        savedUntil=0;
    } else if(selected!=address || !live(now)) {
        profile.cancel();
        savedUntil=0;
    }
    selected=address;
    lastFrame=now;
    profile.current.move(value);
}
