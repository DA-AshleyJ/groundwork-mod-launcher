#include <stdio.h>
#include <stdarg.h>
struct Q52Reading {
 float speed,rpm,load,tipped,tonnes;
 int cab,level;
};
static SRWLOCK read_lock=SRWLOCK_INIT;
static struct Q52Reading input_q52;
static volatile LONG bulk=1876;
__declspec(dllexport) void Q52Page(int action){
 if(!action) InterlockedExchange(&q52_page,(q52_page+1)%3);
 else if(q52_page==1){
  LONG d=bulk;
  if(d==1876)d=action>0?1900:1850;else d+=action*50;
  if(d>=250&&d<=3500) InterlockedExchange(&bulk,d);
 }
}
void q52stats(const unsigned char*ctx,const unsigned char*m){
 static const unsigned char *prev;
 static float last,discharged,tonnes;
 static ULONGLONG sample;
 struct Q52Reading a={0};
 if(m){
  a.cab=ctx[0x31b3]==2;a.level=m[0x441]==1;
  a.speed=at(m,0x5b4)*2.2369363f;
  a.rpm=at(m,0x3b0);
  a.load=fmaxf(0,fminf(99,at(m,0x5e8)));
  if(m==prev&&a.load<last){discharged+=last-a.load;tonnes+=(last-a.load)*bulk*.001f;}
  a.tonnes=tonnes;
  a.tipped=discharged;
  last=a.load;
  ULONGLONG now=GetTickCount64();
  if(a.cab && now>=sample){ec950_camera_sample(ctx,m,&q52_rear);sample=now+39;}
 }
 prev=m;
 AcquireSRWLockExclusive(&read_lock);input_q52=a;ReleaseSRWLockExclusive(&read_lock);
}
#define NIGHT RGB(11,24,32)
#define PALE RGB(235,246,248)
#define AMBER RGB(255,184,36)
#define GREYBLUE RGB(151,191,204)
#define TEAL RGB(75,222,193)
#define FIELD RGB(28,50,62)
static HDC lcd;
static uint32_t *bits_q52;
static HFONT fonts_q52[90];
static void block_q52(int x,int y,int w,int h,COLORREF c){
 RECT r={x,y,x+w,y+h};
 SetDCBrushColor(lcd,c);FillRect(lcd,&r,(HBRUSH)GetStockObject(DC_BRUSH));
}
static void word_q52(int x,int y,int size,COLORREF c,int right,const char*fmt,...){
 char t[64];va_list ap;va_start(ap,fmt);
 vsnprintf(t,sizeof t,fmt,ap);va_end(ap);
 if(!fonts_q52[size]) fonts_q52[size]=CreateFontA(-size,0,0,0,FW_BOLD,0,0,0,ANSI_CHARSET,OUT_DEFAULT_PRECIS,CLIP_DEFAULT_PRECIS,ANTIALIASED_QUALITY,DEFAULT_PITCH,"Arial");
 SelectObject(lcd,fonts_q52[size]);SetTextColor(lcd,c);
 SetTextAlign(lcd,right?TA_RIGHT|TA_TOP:TA_LEFT|TA_TOP);
 TextOutA(lcd,x,y,t,(int)strlen(t));
}
static void page_q52(uint32_t*out,struct Q52Reading a,int page,int density){
 if(!lcd){
  BITMAPINFO info={0};info.bmiHeader.biSize=sizeof(BITMAPINFOHEADER);
  info.bmiHeader.biWidth=WIDTH;info.bmiHeader.biHeight=-HEIGHT;
  info.bmiHeader.biPlanes=1;info.bmiHeader.biBitCount=32;
  lcd=CreateCompatibleDC(NULL);
  HBITMAP bm=CreateDIBSection(lcd,&info,DIB_RGB_COLORS,(void**)&bits_q52,NULL,0);
  if(!lcd||!bm){if(lcd)DeleteDC(lcd);lcd=NULL;return;}
  SelectObject(lcd,bm);SetBkMode(lcd,TRANSPARENT);
 }
 float payload=a.load*density*.001f,fill=fminf(1,a.load/6.2f);
 block_q52(0,0,256,160,NIGHT);
 block_q52(0,0,256,27,FIELD);
 word_q52(8,3,18,PALE,0,page?"LOAD  /  EST.":"DUNFELL  Q52");
 if(a.level&&!page)word_q52(175,6,13,TEAL,1,"FLAT");
 for(int i=0;i<3;i++)block_q52(184+21*i,11,16,5,i==page?AMBER:GREYBLUE);
 if(!page){
  word_q52(103,20,78,PALE,1,"%.0f",fabsf(a.speed));
  word_q52(110,41,19,GREYBLUE,0,"MPH");
  word_q52(111,67,22,TEAL,0,"%c",a.speed<-.18f?'R':a.speed>.18f?'F':'N');
  word_q52(247,35,31,PALE,1,"%.0f",a.rpm);
  word_q52(245,69,18,GREYBLUE,1,"RPM");
  for(int i=0;i<24;i++) block_q52(9+i*10,96,8,8,(i+.5f)*2000/24<a.rpm?(i<21?TEAL:AMBER):FIELD);
  word_q52(9,112,16,GREYBLUE,0,"BUCKET");
  word_q52(247,109,21,PALE,1,"%.2f m\xb3    %.0f%%",a.load,fill*100);
  block_q52(9,138,238,12,FIELD);block_q52(9,138,(int)roundf(238*fill),12,fill>.95f?AMBER:TEAL);
 }else{
  word_q52(9,30,16,GREYBLUE,0,"GROSS");
  word_q52(137,30,16,GREYBLUE,0,"PAYLOAD");
  word_q52(8,47,31,PALE,0,"%.2f t",51.35f+payload);
  word_q52(136,47,31,AMBER,0,"%.2f t",payload);
  block_q52(9,85,238,2,FIELD);
  word_q52(9,91,17,GREYBLUE,0,"FREE");
  word_q52(248,89,20,PALE,1,"%.2f m\xb3",fmaxf(0,6.2f-a.load));
  word_q52(9,113,17,GREYBLUE,0,"SHIFT");
  word_q52(248,112,18,PALE,1,"%.1f t   %.1f m\xb3",a.tonnes,a.tipped);
  block_q52(0,136,256,24,FIELD);
  word_q52(9,138,16,TEAL,0,"+/-   DENSITY");
  word_q52(248,138,16,TEAL,1,"%d kg/m\xb3",density);
 }
 GdiFlush();
 for(int i=0;i<WIDTH*HEIGHT;i++){
  uint32_t q=bits_q52[i];out[i]=0xff000000u|((q&255)<<16)|(q&0xff00)|((q>>16)&255);
 }
}
static void guide_q52(uint32_t*out){
 // Projection of the two sides of the loader on level ground.
 for(int k=0;k<2;k++){
  for(int i=0;i<=500;i++){
   float z=1.5f+.012f*i,depth=.8384f*z+.545f*2.92f;
   int x=128+(k?1:-1)*(int)roundf(72.727f*1.78f/depth);
   int y=80-(int)roundf(72.727f*(.545f*z-.8384f*2.92f)/depth);
   uint32_t c=i<75?0xff4047ff:i<210?0xff2cc7ff:0xff8de357;
   for(int dx=0;dx<((i%125)<3?10:2);dx++)for(int dy=0;dy<2;dy++)
    out[(y+dy)*WIDTH+x+(k?-dx:dx)]=c;
  }
 }
}
__declspec(dllexport) void q52_display(uint32_t *instrument,uint32_t *rear,volatile LONG *frame,uint32_t *mirrors){
 static unsigned lastserial;
 static int lastpage=-1,lastdensity;
 static ULONGLONG refresh;
 static struct Q52Reading prior;
 struct Q52Reading a;
 if(!TryAcquireSRWLockShared(&read_lock))return;
 a=input_q52;ReleaseSRWLockShared(&read_lock);
 if(!a.cab||!instrument||!frame)return;
 int page=(int)q52_page,density=(int)bulk;
 ULONGLONG now=GetTickCount64();
 int paint=(lastpage!=page||lastdensity!=density|| (now>=refresh&&memcmp(&a,&prior,sizeof a)));
 (void)rear;
 if(!TryAcquireSRWLockShared(&completed_lock))return;
 const struct Frame *latest=&completed[active_buffer];
 int own=latest->rear_camera==&q52_rear;
 int fresh=own&&latest->serial!=lastserial;
 if(fresh&&mirrors){
  memcpy(mirrors,latest->images[1],sizeof(latest->images[1]));
  memcpy(mirrors+WIDTH*HEIGHT,latest->images[3],sizeof(latest->images[3]));
  lastserial=latest->serial;
  InterlockedExchange(frame+1,latest->render_us);
 }
 if(page==2&&(!own||!latest->rear_serial)){
  ReleaseSRWLockShared(&completed_lock);
  return;
 }
 if(page==2&&(fresh||paint)){
  // Mirror the feed so a hazard by the operator's left wheel appears on the left.
  for(int y=0;y<HEIGHT;y++)for(int x=0;x<WIDTH;x++)
    instrument[y*WIDTH+x]=latest->images[2][y*WIDTH+WIDTH-1-x];
 }
 ReleaseSRWLockShared(&completed_lock);
 if(!fresh&&!paint)return;
 if(page==2)guide_q52(instrument);
 else if(paint)page_q52(instrument,a,page,density);
 if(paint){prior=a;refresh=now+70;}
 lastpage=page;lastdensity=density;
 InterlockedIncrement(frame);
}
