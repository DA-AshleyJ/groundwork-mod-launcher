// Class 66. Sample only events delivered to the local game window while the driver is seated.
#include <stdio.h>
enum {UP=1,DOWN=2,FWD=4,REV=8,NEUTRAL=16,SERVICE=32,PARK=64,ESTOP=128,
      SIDING=256,MAIN=512,HORN=1024,IDLE=2048,LOST=4096,SERVICE_MODE=8192};
typedef struct {
 int direction,notch,park,emergency,repeat,automatic,notice;
 double delay,brake,ttl;
} Desk;
static Desk desk={.direction=1};
static volatile LONG held,pressed,driver_active,horn,guide,hidden;
static volatile LONG64 last_tick;
static void reset_desk(void){
 through=0;desk=(Desk){.direction=1};
 InterlockedExchange(&held,0);InterlockedExchange(&pressed,0);
 InterlockedExchange(&horn,0);InterlockedExchange(&guide,0);InterlockedExchange(&hidden,0);
}
static int binding(unsigned k){
 switch(k){
 case 'T':return SERVICE_MODE;case 'W':return UP;case 'S':return DOWN;case 'F':return FWD;case 'R':return REV;
 case 'N':return NEUTRAL;case VK_SPACE:return SERVICE;case 'B':return PARK;
 case 'X':return ESTOP;case 'A':return SIDING;case 'D':return MAIN;
 case 'H':return HORN;case 'Z':return IDLE; default:return 0;
 }
}
static void notify_driver(int notice){desk.notice=notice;desk.ttl=1.9;}
static void take_controls(Train *t,double dt,int tap,int keys){
 desk.ttl=fmax(0,desk.ttl-dt);
 int stopped=fabs(t->v)<.005;
 if(tap&LOST){desk.notch=0;desk.park=1;keys=tap=0;}
 if(tap&ESTOP){desk.emergency=1;desk.park=1;desk.notch=0;desk.ttl=0;}
 else if(tap&PARK){
  if(stopped){desk.park=!desk.park;desk.emergency=0;desk.notch=0;desk.ttl=0;}
  else notify_driver(1);
 }
 if(tap&(FWD|REV|NEUTRAL)){
  if(!stopped || desk.notch)notify_driver(1);
  else {desk.direction=(tap&NEUTRAL)?0:(tap&REV)?-1:1;desk.ttl=0;}
 }
 if(tap&SERVICE_MODE){
  if(stopped){through=!through;notify_driver(through?8:9);}
  else notify_driver(10);
 }
 if(tap&(MAIN|SIDING)){
  int requested=(tap&SIDING)?1:0;
  double x=sample(t->branch,t->s).x;
  if(!stopped||x<=-14.)notify_driver(2);
  else{change_route(t,requested);notify_driver(3);}
 }
 int service=((keys|tap)&SERVICE)!=0;
 if(service||desk.emergency||desk.park||tap&IDLE)desk.notch=0;
 if(desk.emergency)desk.brake=1;
 else if(service||desk.park)desk.brake=fmin(1,desk.brake+dt*1.55);
 else desk.brake=fmax(0,desk.brake-dt*2.6);
 int step=(keys&UP?1:0)-(keys&DOWN?1:0);
 int delta=(tap&UP?1:0)-(tap&DOWN?1:0);
 if(!step){desk.repeat=0;desk.delay=0;}
 else if(delta||step!=desk.repeat){desk.repeat=step;desk.delay=.43;delta=step;}
 else if((desk.delay-=dt)<=0){desk.delay+=.27;delta=step;}
 if(!(keys&UP))t->hold=0;
 if(t->hold)delta=0;
 if(delta>0 && (!desk.direction||desk.park||desk.brake>0||desk.emergency||service)){
  notify_driver(desk.emergency?6:desk.park?5:!desk.direction?4:7);
 }else if(delta && !(tap&IDLE)){
  desk.notch=(int)clip(desk.notch+delta,0,8);
  desk.ttl=0;
 }
 InterlockedExchange(&horn,(keys&HORN)!=0);
}
static void drive_train(Train *t,double dt,int tap,int keys){
 take_controls(t,dt,tap,keys);
 double u=desk.notch/8.,speed=fabs(t->v);
 // Pull decreases as speed rises. Idle coasts with rolling and aerodynamic resistance.
 double pull=u*(1.20-.00145*t->tonnes)/(1+.0028*speed*speed);
 double drag=.035+.00065*speed*speed;
 double retard=desk.emergency?3.8:desk.brake*2.25;
 double v=t->v+desk.direction*pull*dt;
 double next=fmax(0,fabs(v)-(drag+retard)*dt);
 t->v=copysign(fmin(13.888889,next),v);
 if(fabs(t->v)<.005 && !desk.notch)t->v=0;
 finish_motion(t,dt);
 desk.automatic=auto_brake;
 if(auto_brake||t->hold)desk.notch=0;
}
static void update_driver(Train *t,double dt){
 InterlockedExchange64(&last_tick,GetTickCount64());
 int tap=InterlockedExchange(&pressed,0);
 int keys=InterlockedCompareExchange(&held,0,0);
 drive_train(t,dt,tap,keys);
}
