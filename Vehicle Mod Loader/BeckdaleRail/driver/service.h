typedef struct {const char *name; double x; int loads;} FreightStop;
static const FreightStop stops[]={
#include "stations.inc"
};
static int through,auto_brake;
static int available(int i,int branch){return i!=0||branch;}
static int needs_service(int i,double t){return stops[i].loads?t<279.99999:t>.00001;}
static int platform(int branch,double s){
 for(int i=0;i<4;i++)if(available(i,branch)&&fabs(at_x(branch,stops[i].x)-s)<4.0)return i;
 return -1;
}
typedef struct {int id;double remaining;} Approach;
static Approach destination(int branch,double s,double load,int sign,int express){
 double edge=sign>0?at_x(branch,stops[3].x):78;
 Approach a={sign>0?3:-1,fmax(0,(edge-s)*sign)};
 for(int i=0;i<3;i++){
  if(!available(i,branch)||(express&&i>0)||!needs_service(i,load))continue;
  double distance=(at_x(branch,stops[i].x)-s)*sign;
  if(distance>.00001&&distance<a.remaining)a=(Approach){i,distance};
 }
 return a;
}
static void finish_motion(Train *t,double dt){
 int sign=t->v<0?-1:1;
 double speed=fabs(t->v);
 Approach a=destination(t->branch,t->s,t->tonnes,sign,through);
 double limit=sqrt(3.2*a.remaining);
 auto_brake=speed>limit;
 if(auto_brake)t->v=copysign(limit,t->v);
 if(speed>0 && fabs(t->v)*dt>=a.remaining){
  t->s+=a.remaining*sign;t->v=0;t->hold=1;
 }else t->s+=dt*t->v;
 t->s=clip(t->s,78,at_x(t->branch,stops[3].x));
 if(t->v==0){
  int i=platform(t->branch,t->s);
  if(i>=0)t->tonnes=clip(t->tonnes+(stops[i].loads?28:-28)*dt,0,280);
 }
}

