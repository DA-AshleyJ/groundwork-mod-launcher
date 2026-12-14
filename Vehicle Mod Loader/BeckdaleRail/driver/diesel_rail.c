#define _CRT_SECURE_NO_WARNINGS
#include "adapter.h"
#include "path.h"
#include <stdio.h>
#include <stdarg.h>
#include <stdlib.h>
#define F(p,o) (*(float *)((p)+(o)))
static Train train;
#include "motion.h"
#include "controls.h"
#include "desk.h"
static int initialised;
#include "camera.h"
static char statePath[64];
static double savedLoad=-1;
static int savedRoute=-1;
static void restore(double x){
 const wchar_t *p=wcsstr(GetCommandLineW(),L"--slot ");
 int slot=p?_wtoi(p+7):1;
 snprintf(statePath,sizeof statePath,"freight-%02d.dat",slot);
 FILE *f=fopen(statePath,"r");
 if(!f)return;
 double tonnes;int branch;
 if(fscanf(f,"BD1 %lf %d",&tonnes,&branch)==2 && tonnes>=0 && tonnes<=280 && (branch==0||branch==1)){
  if(x>-94 || x<-320)train.branch=branch;
  train.s=clip(at_x(train.branch,x),78.,chain[train.branch][690]-13.1);
  train.tonnes=tonnes;
 }
 fclose(f);
}
static void persist(void){
 if(savedLoad==train.tonnes && savedRoute==train.branch)return;
 if(savedRoute==train.branch && fabs(savedLoad-train.tonnes)<4 && train.tonnes!=0 && train.tonnes!=280 && fabs(train.v)<.005)return;
 char tmp[80];snprintf(tmp,sizeof tmp,"%s.tmp",statePath);
 FILE *f=fopen(tmp,"w");
 if(!f)return;
 int ok=fprintf(f,"BD1 %.3f %d",train.tonnes,train.branch)>0;
 if(fclose(f)==0 && ok && MoveFileExA(tmp,statePath,MOVEFILE_REPLACE_EXISTING)){
  savedLoad=train.tonnes;savedRoute=train.branch;
 }
}
void rail_sound(float,float,int,int);
void rail_sound_off(void);
static unsigned steps,frames;
#define report(...) ((void)0)
static void ensure(const unsigned char *r){
 if(initialised)return;
 build_chain();
 double x=F(r,0x594)+8.2*sin(F(r,0x5a0)),z=F(r,0x59c)+8.2*cos(F(r,0x5a0));
 int b=fabs(sample(1,at_x(1,x)).z-z)<=fabs(sample(0,at_x(0,x)).z-z);
 train=(Train){clip(at_x(b,x),78.,chain[b][690]-13.1),0,0,b};
 restore(x);initialised=1;
 report("ready %.3f %.3f %.3f yaw %.4f s %.4f",F(r,0x594),F(r,0x598),F(r,0x59c),F(r,0x5a0),train.s);
}
static void drive(unsigned char *r,float speed,float diff,float dt,float raw){
 if(!(dt>0&&dt<1)||!isfinite(speed+diff+raw))return;
 AcquireSRWLockExclusive(&visual_lock);
 ensure(r);
 Train prior=train;
 update_driver(&train,dt);
 motion_step(prior,train,dt,motion_now());
 r[0x607]=(unsigned char)desk.park;
 persist();
 rail_sound((float)(desk.direction*desk.notch*.125),(float)train.v,desk.brake>.01||auto_brake,horn);
 Point front=sample(train.branch,train.s+6.65),rear=sample(train.branch,back_by(train.branch,train.s+6.65,13.30));
 double yaw=direction(rear,front);
 Point centre={.5*(front.x+rear.x),.5*(front.z+rear.z),yaw};
 Point pivot=extend(centre,-8.2-train.v*dt);
 F(r,0x594)=(float)pivot.x;F(r,0x59c)=(float)pivot.z;F(r,0x5a0)=(float)yaw;
 F(r,0x5b4)=F(r,0x5c0)=F(r,0x5c4)=(float)train.v;
 F(r,0x5bc)=0;
 F(r,0x5c8)=-.28f;F(r,0x5d4)=-.35f;F(r,0x5d8)=.12f;F(r,0x5dc)=0;
 if(steps++%30==0)report("desk direction %d power %d brake %.2f park %d emergency %d horn %d route %d speed %.3f load %.2f",desk.direction,desk.notch,desk.brake,desk.park,desk.emergency,(int)horn,train.branch,train.v,train.tonnes);
 if(steps%30==1)report("station %d x %.3f tonnes %.2f speed %.3f direct %d",platform(train.branch,train.s),sample(train.branch,train.s).x,train.tonnes,train.v,through);
 if(steps%30==1)report("drive %u %.3f %.2f %.2f %.2f brake %d at %.4f %.4f v %.3f load %.2f",steps,dt,speed,diff,raw,r[0x607],pivot.x,pivot.z,train.v,train.tonnes);
 ReleaseSRWLockExclusive(&visual_lock);
}
__declspec(dllexport) void RailRender(const void *ecs,const void *sim_world,uint64_t component,uint32_t tick,volatile LONG *ready){
 if(!ecs||!sim_world)return;
 connect_seats(ready);
 const unsigned char *world=ecs,*ctx=sim_world,*fleet=ptr(ctx+FLEET);
 if(!fleet)return;
 AcquireSRWLockExclusive(&visual_lock);
 for(int i=0;i<BINDING_COUNT;i++){
  VisualBinding *b=&bindings[i];
  if(b->ecs!=ecs||b->fleet_index>=u64(ctx+FLEET_COUNT))continue;
  const unsigned char *metadata;
  if(!entity_live(world,b->root,&metadata)){b->ecs=NULL;continue;}
  const unsigned char *r=fleet+b->fleet_index*FLEET_RECORD_SIZE;
  if(r[0x616]!=0)continue;
  ensure(r);
  int driving=!ctx[0x100c] && u64(ctx+0x3178)==b->fleet_index;
  if(!driving){InterlockedExchange(&rear_selected,0);train.v=0;motion=(Motion){0};rail_sound_off();}
  publish(driving,ctx[0x31b3]==2?(rear_selected?3:2):0);
  Point poses[45];double stations[45]={0};
  formation(train.branch,displayed_s(train,motion_now()),poses,stations);
  double yaw=F(r,0x5a0),sn=sin(yaw),cs=cos(yaw);
  int n=0;
  for(int k=0;k<45;k++){
   TransformColumn obj=transform_at(world,b->parts[k],component);
   if(!obj.transform)continue;
   Point pose=poses[k];
   double dx=pose.x-F(r,0x594),dz=pose.z-F(r,0x59c);
   double spin=(k>=15&&k<37)?stations[k]/(k<=20?.5335:.45):0;
   double rel=(pose.a-yaw)*.5;
   double sy=sin(rel),cy=cos(rel),sx=sin(spin*.5),cx=cos(spin*.5);
   NativeTransform t={{(float)(cy*sx),(float)(sy*cx),(float)(-sy*sx),(float)(cy*cx)},
      {(float)(dx*cs-dz*sn),(float)(5.36-F(r,0x598)+(k>=15&&k<37?(k<=20?.5335:.45):0)),(float)(dx*sn+dz*cs)},{1,1,1}};
   if(k>=41){t.scale.z=(float)(stations[k]/1.46);}else if(k>=37){
    double fill=clip(train.tonnes/70-(k-37),0.,1.);
    if(fill<.001)t.scale=(WheelPoint){.00001f,.00001f,.00001f};
    else{t.scale.x=(float)(.74+.26*fill);t.scale.z=(float)(.86+.14*fill);t.translation.y-=(float)(1.53*(1-fill));}
   }
   write_transform(obj,&t,tick);n++;
  }
  if(frames++%60==0)report("frame %u parts %d seated %d active %llu pos %.4f %.4f %.4f yaw %.4f track %.3f %.3f",frames,n,!ctx[0x100c],(unsigned long long)u64(ctx+0x3178),F(r,0x594),F(r,0x598),F(r,0x59c),yaw,poses[0].x,poses[0].z);
 }
 ReleaseSRWLockExclusive(&visual_lock);
}
