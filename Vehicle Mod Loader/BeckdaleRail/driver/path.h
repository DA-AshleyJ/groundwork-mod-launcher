#include <math.h>
#include "track.h"
// All distances below are metres of arc length along one connected route.
typedef struct {double x,z,a;} Point;
typedef struct {double s,v,tonnes; int branch,hold;} Train;
static double chain[2][691];
static double clip(double x,double lo,double hi){return x<lo?lo:x>hi?hi:x;}
static void build_chain(void){
 if(chain[0][690]>0)return;
 for(int b=0;b<2;b++)for(int i=1;i<=690;i++)
  chain[b][i]=chain[b][i-1]+hypot(1.,railZ[b][i]-railZ[b][i-1]);
}
static double at_x(int b,double x){
 double i=clip(x+340,0,690);int j=(int)fmin(i,689.);
 return chain[b][j]+(i-j)*(chain[b][j+1]-chain[b][j]);
}
static Point sample(int b,double s){
 int l=0,h=690;
 while(l+1<h){int mid=(l+h)/2;if(chain[b][mid]>s)h=mid;else l=mid;}
 double u=clip((s-chain[b][l])/(chain[b][h]-chain[b][l]),0,1);
 // Cubic interpolation through the original 1 m survey points. Shared
 // gradients at each join prevent a yaw snap when a wheel crosses it.
 const double *line=railZ[b];
 double dz=line[h]-line[l];
 double prior=l?line[l]-line[l-1]:dz;
 double next=h<690?line[h+1]-line[h]:dz;
 double m0=prior*dz>0 ? 2*prior*dz/(prior+dz):0;
 double m1=next*dz>0 ? 2*next*dz/(next+dz):0;
 double b2=3*dz-2*m0-m1,b3=m0+m1-2*dz;
 return (Point){l-340+u,line[l]+u*(m0+u*(b2+u*b3)),atan2(1.,m0+u*(2*b2+3*u*b3))};
}
static double separation(Point a,Point b){return hypot(a.x-b.x,a.z-b.z);}
static Point extend(Point p,double ds){return (Point){p.x+ds*sin(p.a),p.z+ds*cos(p.a),p.a};}
static double direction(Point back,Point front){return atan2(front.x-back.x,front.z-back.z);}
static double back_by(int b,double head,double dist){
 Point p=sample(b,head);
 double tail=head-dist;
 for(int k=0;k<4;k++)tail+=separation(p,sample(b,tail))-dist;
 return tail;
}
static void formation(int b,double s,Point *part,double *stations){
 int ax=15;
 for(int car=0;car<5;car++){
  const double half=car?8:10.7,base=car?5.225:6.65,spread=car?.92:2.075;
  double front=s+base;
  Point previous={0};
  if(car){
   previous=extend(part[car-1],car==1?-10.7:-8);
   front=back_by(b,s,(car==1?10.7:8)+half-base);
  }
  double rear=0; Point f={0},r={0},body={0};
  for(int k=0;k<5;k++){
   rear=back_by(b,front,base*2);
   r=sample(b,rear);f=sample(b,front);
   body=(Point){.5*(r.x+f.x),.5*(r.z+f.z),direction(r,f)};
   if(!car)break;
   Point nose=extend(body,half);
   double correction=(previous.x-nose.x)*sin(body.a)+(previous.z-nose.z)*cos(body.a);
   if(fabs(correction)<1e-7)break;
   front+=correction;
  }
  s=.5*(rear+front);
  part[car]=body;stations[car]=s;
  if(car){
   part[36+car]=body;
   Point rearPin=extend(part[car-1],car==1?-9.97:-7.27);
   Point frontPin=extend(body,7.27);
   part[40+car]=(Point){.5*(rearPin.x+frontPin.x),.5*(rearPin.z+frontPin.z),direction(frontPin,rearPin)};
   stations[40+car]=separation(rearPin,frontPin);
  }
  for(int j=0;j<2;j++){
   double pivot=j?front:rear;
   int k=5+2*car+j;
   part[k]=sample(b,pivot);
   part[k].a=direction(sample(b,pivot-spread),sample(b,pivot+spread));
   for(int i=-1;i<=1;i++){
    if(i==0 && car)continue;
    double u=pivot+spread*i;
    stations[ax]=u;part[ax++]=sample(b,u);
   }
  }
 }
}
static void change_route(Train *t,int branch){
 // Last buffers must clear the east turnout before changing points.
 Point p=sample(t->branch,t->s);
 if(branch!=t->branch && p.x>-14.0 && fabs(t->v)<.05){
  t->s=at_x(branch,p.x);
  t->branch=branch;
 }
}

#include "service.h"
