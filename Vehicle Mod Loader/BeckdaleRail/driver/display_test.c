#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <assert.h>
static BOOL animations;
static BOOL WINAPI test_preference(UINT action,UINT arg,void* value,UINT flags){
 if(action==SPI_GETCLIENTAREAANIMATION){*(BOOL*)value=animations;return TRUE;}
 return SystemParametersInfoW(action,arg,value,flags);
}
#define SystemParametersInfoW test_preference
#define SystemParametersInfoA test_preference
#include "diesel_rail.c"
static unsigned render(int more,int emergency,int motion){
 animations=motion;
 HDC dc=CreateCompatibleDC(NULL);
 BITMAPINFO b={0};
 int h=HEIGHT+more*HELP;
 b.bmiHeader.biSize=sizeof(BITMAPINFOHEADER);b.bmiHeader.biWidth=WIDTH;b.bmiHeader.biHeight=-h;b.bmiHeader.biPlanes=1;b.bmiHeader.biBitCount=32;
 unsigned* pixels=NULL;
 HBITMAP bmp=CreateDIBSection(dc,&b,DIB_RGB_COLORS,(void**)&pixels,NULL,0);
 assert(pixels && bmp);
 HGDIOBJ old=SelectObject(dc,bmp);
 Display d={0};d.tonnes=280;d.camera=2;d.levers.direction=1;d.levers.notch=emergency?0:8;d.levers.emergency=emergency;
 paint(dc,d,more);
 GdiFlush();
 unsigned hash=5381;int letters=0;
 for(int i=0;i<WIDTH*h;i++){
  hash=hash*33+pixels[i];
  if(i>=(more?WIDTH*HEIGHT:0) && (pixels[i]&0xFFFFFF)==0xf2f6f5)letters++;
 }
 assert(letters>300);
 SelectObject(dc,old);DeleteObject(bmp);DeleteDC(dc);
 return hash;
}
int main(void){
 setup_type();
 for(int m=0;m<2;m++)for(int e=0;e<2;e++){
  unsigned a=render(m,e,FALSE),b=render(m,e,TRUE);
  assert(a==b);printf("guide %d emergency %d reduced %08x normal %08x\n",m,e,a,b);
 }
 return 0;
}
