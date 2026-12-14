// Groundwork dual-seat camera API. The two FBX eyes are local to the locomotive, not the fleet origin.
#include "markers.h"
#include <stddef.h>
typedef struct {float chassis[4];WheelPoint eye;float view[4];} CabView;
_Static_assert(offsetof(CabView,eye)==16 && offsetof(CabView,view)==28,"Cabin layout");
static volatile LONG rear_selected;
static int cab_identity(const unsigned char *world,const unsigned char *r){
 static const char id[]="runtime-spawn-66-class66";
 if(!world || !r || world[0x100c])return 0;
 const uint64_t slot=u64(world+0x3178),count=u64(world+FLEET_COUNT);
 const unsigned char *fleet=ptr(world+FLEET);
 if(!fleet || slot>=count || slot>=INT32_MAX || r!=fleet+slot*FLEET_RECORD_SIZE)return 0;
 return r[0x616]==0 && u64(r+16)==sizeof(id)-1 && ptr(r+8) && !memcmp(ptr(r+8),id,sizeof(id)-1);
}
static int cycle_seat(const unsigned char *world,const unsigned char *r,unsigned mode){
 if(!cab_identity(world,r))return 0;
 int use_rear=(mode==2 && !InterlockedCompareExchange(&rear_selected,0,0));
 InterlockedExchange(&rear_selected,use_rear);
 return use_rear;
}
static void cam_quat(float out[4],const float a[4],const float b[4]){
 const float x=a[0],y=a[1],z=a[2],w=a[3];
 out[0]=w*b[0]+x*b[3]+y*b[2]-z*b[1];
 out[1]=w*b[1]+y*b[3]+z*b[0]-x*b[2];
 out[2]=w*b[2]+z*b[3]+x*b[1]-y*b[0];
 out[3]=w*b[3]-x*b[0]-y*b[1]-z*b[2];
}
static int seat_view(const unsigned char *world,const unsigned char *r,CabView *camera){
 if(!camera || !cab_identity(world,r) || world[0x31b3]!=2)return 0;
 const int rear=InterlockedCompareExchange(&rear_selected,0,0)!=0;
 WheelPoint eye=cab_eyes[rear];
 // Align both seats with the exact rolling body pose used by RailRender.
 AcquireSRWLockShared(&visual_lock);
 if(!initialised){ReleaseSRWLockShared(&visual_lock);return 0;}
 const double front=displayed_s(train,motion_now())+6.65;
 Point a=sample(train.branch,front),b=sample(train.branch,back_by(train.branch,front,13.30));
 ReleaseSRWLockShared(&visual_lock);
 const double yaw=direction(b,a),base=F(r,0x5a0),rel=yaw-base;
 const double dx=(a.x+b.x)*.5-F(r,0x594),dz=(a.z+b.z)*.5-F(r,0x59c);
 double x=dx*cos(base)-dz*sin(base)+eye.x*cos(rel)+eye.z*sin(rel);
 double z=dx*sin(base)+dz*cos(base)+eye.z*cos(rel)-eye.x*sin(rel);
 // Measured EX-25 seat-origin offset in the pinned 0.1.4.10 cabin path.
 double y=5.36-F(r,0x598)+eye.y-1.10;
 // The game uses the view basis to rotate both the eye and the look direction.
 // Undo only our extra rotation on the eye so changing ends never orbits the seat.
 double turn=rel+(rear?3.141592653589793:0),tilt=10.0*.017453292519943295;
 double s=sin(turn),c=cos(turn),v=s*x+c*z;
 camera->eye=(WheelPoint){(float)(c*x-s*z),(float)(cos(tilt)*y+sin(tilt)*v),(float)(cos(tilt)*v-sin(tilt)*y)};
 float ry[4]={0,(float)sin(turn*.5),0,(float)cos(turn*.5)};
 float rx[4]={(float)sin(tilt*.5),0,0,(float)cos(tilt*.5)};
 float tmp[4];cam_quat(tmp,camera->chassis,ry);cam_quat(camera->view,tmp,rx);
 return 1;
}
static void connect_seats(volatile LONG *ready){
 if(!ready)return;
 PVOID volatile *callbacks=(PVOID volatile *)ready;
 InterlockedCompareExchangePointer(callbacks+1,(PVOID)seat_view,NULL);
 InterlockedCompareExchangePointer(callbacks,(PVOID)cycle_seat,NULL);
}
