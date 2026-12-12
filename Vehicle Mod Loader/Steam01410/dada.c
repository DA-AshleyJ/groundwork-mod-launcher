/* Dada, one independently adjustable trailer per numeric dealer identity.
   Runs through the launcher's trailer solver, contact and visual adapters. */
#include <stdint.h>
#include <string.h>
// Steam 27121279. Validated against the native import table at build time.
#define KEY 159875512
#define PID 159877664
#define WINDOW 159875240
#define OWNER 159875408
#define STATE_RVA (*((const uint32_t*)state-1))
int _fltused=0;
typedef unsigned char Byte;
typedef struct {float length,width,reserved;unsigned released,held;} Deck;
typedef struct {float q[4],p[3];} Pose;
typedef struct {uint64_t cap; Byte *data; uint64_t n;} Boxes;
typedef struct {unsigned ticks,selected;float x,z;Deck deck[28];} Fleet;
static uint64_t num(const Byte *p){uint64_t n;memcpy(&n,p,8);return n;}
static float fl(const Byte *p){float v;memcpy(&v,p,4);return v;}
static int match(const char *a,const char*b,int n){for(int i=0;i<n;i++)if(a[i]!=b[i])return 0;return 1;}
static int id(const Byte *t){
    static const char s[]="runtime-dada-low-loader-";
    if(!t||t[0x230]!=1)return -1;
    uint64_t n=num(t+0x50);const char *p=(const char*)num(t+0x48);
    if(!p||n<sizeof s||n>sizeof s+1||(n>sizeof s&&p[sizeof s-1]==48)||!match(p,s,sizeof s-1))return -1;
    int k=0;
    for(unsigned i=sizeof s-1;i<n;i++){if(p[i]<'0'||p[i]>'9')return -1;k=k*10+p[i]-'0';if(k>=28)return -1;}
    return k;
}
static float limit(float v,float max){return v<0?0:v>max?max:v;}
static int key(Byte *image,int code){return ((*(short(**)(int))(image+KEY))(code)&0x8000)!=0;}
static int focused(Byte *image){
    unsigned pid=0;
    void* window=(*(void*(**)(void))(image+WINDOW))();
    if(!window)return 0;
    (*(unsigned(**)(void*,unsigned*))(image+OWNER))(window,&pid);
    return pid==(*(unsigned(**)(void))(image+PID))();
}
// The platform origin follows the fixed fifth wheel. Measure signed travel
// on the trailer axis, leaving the bogie at its braking point during a slide.
static void setGeometry(Fleet *state,int k,Deck *deck){
    float l=deck->length;
    float *row=(float*)((Byte*)state+1920+160*k);
    row[0x0c/4]=-6.192f-l;
    row[0x44/4]=8.97f+l;
    row[0x48/4]=-1.6f-l*.5f;
    row[0x4c/4]=2.55f+2*deck->width;
    row[0x50/4]=12.88f+l;
    row[0x60/4]=-1.493f-l;
    row[0x64/4]=-2.772f-l;
    row[0x68/4]=-4.039f-l;
}
static float detent(float v){return (int)(v/.511f+.5f)*.511f;}
static float absval(float v){return v<0?-v:v;}
static void secure(Fleet *state,int k){
    Deck *d=&state->deck[k];
    if(d->released){d->length=detent(d->length);d->released=0;setGeometry(state,k,d);}
    d->held=0;
}
__declspec(dllexport) void TipperStepBed(Byte *world,Fleet *state,float unused,float dt){
    (void)unused;
    if(!world||!state||!(dt>0&&dt<=.2f))return;
    uint64_t active=num(world+0x3178),count=num(world+0x2a00);
    const Byte *t=(const Byte*)num(world+0x29f8);
    int prior=(int)state->selected-1;
    state->selected=0;
    if(t&&count<=1024&&active<num(world+0x2e58)&&!world[0x100c]){
        for(uint64_t i=0;i<count;i++,t+=0x238){
            if(num(t)!=1||num(t+8)!=active)continue;
            int k=id(t);if(k<0)continue;
            Deck *d=&state->deck[k];float x=fl(t+0x188),z=fl(t+0x190);
            float dx=x-state->x,dz=z-state->z;
            state->x=x;state->z=z;state->ticks++;state->selected=k+1;
            if(prior!=k)break;
            const float *q=(const float*)(t+0x178);
            float fx=2*(q[0]*q[2]+q[3]*q[1]),fz=1-2*(q[0]*q[0]+q[1]*q[1]);
            float travel=fx*dx+fz*dz,cross=fz*dx-fx*dz;
            float dist2=dx*dx+dz*dz;
            Byte *base=(Byte*)state-STATE_RVA;
            float was=d->length;
            int slow=dist2<6.25f*dt*dt&&absval(cross)<.35f*dt+.00025f;
            int stopped=dist2<.04f*dt*dt;
            if(!focused(base)||!slow||fl(t+0x1e4)>.01f||t[0x90]!=2||num(t+0x68)||t[0x10]||num(t+0x80)){
                secure(state,k);
            }else{
                int home=key(base,0x24);
                if(stopped){
                    if(home&&!d->held)d->released=1;
                    int width=key(base,0x21)-key(base,0x22);
                    if(width){d->width=limit(d->width+width*dt*.55f,.70f);setGeometry(state,k,d);}
                }
                d->held=home;
                if(d->released){
                    float v=limit(was+travel,6.132f);
                    // On releasing Home the pins catch the next hole, in either direction.
                    if(!home){
                        float hole=detent(was);
                        if(absval(hole-was)>.012f){
                            if(travel>0 && hole<was)hole+=.511f;
                            if(travel<0 && hole>was)hole-=.511f;
                        }
                        if(absval(hole-was)<=.012f || (v-hole)*(was-hole)<=0){
                            v=limit(hole,6.132f);d->released=0;
                        }
                    }
                    if(v>=6.130f && was<6.130f){v=6.132f;d->released=0;}
                    if(v<=.002f && was>.002f){v=0;d->released=0;}
                    d->length=v;
                    setGeometry(state,k,d);
                }
            }
            break;
        }
    }
    if(prior>=0&&prior<28&&(unsigned)(prior+1)!=state->selected)secure(state,prior);
}


