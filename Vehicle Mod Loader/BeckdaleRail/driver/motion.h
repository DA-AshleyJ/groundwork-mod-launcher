// Presentation only. All access under visual_lock. Use distance along the
// rails so bogies, couplings, wheels and cab eyes stay on the same curve.
typedef struct { double start,end,epoch,period; int branch; } Motion;
static Motion motion;
static double motion_now(void){
 LARGE_INTEGER n,f;QueryPerformanceFrequency(&f);QueryPerformanceCounter(&n);
 return (double)n.QuadPart/f.QuadPart;
}
static void motion_step(Train before,Train after,double dt,double now){
 if(before.branch!=after.branch || after.v==0 || dt<=0 || dt>.10 ||
     fabs(after.s-before.s)>14*dt+.001){
  motion=(Motion){0};return;
 }
 double epoch=now;
 if(motion.period>0 && motion.branch==after.branch && before.s==motion.end){
  double expected=motion.epoch+motion.period;
  // Limit clock correction per tick. Reset after a pause or a long stall.
  double err=now-expected;
  if(fabs(err)<dt*1.5)epoch=expected+clip(err*.10,-dt*.06,dt*.06);
 }
 motion=(Motion){before.s,after.s,epoch,dt,after.branch};
}
static double displayed_s(Train t,double now){
 if(motion.period<=0 || motion.branch!=t.branch || motion.end!=t.s || t.v==0)return t.s;
 double a=clip((now-motion.epoch)/motion.period,0,1);
 return motion.start+a*(motion.end-motion.start);
}
