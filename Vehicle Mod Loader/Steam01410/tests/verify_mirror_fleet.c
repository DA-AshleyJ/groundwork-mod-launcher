/* Native EC530EL reflection regression. Only the game's terrain query
   is stubbed. The camera sampler, worker, textures and frame copy are real. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
static float datum;
static float flat_height(const void *terrain,float x,float z) {
    (void)terrain;(void)x;(void)z;
    return datum;
}
#define GetModuleHandleW(module) ((uintptr_t)&flat_height-0x7a40c40)
#define EC530_REAR
#include "ec530_mirrors.c"
#undef GetModuleHandleW

enum {PIXELS=WIDTH*HEIGHT,STRIDE=0x620};
struct Screens {uint32_t left[PIXELS],right[PIXELS],rear[PIXELS];};
static struct Screens empty,visible,other;
static unsigned char world[0x4000],machines[2][STRIDE];
static volatile LONG stamps[2];
static unsigned ticks;
#define CHECK(test) do {if(!(test)){fprintf(stderr,"FAIL line %d: %s\n",__LINE__,#test);exit(1);}} while(0)

static void put64(unsigned char *dest,uint64_t value) {memcpy(dest,&value,sizeof value);}
static void place(unsigned char *record,const char *id,unsigned char kind,float x,float z,float yaw) {
    float pose[4]={x,0,z,yaw};
    put64(record+8,(uintptr_t)id);
    put64(record+16,strlen(id));
    memcpy(record+0x594,pose,sizeof pose);
    record[0x616]=kind;
}

static void sample(struct Screens *target) {
    /* The rear monitor normally refreshes every second mirror frame. */
    for(int i=0;i<2;++i) {
        ec530_mirror_sample(world,machines[0],++ticks);
        ULONGLONG deadline=GetTickCount64()+10000;
        while((unsigned)stamps[0]!=ticks) {
            ec530_mirrors(target->left,target->right,target->rear,stamps);
            CHECK(GetTickCount64()<deadline);
            Sleep(1);
        }
    }
}

struct Coverage {unsigned changed,red; double x;};
static struct Coverage coverage(const uint32_t *image,const uint32_t *background) {
    struct Coverage result={0};
    for(unsigned i=0;i<PIXELS;++i) {
        if(image[i]==background[i]) continue;
        unsigned r=image[i]&255,g=(image[i]>>8)&255,b=(image[i]>>16)&255;
        ++result.changed;
        if(r>65 && r>g*2 && r>b*2) {
            ++result.red;
            result.x+=i%WIDTH;
        }
    }
    if(result.red) result.x/=result.red;
    return result;
}

/* Unscaled native textures in left, rear, right order for visual review. */
static void proof(const char *name,const struct Screens *v) {
    FILE *f=NULL;
    CHECK(!fopen_s(&f,name,"wb"));
    const DWORD size=3*PIXELS*4;
    const DWORD offset=sizeof(BITMAPFILEHEADER)+sizeof(BITMAPINFOHEADER);
    BITMAPFILEHEADER head={0x4d42,offset+size,0,0,offset};
    BITMAPINFOHEADER info={sizeof(info),3*WIDTH,-HEIGHT,1,32,BI_RGB,size,0,0,0,0};
    CHECK(fwrite(&head,sizeof(head),1,f)==1 && fwrite(&info,sizeof(info),1,f)==1);
    const uint32_t *views_to_write[]={v->left,v->rear,v->right};
    for(unsigned y=0;y<HEIGHT;++y) for(unsigned k=0;k<3;++k) {
        uint32_t line[WIDTH];
        for(unsigned x=0;x<WIDTH;++x) {
            uint32_t c=views_to_write[k][y*WIDTH+x];
            line[x]=(c&0xff00ff00)|((c&255)<<16)|((c>>16)&255);
        }
        CHECK(fwrite(line,sizeof(line),1,f)==1);
    }
    CHECK(!fclose(f));
}

static struct Coverage truck(float x,float z,const char *file) {
    place(machines[1],"runtime-spawn-12-k440",9,20+x,20+z,0);
    sample(&visible);
    struct Coverage l=coverage(visible.left,empty.left);
    struct Coverage r=coverage(visible.right,empty.right);
    struct Coverage c=coverage(visible.rear,empty.rear);
    printf("K440 x=%+.1f z=%+.1f  red pixels L=%u rear=%u R=%u  rear changed=%u centre=%.1f  %ld us\n",
           x,z,l.red,c.red,r.red,c.changed,c.x,stamps[1]);
    if(file) proof(file,&visible);
    return c;
}

