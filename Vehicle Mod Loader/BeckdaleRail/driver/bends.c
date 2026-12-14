#include "diesel_rail.c"
#include <assert.h>
int main(void){
 build_chain();
 double off=0,old=0,now=0,worst=0;
 int framesN=0,repeat=0;
 for(int b=0;b<2;b++)for(int i=1;i<690;i++){
  double z=chain[b][i];
  double jump=fabs(sample(b,z-.00001).a-sample(b,z+.00001).a);
  old=fmax(old,fabs(atan(railZ[b][i+1]-railZ[b][i])-atan(railZ[b][i]-railZ[b][i-1])));
  now=fmax(now,jump);
  for(int j=0;j<50;j++){
   double u=j/50.,s=z+u*(chain[b][i+1]-z);
   Point p=sample(b,s);off=fmax(off,fabs(p.z-(railZ[b][i]+(railZ[b][i+1]-railZ[b][i])*u)));
  }
 }
 printf("angular discontinuity radians %.8f -> %.8f, max rail deviation %.6f m\n",old,now,off);
 assert(now<.00001 && off<.003);
 for(int b=0;b<2;b++) for(int speed=-12;speed<=12;speed+=24)for(int hz=60;hz<=120;hz+=60){
  motion=(Motion){0};double dt=1./30.;
  Train last={at_x(b,speed>0?-258:321),speed,280,b,0};
  double start=last.s,prev=start;
  for(int tick=0;tick<1400;tick++){
   Train next=last;next.s+=dt*speed;motion_step(last,next,dt,tick*dt);
   for(int i=0;i<hz/30;i++){
    double t=tick*dt+i/(double)hz;
    double ss=displayed_s(next,t);
    if(i)repeat++;
    if(framesN&& (tick||i))worst=fmax(worst,fabs(ss-prev-speed/(double)hz));
    assert(fabs(ss-(start+t*speed))<.000001);
    Point p[45];double d[45]={0};formation(b,ss,p,d);
    for(int k=15;k<37;k++)assert(fabs(p[k].z-sample(b,d[k]).z)<.00001);
    for(int k=41;k<45;k++)assert(d[k]>1&&d[k]<2.5);
    prev=ss;framesN++;
   }last=next;
  }
  last.v=0;assert(displayed_s(last,100)==last.s);
 }
 printf("PASS %d positions, %d former repeat frames; 60/120 Hz, both directions, peak step error %.8f m\n",framesN,repeat,worst);
 assert(worst<1e-6);
}
