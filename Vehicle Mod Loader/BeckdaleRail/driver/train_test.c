#include "diesel_rail.c"
#include <assert.h>
static void tick(double dt,int key,int held){
 drive_train(&train,dt,key,held);
 assert(fabs(train.v)<=13.889 && train.tonnes>=0 && train.tonnes<=280);
}
static void go(int target,double dt,int hold){
 double want=target<0?78:at_x(train.branch,stops[target].x);
 double initial=train.tonnes;
 int started=0;
 for(int n=0;n<120/dt;n++){
  tick(dt,n?0:UP,(hold || n*dt<2.8)?UP:0);
  if(n==(int)(.65/dt)){int was=through;tick(dt,SERVICE_MODE,0);assert(was==through);}
  if(train.v)started=1;
  if(started&&!train.v)break;
  assert(initial==train.tonnes);
 }
 if(!started||fabs(train.s-want)>.00001||train.v!=0)fprintf(stderr,"target %d dt %f s %f want %f v %f\n",target,dt,train.s,want,train.v);
 assert(started&&fabs(train.s-want)<.00001&&!train.v);
 for(int i=0;i<11/dt;i++)tick(dt,0,hold?UP:0);
 assert(!train.v&&!desk.notch);
 if(target>=0)assert(train.tonnes==(stops[target].loads?280.:0.));
 tick(dt,0,0);
}
int main(void){
 build_chain();
 for(int k=0;k<4;k++){
  double dt=1./(double[]){20,30,60,120}[k];
  train=(Train){at_x(1,-169),0,0,1,0};reset_desk();
  for(int i=0;i<11/dt;i++)tick(dt,0,0);
  assert(train.tonnes==280);
  go(1,dt,1);go(2,dt,0);go(3,dt,1);
  tick(dt,REV,0);
  go(2,dt,1);go(1,dt,0);go(0,dt,1);
  tick(dt,FWD,0);tick(dt,SERVICE_MODE,0);go(3,dt,0);tick(dt,REV,0);
  go(0,dt,0);tick(dt,FWD,0);go(3,dt,1);
  tick(dt,MAIN,0);assert(!train.branch);tick(dt,REV,0);go(-1,dt,0);assert(train.tonnes==0);
 }
 puts("PASS all stations, both directions, reached 280/0 at every stop, hold and release, direct service, bypass, 20-120 Hz");
 return 0;
}