static void trailer_occlusion(void) {
    /* Place a broadside UK tipper between the rear camera and a K440.
       It must occlude the cab, move away cleanly and never leave a ghost. */
    static unsigned char trailer[GW_TRAILER_STRIDE];
    static const char id[]="runtime-aggregate-tipper-8";
    float pose[]={0,.70710678f,0,.70710678f,20,0,12};
    float phase=1;
    memcpy(trailer+0x178,pose,sizeof pose);
    memcpy(trailer+GW_TRAILER_BED_PHASE,&phase,sizeof phase);
    trailer[0x230]=1;
    put64(trailer+0x48,(uintptr_t)id);
    put64(trailer+0x50,sizeof(id)-1);
    put64(world+GW_WORLD_TRAILERS,(uintptr_t)trailer);
    put64(world+GW_WORLD_FLEET_COUNT,2);
    struct Coverage alone=truck(0,-15,NULL);
    put64(world+GW_WORLD_TRAILER_COUNT,1);
    sample(&other);
    struct Coverage hidden=coverage(other.rear,empty.rear);
    proof("ec530-trailer.bmp",&other);
    printf("K440 occlusion: red pixels %u -> %u with articulated UK trailer\n",alone.red,hidden.red);
    CHECK(alone.red>100 && hidden.red<alone.red/10 && hidden.changed>alone.changed);
    pose[4]+=20;
    memcpy(trailer+0x178,pose,sizeof pose);
    sample(&other);
    CHECK(!memcmp(visible.rear,other.rear,sizeof other.rear));
    put64(world+GW_WORLD_TRAILER_COUNT,0);
    put64(world+GW_WORLD_FLEET_COUNT,1);
}

static void dt44(void) {
    /* Actual dig-slot poses. Preserve chassis heading plus independent slew.
       The red cab is to one side of the lens and the bed crosses its edge. */
    const float pose[]={-.6792488f,-1.1215854f,-2.2689281f,.5879467f};
    const float y=7.5230317f;
    datum=7.348f;
    place(machines[0],"runtime-spawn-3-volvo-ec530el",25,-28.1515465f,98.3346786f,-2.9310422f);
    memcpy(machines[0]+0x598,&y,4);
    memcpy(machines[0]+0x5c8,&pose[0],4);
    memcpy(machines[0]+0x5d4,&pose[1],12);
    sample(&empty);
    place(machines[1],"runtime-spawn-4-dt-44",22,-21,100.5f,-2.617994f);
    memcpy(machines[1]+0x598,&datum,4);
    put64(world+GW_WORLD_FLEET_COUNT,2);
    sample(&visible);
    struct Coverage l=coverage(visible.left,empty.left);
    struct Coverage r=coverage(visible.right,empty.right);
    struct Coverage c=coverage(visible.rear,empty.rear);
    printf("DT-44 saved pose: red pixels L=%u rear=%u R=%u  rear changed=%u  %ld us\n",
           l.red,c.red,r.red,c.changed,stamps[1]);
    proof("ec530-dt44.bmp",&visible);
    CHECK(c.changed>100 && r.red>20);
    /* Keep both undercarriages fixed and slew until the truck crosses
       from the right side of the counterweight into the left door lens. */
    float swing=1.6810422f;
    memcpy(machines[0]+0x5dc,&swing,sizeof swing);
    put64(world+GW_WORLD_FLEET_COUNT,1);
    sample(&empty);
    put64(world+GW_WORLD_FLEET_COUNT,2);
    sample(&visible);
    l=coverage(visible.left,empty.left);
    c=coverage(visible.rear,empty.rear);
    printf("DT-44 left door: red pixels L=%u rear=%u  %ld us\n",l.red,c.red,stamps[1]);
    proof("ec530-dt44-left.bmp",&visible);
    CHECK(l.red>100 && c.red>100);
}

