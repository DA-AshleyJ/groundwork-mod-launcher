#include "diesel_rail.c"
#include <assert.h>
static unsigned char context[0x3300],record[0x620];
static const char id[]="runtime-spawn-66-class66";
static void word(unsigned char *p,uint64_t v){memcpy(p,&v,8);}
int main(void){
 build_chain();initialised=1;
 word(context+FLEET,(uintptr_t)record);word(context+FLEET_COUNT,1);
 word(record+8,(uintptr_t)id);word(record+16,strlen(id));
 context[0x31b3]=2;
 CabView c={0};
 context[0x100c]=1;assert(!seat_view(context,record,&c));
 context[0x100c]=0;record[0x616]=1;assert(!seat_view(context,record,&c));
 record[0x616]=0;word(record+16,strlen(id)-1);assert(!seat_view(context,record,&c));
 word(record+16,strlen(id));context[0x31b3]=1;assert(!seat_view(context,record,&c));
 context[0x31b3]=2;assert(!cycle_seat(context,record,1));assert(cycle_seat(context,record,2));assert(!cycle_seat(context,record,2));
 int count=0;double error=0;
 for(int branch=0;branch<2;branch++){
  train.branch=branch;
  for(train.s=78;train.s<chain[branch][690]-13.1;train.s+=.2){
   Point poses[45];double stations[45];formation(branch,train.s,poses,stations);
   Point body=poses[0],pivot=extend(body,-8.2);
   F(record,0x594)=(float)pivot.x;F(record,0x59c)=(float)pivot.z;
   F(record,0x5a0)=(float)body.a;F(record,0x598)=4.991f;
   c.chassis[1]=(float)sin(body.a/2);c.chassis[3]=(float)cos(body.a/2);
   for(int end=0;end<2;end++){
    assert(seat_view(context,record,&c));
    float v[4]={c.eye.x,c.eye.y,c.eye.z,0},inv[4]={-c.view[0],-c.view[1],-c.view[2],c.view[3]};
    float t[4],res[4];cam_quat(t,c.view,v);cam_quat(res,t,inv);
    WheelPoint target=cab_eyes[end];double sn=sin(body.a),cs=cos(body.a);
    double ex=body.x+cs*target.x+sn*target.z,ez=body.z-sn*target.x+cs*target.z;
    error=fmax(error,hypot(hypot(F(record,0x594)+res[0]-ex,F(record,0x59c)+res[2]-ez),F(record,0x598)+res[1]+1.10-5.36-target.y));
    float f[4]={0,0,1,0};cam_quat(t,c.view,f);cam_quat(res,t,inv);
    assert((res[0]*sn+res[2]*cs)*(end?-1:1)>.93 && res[1]<0);
    assert(cycle_seat(context,record,2)==!end);
    count++;
   }
  }
 }
 printf("Both routes, %d eye positions, worst error %.6f m, identity and camera cycle passed\n",count,error);
 assert(error<.0001);return 0;
}