static float phase(const Byte *t){float v=fl(t+0x1e4);return v>=0&&v<=1?v:0;}
__declspec(dllexport) int TipperVisualNode(const Byte*t,const char *name,uint64_t n,const Pose *bind,const Byte *storage,Pose *out){
    static const char pre[]="Platform_Trailer_Ramp_";
    // Shift only the local Z input. The platform renderer still computes
    // each tyre's spin, steering and suspension before composing the pose.
    static const char wheels[]="Platform_Trailer_Wheels_";
    if(!name)return 0;
    int wheel=n==sizeof wheels+1 && match(name,wheels,sizeof wheels-1)
        && (name[n-2]=='F'||name[n-2]=='M'||name[n-2]=='R')
        && (name[n-1]=='L'||name[n-1]=='R');
    if(!wheel&&(n!=sizeof pre||!match(name,pre,sizeof pre-1)))return 0;
    int k=id(t);if(k<0)return 0;
    const Deck *d=&((const Fleet*)(storage+128))->deck[k];
    *out=*bind;
    if(wheel){out->p[2]-=d->length;return 2;}
    switch(name[n-1]){
    case 'N':out->p[2]-=.5f*d->length;return 1;
    case 'G':case 'H':case 'I':case 'J':case 'O':case 'P':{
        char c=name[n-1];
        out->p[0]+=(c=='G'||c=='I'||c=='O'?1:-1)*d->width;
        out->p[2]-=d->length*(c<='H'?.5f:c<='J'?1.f/3.f:2.f/3.f);return 1;
    }
    case 'C':case 'D':case 'E':case 'F':
        out->p[0]+=(name[n-1]=='C'||name[n-1]=='E'?1:-1)*d->width;
        out->p[2]-=d->length;return 1;
    case 'T':case 'M':out->p[2]-=d->length;return 1;
    case 'A':case 'B':out->p[0]+=(name[n-1]=='A'?1:-1)*d->width;return 1;
    case 'L':case 'R':{
        float a=-.88835f*phase(t),s=a*a;
        out->q[0]=a*(1+s*(-.166666667f+s*(.008333333f+s*(-.000198413f+s*.00000275573f))));
        out->q[1]=out->q[2]=0;out->q[3]=1+s*(-.5f+s*(.0416666667f+s*(-.001388889f+s*.00002480159f)));
        out->p[2]-=d->length;return 1;
    }
    default:return 0;
    }
}
static void rotate(const float *q,float x,float y,float z,float *p){
    float i=2*(q[1]*z-q[2]*y),j=2*(q[2]*x-q[0]*z),k=2*(q[0]*y-q[1]*x);
    p[0]=x+q[3]*i+q[1]*k-q[2]*j;p[1]=y+q[3]*j+q[2]*i-q[0]*k;p[2]=z+q[3]*k+q[0]*j-q[1]*i;
}
__declspec(dllexport) int ManFlatbedSurface(const Byte*t,float x,float z,float *height,const Fleet*state){
    int k=id(t);if(k<0)return -1;
    const Deck *d=&state->deck[k];const float *q=(const float*)(t+0x178);
    float right[3],up[3],forward[3];rotate(q,1,0,0,right);rotate(q,0,1,0,up);rotate(q,0,0,1,forward);
    if(up[1]<.2f)return 0;
    x-=fl(t+0x188);z-=fl(t+0x190);
    float h=.93f,localX=0,localZ=0;
    for(int i=0;i<4;i++){
        float y=(h-up[0]*x-up[2]*z)/up[1];
        localX=x*right[0]+z*right[2]+y*right[1];localZ=x*forward[0]+z*forward[2]+y*forward[1];
        float a=localZ+d->length;
        h=a< -6.192f?.653f+(a+6.192f)*.221f:a< -5.13f?.93f+(a+5.13f)*.26083f:.93f;
        int middle=localZ<-.47f && a>=-.47f;
        float step=localZ<-.47f-.5f*d->length?.013f:0.f;
        if(middle)h=.89f-step;
        if((localX>1.275f||localX< -1.275f)&&a>=-4.87f)h=middle?.856f-step:.902f;
    }
    float az=localZ+d->length,ax=localX<0?-localX:localX;
    if(localZ>2.886f||az< -9.148f||ax>1.275f+((az>=-4.87f&&localZ<=2.79f)?d->width:0))return 0;
    if(az< -6.192f&&(phase(t)<.99f||ax<.395f))return 0;
    *height=fl(t+0x18c)+(h-up[0]*x-up[2]*z)/up[1];return 1;
}
static void contact(const Byte*t,Boxes*b,unsigned n,float x,float y,float z,float w,float h,float depth){
    float *centre=(float*)(b->data+n*60+16);
    rotate((const float*)(t+0x178),x,y,z,centre);
    for(int j=0;j<3;j++)centre[j]+=fl(t+0x188+4*j);
    centre[7]=w;centre[8]=h;centre[9]=depth;
}
__declspec(dllexport) int ManFlatbedSolids(const Byte*t,Boxes*out,const Fleet*state){
    int k=id(t);if(k<0||!out||!out->data||(out->n!=10&&out->n!=22)||out->cap<out->n)return 0;
    const Deck *d=&state->deck[k];
    float l=d->length;
    contact(t,out,0,0,.676f,-1.1225f-l*.5f,1.275f,.254f,4.0075f+l*.5f);
    // Keep the tyre envelope on the three sliding axles.
    contact(t,out,1,0,.465f,-2.766f-l,1.355f,.465f,1.672f);
    for(int i=0;i<2;i++){
        float sign=i?1.f:-1.f;
        contact(t,out,2+i,sign*(1.255f+d->width*.5f),.846f,-1.04f-l*.5f,.02f+d->width*.5f,.056f,3.83f+l*.5f);
    }
    for(int i=0;i<6;i++){
        float z=1.062f*i/6,top=.93f-.277f*i/6;
        contact(t,out,4+i,0,top*.5f,-5.13f-z-1.062f/12-l,1.275f,top*.5f,1.062f/12);
        if(out->n==22){
            top=.653f*(1.f-i/6.f);
            for(int s=0;s<2;s++)contact(t,out,10+2*i+s,s?.829f:-.829f,top*.5f,-6.192f-2.956f*(i+.5f)/6-l,.434f,top*.5f,2.956f/12);
        }
    }
    return 1;
}