/* These camera vectors come from volvo-ec950el's shipped rig. */
static void sample950(struct Screens *target,uint32_t *instrument) {
    static const struct RearCamera rear={{.22f,3.58f,-5.145f},
                                        {0,-.224951f,-.97437f},{0,.97437f,-.224951f}};
    static struct {
        uint32_t before,images[2*PIXELS],after;
    } mirrors;
    mirrors.before=0x9306acab;
    mirrors.after=0x8103fad1;
    for(int i=0;i<2;++i) {
        ec950_camera_sample(world,machines[0],&rear);
        ++ticks;
        ULONGLONG deadline=GetTickCount64()+10000;
        while((unsigned)stamps[0]!=ticks) {
            ec950_all_displays(instrument,target->rear,stamps,mirrors.images);
            CHECK(GetTickCount64()<deadline);
            Sleep(1);
        }
    }
    CHECK(mirrors.before==0x9306acab && mirrors.after==0x8103fad1);
    memcpy(target->left,mirrors.images,sizeof target->left);
    memcpy(target->right,mirrors.images+PIXELS,sizeof target->right);
}

static void ec950(void) {
    static uint32_t panel[PIXELS],unchanged[PIXELS];
    memset(machines,0,sizeof machines);
    datum=0;
    place(machines[0],"runtime-spawn-4-volvo-ec950el",25,20,20,0);
    put64(world+GW_WORLD_FLEET_COUNT,1);
    sample950(&empty,unchanged);
    CHECK(memcmp(unchanged,empty.left,sizeof unchanged));
    CHECK(memcmp(empty.left,empty.right,sizeof empty.left));
    put64(world+GW_WORLD_FLEET_COUNT,2);
    for(int sign=1;sign>=-1;sign-=2) {
        place(machines[1],"runtime-spawn-4-dt-44",22,20+4.f*sign,8,0);
        sample950(&visible,panel);
        CHECK(!memcmp(panel,unchanged,sizeof panel));
        struct Coverage l=coverage(visible.left,empty.left);
        struct Coverage r=coverage(visible.right,empty.right);
        struct Coverage c=coverage(visible.rear,empty.rear);
        printf("EC950EL DT-44 x=%+d: red pixels L=%u rear=%u R=%u  %ld us\n",4*sign,
               l.red,c.red,r.red,stamps[1]);
        proof(sign==1?"ec950-dt44-left.bmp":"ec950-dt44-right.bmp",&visible);
        CHECK(c.changed>200 && c.red>30);
        CHECK(sign==1 ? l.red>80 && l.red>r.red : r.red>80 && r.red>l.red);
    }
    put64(world+GW_WORLD_FLEET_COUNT,1);
    float load=2.6f;
    memcpy(machines[0]+0x5e8,&load,sizeof load);
    sample950(&other,panel);
    CHECK(!memcmp(&empty,&other,sizeof empty));
    CHECK(memcmp(panel,unchanged,sizeof panel));
    /* Old integrations must still receive the same instrument and rear frame. */
    volatile LONG legacy[2]={0};
    ec950_displays(unchanged,visible.rear,legacy);
    CHECK(legacy[0]==stamps[0] && !memcmp(unchanged,panel,sizeof panel));
    CHECK(!memcmp(visible.rear,other.rear,sizeof other.rear));
    volatile LONG wrong[2]={0};
    ec530_mirrors(visible.left,visible.right,visible.rear,wrong);
    CHECK(!wrong[0]);
    puts("PASS EC950EL independent mirrors, live rear view, bucket monitor and legacy display API.");
}

int main(void) {
    put64(world+GW_WORLD_FLEET,(uintptr_t)machines);
    put64(world+GW_WORLD_FLEET_COUNT,1);
    place(machines[0],"runtime-spawn-3-volvo-ec530el",25,20,20,0);
    sample(&empty);
    put64(world+GW_WORLD_FLEET_COUNT,2);
    struct Coverage centre=truck(0,-9,"ec530-k440.bmp");
    CHECK(centre.red>100 && centre.changed>600 && centre.x>95 && centre.x<161);
    struct Coverage shift=truck(2,-10,"ec530-k440-moved.bmp");
    CHECK(shift.red>35 && shift.x>centre.x+10);
    struct Coverage distant=truck(0,-12,NULL);
    CHECK(distant.red>30 && distant.changed<centre.changed);
    struct Coverage ahead=truck(0,10,NULL);
    CHECK(!ahead.changed);
    put64(world+GW_WORLD_FLEET_COUNT,1);
    sample(&other);
    CHECK(!memcmp(&empty,&other,sizeof empty));
    trailer_occlusion();
    dt44();
    ec950();
    puts("PASS EC530EL K440 and DT-44, live motion, distance, camera direction and despawn.");
    return 0;
}
