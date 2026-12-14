// Train-only input and display. No global hotkeys, keyboard polling or changes to other vehicles.
enum {WIDTH=960,HEIGHT=120,HELP=146};
typedef struct {double velocity,tonnes,x,east,west;Desk levers;int route,camera;ULONGLONG stamp;int station,direct;Approach next;} Display;
static Display pub;
static SRWLOCK display_lock=SRWLOCK_INIT;
static LONG started;
static HWND game;
static WNDPROC original;
static volatile LONG stock_hidden,owned_hide;
static unsigned char consumed[256];
static int live_keys(void){
 return driver_active && GetTickCount64()-(ULONGLONG)InterlockedCompareExchange64(&last_tick,0,0)<550;
}
static void key_event(unsigned k,int down,int repeat){
 int bit=binding(k);
 if(!down){if(bit)InterlockedAnd(&held,~bit);return;}
 if(repeat)return;
 if(k==VK_F1){InterlockedXor(&hidden,1);InterlockedExchange(&guide,0);}
 else if(k==VK_F2){InterlockedXor(&guide,1);InterlockedExchange(&hidden,0);}
 else if(bit){InterlockedOr(&held,bit);InterlockedOr(&pressed,bit);}
}
#define OUR_TOGGLE (1LL<<25)
static LRESULT CALLBACK control_input(HWND hwnd,UINT msg,WPARAM k,LPARAM flags){
 if(msg==WM_KILLFOCUS || msg==WM_CANCELMODE){
  InterlockedExchange(&held,0);if(driver_active)InterlockedOr(&pressed,LOST);
  memset(consumed,0,sizeof(consumed));
 }
 if(k<256 && (msg==WM_KEYDOWN||msg==WM_KEYUP)){
  int down=msg==WM_KEYDOWN,repeat=(flags&(1LL<<30))!=0;
  if(k==VK_F1 && (flags&OUR_TOGGLE)){
   flags&=~OUR_TOGGLE;
  }else if(!down && consumed[k]){
   consumed[k]=0;key_event((unsigned)k,0,0);return 0;
  }else if(down && driver_active && (k==VK_F1||k==VK_F2||k=='V'||k=='1'||binding((unsigned)k))){
   if(!(GetKeyState(VK_CONTROL)&0x8000) && !(GetKeyState(VK_MENU)&0x8000) &&
      (live_keys()||consumed[k]||k==VK_F1||k==VK_F2)){
    consumed[k]=1;key_event((unsigned)k,1,repeat);return 0;
   }
  }else if(down && k==VK_F1 && !repeat && !driver_active)InterlockedXor(&stock_hidden,1);
  else if(down && k==VK_ESCAPE)InterlockedExchange(&guide,0);
 }
 return CallWindowProcW(original,hwnd,msg,k,flags);
}
static void toggle_game_hud(HWND window,int hide){
 LPARAM scan=1|(MapVirtualKeyW(VK_F1,MAPVK_VK_TO_VSC)<<16)|OUR_TOGGLE;
 if(hide && (owned_hide||stock_hidden))return;
 if(!hide && !owned_hide)return;
 if(PostMessageW(window,WM_KEYDOWN,VK_F1,scan)){
  InterlockedExchange(&owned_hide,hide);
  Sleep(75);
  PostMessageW(window,WM_KEYUP,VK_F1,scan|(3LL<<30));
 }
}
static Display snapshot(void){
 AcquireSRWLockShared(&display_lock);Display d=pub;ReleaseSRWLockShared(&display_lock);return d;
}
#include "paint.h"
static LRESULT CALLBACK window_proc(HWND h,UINT msg,WPARAM wp,LPARAM lp){
 if(msg==WM_NCHITTEST)return HTTRANSPARENT;
 if(msg==WM_ERASEBKGND)return 1;
 if(msg==WM_PAINT||msg==WM_PRINTCLIENT){
  RECT r; GetClientRect(h,&r);
  PAINTSTRUCT ps;
  HDC dc=msg==WM_PAINT?BeginPaint(h,&ps):(HDC)wp;
  HDC mem=CreateCompatibleDC(dc);
  int more=r.bottom*WIDTH>r.right*(HEIGHT+40);
  int hgt=HEIGHT+(more?HELP:0);
  HBITMAP bitmap=CreateCompatibleBitmap(dc,WIDTH,hgt);
  HGDIOBJ prev=SelectObject(mem,bitmap);
  paint(mem,snapshot(),more);
  SetStretchBltMode(dc,HALFTONE);SetBrushOrgEx(dc,0,0,NULL);
  if(r.right==WIDTH && r.bottom==hgt)BitBlt(dc,0,0,WIDTH,hgt,mem,0,0,SRCCOPY);
  else StretchBlt(dc,0,0,r.right,r.bottom,mem,0,0,WIDTH,hgt,SRCCOPY);
  SelectObject(mem,prev);DeleteObject(bitmap);DeleteDC(mem);
  if(msg==WM_PAINT)EndPaint(h,&ps);
  return 0;
 }
 return DefWindowProcW(h,msg,wp,lp);
}
static BOOL CALLBACK find_game(HWND h,LPARAM unused){
 DWORD id;GetWindowThreadProcessId(h,&id);RECT rc;
 if(id==GetCurrentProcessId() && IsWindowVisible(h) && GetClientRect(h,&rc) && rc.right>=640 && rc.bottom>400){
  game=h;return FALSE;
 }
 return TRUE;
}
static DWORD WINAPI desk_thread(void* unused){
 EnumWindows(find_game,0);if(!game){InterlockedExchange(&started,0);return 0;}
 HINSTANCE inst=GetModuleHandleW(NULL);
 WNDCLASSW cls={0};cls.lpfnWndProc=window_proc;cls.hInstance=inst;cls.lpszClassName=L"Beckdale66792Desk";
 if(!RegisterClassW(&cls))return 0;
 setup_type();
 HWND panel=CreateWindowExW(WS_EX_TOOLWINDOW|WS_EX_NOACTIVATE|WS_EX_TRANSPARENT,cls.lpszClassName,L"BDR driver display",WS_POPUP|WS_DISABLED,0,0,WIDTH,HEIGHT,game,NULL,inst,NULL);
 if(!panel)return 0;
 original=(WNDPROC)GetWindowLongPtrW(game,GWLP_WNDPROC);
 if(!original||!SetWindowLongPtrW(game,GWLP_WNDPROC,(LONG_PTR)control_input))return 0;

 int px=0,py=0,pw=0,ph=0;
 while(IsWindow(game)&&IsWindow(panel)){
  MSG m;while(PeekMessageW(&m,NULL,0,0,PM_REMOVE)){TranslateMessage(&m);DispatchMessageW(&m);}
  int active=driver_active!=0;
  toggle_game_hud(game,active);
  RECT rc;POINT offset={0};
  if(active && !hidden && live_keys() && !IsIconic(game) && (GetForegroundWindow()==game)
     && GetClientRect(game,&rc) && ClientToScreen(game,&offset)){
   int ww=(int)clip(rc.right-32,320,WIDTH);
   int hh=MulDiv(HEIGHT+(guide?HELP:0),ww,WIDTH);
   int x=offset.x+(rc.right-ww)/2,y=offset.y+rc.bottom-hh-20;
   if(!IsWindowVisible(panel)||x!=px||y!=py||ww!=pw||hh!=ph){
    if(SetWindowPos(panel,HWND_TOP,x,y,ww,hh,SWP_NOACTIVATE|SWP_SHOWWINDOW)){
     px=x;py=y;pw=ww;ph=hh;
    }
   }
   InvalidateRect(panel,NULL,FALSE);
  }else if(IsWindowVisible(panel))ShowWindow(panel,SW_HIDE);
  MsgWaitForMultipleObjects(0,NULL,FALSE,35,QS_ALLINPUT);
 }
 return 0;
}
static void publish(int active,int camera){
 int was=InterlockedExchange(&driver_active,active);
 if(!active && was)reset_desk();
 Display d={train.v,train.tonnes,sample(train.branch,train.s).x,chain[train.branch][690]-13.1-train.s,train.s-78,desk,train.branch,camera,GetTickCount64()};
 d.station=fabs(train.v)<.005?platform(train.branch,train.s):-1;
 d.direct=through;
 d.next=destination(train.branch,train.s,train.tonnes,train.v<0||(train.v==0&&desk.direction<0)?-1:1,through);
 AcquireSRWLockExclusive(&display_lock);pub=d;ReleaseSRWLockExclusive(&display_lock);
 if(!InterlockedCompareExchange(&started,1,0)){
  HANDLE worker=CreateThread(NULL,0,desk_thread,NULL,0,NULL);
  if(worker)CloseHandle(worker);else InterlockedExchange(&started,0);
 }
}