// The native DR-64 fit query uses the drill truck's tandem and front axle.
// Keep the game's mass, speed and parking brake results. Only substitute
// the support test for the authored LTM on a matching numbered Dada.
static int liebherr(const Byte *m){
    static const char prefix[]="runtime-spawn-",suffix[]="-liebherr-ltm1050";
    if(m[0x616]!=20)return 0;
    uint64_t n=num(m+0x10),start=sizeof prefix-1,end=sizeof suffix-1;
    const char *p=(const char*)num(m+8);
    if(!p||n<=start+end||n>start+end+20||!match(p,prefix,sizeof prefix-1)
        ||!match(p+n-end,suffix,sizeof suffix-1))return 0;
    for(uint64_t i=start;i<n-end;i++)if(p[i]<'0'||p[i]>'9')return 0;
    return 1;
}

__declspec(dllexport) Byte *DadaCargoFit(Byte *fit,const Byte *t,const Byte *m,const Fleet *state){
    // Preserve a successful native fit, including front tyres resting
    // against the step up to the neck.
    int k=id(t);
    if(fit[14]||k<0||!liebherr(m))return fit;
    const Deck *d=&state->deck[k];
    const float *q=(const float*)(t+0x178),*chassis=(const float*)(m+0x3fc);
    float right[3],up[3],forward[3],centre[3];
    rotate(q,1,0,0,right);rotate(q,0,1,0,up);rotate(q,0,0,1,forward);
    float norm=0;
    for(int i=0;i<4;i++)norm+=chassis[i]*chassis[i];
    if(!(norm>.98f&&norm<1.02f&&up[1]>.7f))return fit;
    // Match crane_rig_01410.WHEEL_CENTRES. Support the wheel centres
    // on timber or deployed side boards, never on the ramps or neck.
    static const float axles[]={1.348f,-1.697f,-3.356f};
    for(int axle=0;axle<3;axle++)for(int side=0;side<2;side++){
        rotate(chassis,side?-.983f:.994f,0,axles[axle],centre);
        float x=0,y=0,z=0;
        for(int j=0;j<3;j++){
            float r=centre[j]+(fl(m+0x594+4*j)-fl(t+0x188+4*j));
            x+=r*right[j];y+=r*up[j];z+=r*forward[j];
        }
        float width=1.275f+((z+d->length>=-4.87f&&z<=2.79f)?d->width:0);
        if(!(z>=-5.13f-d->length&&z<=2.885f&&absval(x)<=width
             &&y>=.68f&&y<=1.25f))return fit;
    }
    fit[14]=1;
    return fit;
}
