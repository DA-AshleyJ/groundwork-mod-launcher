#ifndef EC530_SCENERY_DRAW_H
#define EC530_SCENERY_DRAW_H

#include <float.h>

#define SCENERY_RANGE 160.0f
#define SCENERY_LIMIT 32768
#define FOLIAGE_PIXEL_BUDGET 16000
#define STRUCTURE_PIXEL_BUDGET 18000
#define PROP_PIXEL_BUDGET 5000

enum SceneryKind {CONIFER=1,BROADLEAF,BUILDING,BOX,BOULDER,BUSH};

struct SceneryRecord {
    Vec base,size;
    float yaw;
    uint32_t kind,primary,secondary;
};
struct Scenery {
    struct SceneryRecord data;
    float bound,sine,cosine;
};
static struct Scenery scenery[SCENERY_LIMIT];
static unsigned scenery_count;
static INIT_ONCE scenery_init=INIT_ONCE_STATIC_INIT;
_Static_assert(sizeof(struct SceneryRecord)==40,"scenery record format");
struct SurfaceLayer {
    float x0,z0,cell;
    uint32_t columns,rows,palette[8];
    unsigned char *indices;
};
static struct SurfaceLayer surface_layer;

/* The launcher writes one immutable list next to each map runtime's EXE. */
static BOOL CALLBACK load_scenery(PINIT_ONCE once,PVOID first,PVOID *context) {
    (void)once;
    (void)first;
    (void)context;
    wchar_t path[32768];
    const wchar_t filename[]=L"ec530_scenery.bin";
    DWORD end=GetModuleFileNameW(NULL,path,ARRAYSIZE(path));
    if(!end || end>=ARRAYSIZE(path)) return TRUE;
    while(end && path[end-1]!=L'\\' && path[end-1]!=L'/') --end;
    if(end+ARRAYSIZE(filename)>ARRAYSIZE(path)) return TRUE;
    memcpy(path+end,filename,sizeof(filename));
    HANDLE file=CreateFileW(path,GENERIC_READ,FILE_SHARE_READ,NULL,OPEN_EXISTING,
                            FILE_FLAG_SEQUENTIAL_SCAN,NULL);
    if(file==INVALID_HANDLE_VALUE) return TRUE;
    struct {char magic[8];uint32_t version,count;} header;
    LARGE_INTEGER filesize;
    DWORD n;
    if(GetFileSizeEx(file,&filesize)
        && ReadFile(file,&header,sizeof(header),&n,NULL) && n==sizeof(header)
        && !memcmp(header.magic,"GWSRCN01",8) && (header.version==1 || header.version==2)
        && header.count<=SCENERY_LIMIT
        && filesize.QuadPart>=(LONGLONG)(sizeof(header)+(uint64_t)header.count*sizeof(struct SceneryRecord))
        && (header.version==2 || filesize.QuadPart==(LONGLONG)(sizeof(header)
                                  +(uint64_t)header.count*sizeof(struct SceneryRecord)))) {
        static struct SceneryRecord records[SCENERY_LIMIT];
        DWORD length=header.count*sizeof(records[0]);
        if(ReadFile(file,records,length,&n,NULL) && n==length) {
            for(unsigned i=0;i<header.count;++i) {
                struct SceneryRecord r=records[i];
                if(r.kind<CONIFER || r.kind>BUSH
                    || !isfinite(r.base.x+r.base.y+r.base.z+r.yaw)
                    || !(r.size.x>=.05f && r.size.x<=400 && r.size.y>=.05f && r.size.y<=200
                    && r.size.z>=.05f && r.size.z<=400)) continue;
                scenery[scenery_count++]=(struct Scenery){r,.5f*sqrtf(dot(r.size,r.size)),
                                                          sinf(r.yaw),cosf(r.yaw)};
            }
            if(header.version==2) {
                struct {float x0,z0,cell;uint32_t columns,rows,palette[8];} layer;
                if(ReadFile(file,&layer,sizeof(layer),&n,NULL) && n==sizeof(layer)
                    && isfinite(layer.x0+layer.z0+layer.cell) && layer.cell>=.1f && layer.cell<=64
                    && layer.columns>=2 && layer.rows>=2
                    && (uint64_t)layer.columns*layer.rows<=4u*1024u*1024u
                    && filesize.QuadPart==(LONGLONG)(sizeof(header)+(uint64_t)length+sizeof(layer)
                                                    +(uint64_t)layer.columns*layer.rows)) {
                    DWORD bytes=layer.columns*layer.rows;
                    unsigned char *indices=HeapAlloc(GetProcessHeap(),0,bytes);
                    if(indices && ReadFile(file,indices,bytes,&n,NULL) && n==bytes) {
                        surface_layer.x0=layer.x0;
                        surface_layer.z0=layer.z0;
                        surface_layer.cell=layer.cell;
                        surface_layer.columns=layer.columns;
                        surface_layer.rows=layer.rows;
                        memcpy(surface_layer.palette,layer.palette,sizeof(layer.palette));
                        surface_layer.indices=indices;
                    } else if(indices) HeapFree(GetProcessHeap(),0,indices);
                }
            }
        }
    }
    CloseHandle(file);
    return TRUE;
}

struct ReflectionView {
    Vec origin,forward,right,up;
    unsigned width,height;
    float tan_x,tan_y;
};
struct MirrorPixel {float distance;uint32_t color;};
struct RasterBounds {int left,right,top,bottom;};

static int projected_bounds(const struct ReflectionView *view,Vec delta,float radius,
                            struct RasterBounds *r) {
    float d=dot(delta,view->forward);
    if(d+radius<=.12f) return 0;
    if(d<=radius+.12f) {
        *r=(struct RasterBounds){0,(int)view->width-1,0,(int)view->height-1};
        return 1;
    }
    float sx=view->width/(2*view->tan_x),sy=view->height/(2*view->tan_y);
    float u=dot(delta,view->right)/d,v=dot(delta,view->up)/d;
    float relative=radius/(d-radius);
    float x=view->width*.5f+u*sx-.5f,y=view->height*.5f-v*sy-.5f;
    float margin_x=(1+fabsf(u))*relative*sx,margin_y=(1+fabsf(v))*relative*sy;
    r->left=(int)fmaxf(0,ceilf(x-margin_x));
    r->right=(int)fminf((float)(view->width-1),floorf(x+margin_x));
    r->top=(int)fmaxf(0,ceilf(y-margin_y));
    r->bottom=(int)fminf((float)(view->height-1),floorf(y+margin_y));
    return r->left<=r->right && r->top<=r->bottom;
}

static int oriented_bounds(const struct ReflectionView *view,const struct Scenery *sc,
                           Vec delta,struct RasterBounds *bounds) {
    float half_depth=.5f*sc->data.size.z,half_width=.5f*sc->data.size.x;
    Vec x={half_width*sc->cosine,0,-half_width*sc->sine};
    Vec y={0,.5f*sc->data.size.y,0};
    Vec z={half_depth*sc->sine,0,half_depth*sc->cosine};
    float d=dot(delta,view->forward),dx=dot(x,view->forward),dy=dot(y,view->forward),dz=dot(z,view->forward);
    float ux=dot(x,view->right),uy=dot(y,view->right),uz=dot(z,view->right),u=dot(delta,view->right);
    float vx=dot(x,view->up),vy=dot(y,view->up),vz=dot(z,view->up),v=dot(delta,view->up);
    /* Near-plane intersections need conservative bounds, but an oriented
       box completely outside a side plane consumes no raster budget. */
    if(d-fabsf(dx)-fabsf(dy)-fabsf(dz)<=.12f) {
        for(int side=-1;side<=1;side+=2) {
            float tx=side*view->tan_x,ty=side*view->tan_y;
            float support=fabsf(ux-tx*dx)+fabsf(uy-tx*dy)+fabsf(uz-tx*dz);
            if(side*(u-tx*d)>support) return 0;
            support=fabsf(vx-ty*dx)+fabsf(vy-ty*dy)+fabsf(vz-ty*dz);
            if(side*(v-ty*d)>support) return 0;
        }
        return 1;
    }
    float xmin=FLT_MAX,xmax=-FLT_MAX,ymin=FLT_MAX,ymax=-FLT_MAX;
    for(int sx=-1;sx<=1;sx+=2)
        for(int sy=-1;sy<=1;sy+=2)
            for(int sz=-1;sz<=1;sz+=2) {
                float inv=1/(d+sx*dx+sy*dy+sz*dz);
                float a=(u+sx*ux+sy*uy+sz*uz)*inv;
                float b=(v+sx*vx+sy*vy+sz*vz)*inv;
                xmin=fminf(xmin,a);xmax=fmaxf(xmax,a);
                ymin=fminf(ymin,b);ymax=fmaxf(ymax,b);
            }
    float scale_x=view->width/(2*view->tan_x),scale_y=view->height/(2*view->tan_y);
    float cx=view->width*.5f-.5f,cy=view->height*.5f-.5f;
    bounds->left=(int)fmaxf((float)bounds->left,ceilf(cx+xmin*scale_x));
    bounds->right=(int)fminf((float)bounds->right,floorf(cx+xmax*scale_x));
    bounds->top=(int)fmaxf((float)bounds->top,ceilf(cy-ymax*scale_y));
    bounds->bottom=(int)fminf((float)bounds->bottom,floorf(cy-ymin*scale_y));
    return bounds->left<=bounds->right && bounds->top<=bounds->bottom;
}

static int clip_slab(float o,float d,float low,float high,float *enter,float *leave) {
    if(fabsf(d)<.000001f) return o>=low && o<=high;
    float inv=1/d, a=(low-o)*inv,b=(high-o)*inv;
    *enter=fmaxf(*enter,fminf(a,b));
    *leave=fminf(*leave,fmaxf(a,b));
    return *enter<=*leave;
}

static float scenery_box(Vec o,Vec d,float width,float height,float depth,float limit) {
    float enter=.12f,leave=limit;
    if(clip_slab(o.x,d.x,-width,width,&enter,&leave)
        && clip_slab(o.y,d.y,0,height,&enter,&leave)
        && clip_slab(o.z,d.z,-depth,depth,&enter,&leave)) return enter;
    return limit;
}

static float scenery_ellipsoid(Vec o,Vec d,Vec centre,Vec size,float limit) {
    Vec offset=sub(o,centre);
    o=(Vec){offset.x*size.x,offset.y*size.y,offset.z*size.z};
    d=(Vec){d.x*size.x,d.y*size.y,d.z*size.z};
    float a=dot(d,d),b=dot(o,d),c=dot(o,o)-1,discriminant=b*b-a*c;
    if(discriminant<0 || !a) return limit;
    float t=(-b-sqrtf(discriminant))/a;
    return t>=.12f && t<limit?t:limit;
}

static float scenery_cone(Vec o,Vec d,float low,float high,float radius,float limit) {
    float scale_y=radius/(high-low);
    float ey=(high-o.y)*scale_y,dy=d.y*scale_y;
    float a=d.x*d.x+d.z*d.z-dy*dy,b=o.x*d.x+o.z*d.z+ey*dy;
    float c=o.x*o.x+o.z*o.z-ey*ey,disc=b*b-a*c;
    if(disc>=0 && fabsf(a)>.0000001f) {
        float root=sqrtf(disc),t=(-b-copysignf(root,a))/a;
        float y=o.y+t*d.y;
        if(t>=.12f && t<limit && y>=low && y<=high) return t;
        t=(-b+copysignf(root,a))/a;
        y=o.y+t*d.y;
        if(t>=.12f && t<limit && y>=low && y<=high) limit=t;
    }
    if(fabsf(d.y)>.000001f) {
        float t=(low-o.y)/d.y,x=o.x+t*d.x,z=o.z+t*d.z;
        if(t>=.12f && t<limit && x*x+z*z<=radius*radius) limit=t;
    }
    return limit;
}

static float scenery_roof(Vec o,Vec d,float limit) {
    const float pitch=.27f;
    float enter=.12f,leave=limit;
    if(clip_slab(o.x,d.x,-1,1,&enter,&leave)
        && clip_slab(o.y,d.y,.73f,1,&enter,&leave)
        && clip_slab(o.z,d.z,-1,1,&enter,&leave)
        && clip_slab(o.y+pitch*o.x,d.y+pitch*d.x,0,1,&enter,&leave)
        && clip_slab(o.y-pitch*o.x,d.y-pitch*d.x,0,1,&enter,&leave)) return enter;
    return limit;
}

static uint32_t scenery_rgba(uint32_t rgb,uint32_t fallback) {
    if(!(rgb&0xffffff)) rgb=fallback;
    return 0xff000000|((rgb>>16)&255)|(rgb&0xff00)|((rgb&255)<<16);
}

static uint32_t cabin_wall(Vec p,uint32_t color) {
    /* A doorway and window recesses make the house legible at mirror scale. */
    int end=fabsf(p.z)>.997f;
    float along=fabsf(end?p.x:p.z);
    if(end && p.z<0 && along<.19f && p.y>.025f && p.y<.48f)
        return tint(color,.53f);
    if(p.y>.36f && p.y<.59f && along>.35f && along<.68f) {
        if(p.y<.385f || p.y>.565f || along<.39f || along>.64f) return tint(color,.55f);
        return 0xff867969;
    }
    return color;
}

static void shade_scenery(const struct Scenery *sc,Vec o,Vec d,struct MirrorPixel *pixel) {
    const uint32_t primary_rgb[]={0,0x37592e,0x557441,0xae9f89,0x8e8477,0x706b5a,0x637e4b};
    const uint32_t secondary_rgb[]={0,0x65513b,0x66543d,0x4d5051,0x625d53,0x888173,0x435a33};
    unsigned kind=sc->data.kind;
    float limit=pixel->distance,solid=limit,detail=limit;
    switch(kind) {
    case CONIFER:
        solid=scenery_cone(o,d,.18f,.70f,1.0f,limit);
        solid=scenery_cone(o,d,.39f,.86f,.73f,solid);
        solid=scenery_cone(o,d,.59f,1.0f,.50f,solid);
        detail=scenery_box(o,d,.09f,.32f,.09f,solid);
        break;
    case BROADLEAF:
        solid=scenery_ellipsoid(o,d,(Vec){-.32f,.63f,-.17f},(Vec){1.56f,3.8f,1.36f},limit);
        solid=scenery_ellipsoid(o,d,(Vec){.25f,.69f,.19f},(Vec){1.37f,3.23f,1.24f},solid);
        solid=scenery_ellipsoid(o,d,(Vec){.07f,.77f,-.24f},(Vec){1.73f,4.35f,1.51f},solid);
        detail=scenery_box(o,d,.11f,.65f,.11f,solid);
        break;
    case BUSH:
        solid=scenery_ellipsoid(o,d,(Vec){-.25f,.49f,-.17f},(Vec){1.33f,2.16f,1.28f},limit);
        solid=scenery_ellipsoid(o,d,(Vec){.19f,.55f,.20f},(Vec){1.26f,2.35f,1.31f},solid);
        break;
    case BOULDER:
        solid=scenery_ellipsoid(o,d,(Vec){0,.5f,0},(Vec){1,2,1},limit);
        break;
    case BUILDING:
        solid=scenery_box(o,d,1,.73f,1,limit);
        detail=scenery_roof(o,d,solid);
        break;
    case BOX:
        solid=scenery_box(o,d,1,1,1,limit);
        break;
    }
    float distance=fminf(solid,detail);
    if(distance>=limit) return;
    Vec p=add(o,scale(d,distance));
    uint32_t color=detail<solid?scenery_rgba(sc->data.secondary,secondary_rgb[kind])
                               :scenery_rgba(sc->data.primary,primary_rgb[kind]);
    float brightness=.78f+.20f*p.y-.18f*p.x+.08f*p.z;
    if(kind==BUILDING && solid<=detail) color=cabin_wall(p,color);
    if(kind==BOX || kind==BUILDING) {
        if(fabsf(p.x)>.997f) brightness*=p.x<0?1.04f:.83f;
        else if(fabsf(p.z)>.997f) brightness*=p.z<0?.89f:1.03f;
    } else {
        uint32_t grain=(uint32_t)(int32_t)floorf(p.x*16)*1664525u
                       +(uint32_t)(int32_t)floorf(p.y*21)*1013904223u
                       +(uint32_t)(int32_t)floorf(p.z*16)*2246822519u;
        brightness+=((float)((grain^(grain>>16))&31)-15.5f)*.006f;
    }
    pixel->distance=distance;
    pixel->color=tint(color,brightness);
}

static void draw_scenery(const struct ReflectionView *view,const Vec *rays,struct MirrorPixel *pixels) {
    /* Preserve the density of the mirror pass on the larger reversing screen. */
    unsigned area=view->width*view->height;
    unsigned foliage=FOLIAGE_PIXEL_BUDGET*area/(VIEW_W*VIEW_H);
    unsigned structures=STRUCTURE_PIXEL_BUDGET*area/(VIEW_W*VIEW_H);
    unsigned props=PROP_PIXEL_BUDGET*area/(VIEW_W*VIEW_H);
    for(unsigned i=0;i<scenery_count;++i) {
        const struct Scenery *sc=&scenery[i];
        /* Each class gets geometry time. Foliage cannot exhaust the house
           budget, but nearer branches still win the same depth comparison. */
        unsigned kind=sc->data.kind;
        unsigned *remaining=kind==BUILDING?&structures:kind==BOX?&props:&foliage;
        if(!*remaining) continue;
        Vec base=sc->data.base,size=sc->data.size;
        Vec delta={base.x-view->origin.x,base.y+.5f*size.y-view->origin.y,base.z-view->origin.z};
        float reach=SCENERY_RANGE+sc->bound;
        if(dot(delta,delta)>reach*reach) continue;
        struct RasterBounds bounds;
        if(!projected_bounds(view,delta,sc->bound,&bounds)
            || !oriented_bounds(view,sc,delta,&bounds)) continue;
        float closest=fmaxf(.12f,sqrtf(dot(delta,delta))-sc->bound);
        Vec inverse={2/size.x,1/size.y,2/size.z};
        Vec o=turn(sub(view->origin,base),-sc->sine,sc->cosine);
        o=(Vec){o.x*inverse.x,o.y*inverse.y,o.z*inverse.z};
        for(int y=bounds.top;y<=bounds.bottom && *remaining;++y)
            for(int x=bounds.left;x<=bounds.right && *remaining;++x) {
                unsigned pos=(unsigned)y*view->width+(unsigned)x;
                if(pixels[pos].distance<=closest) continue;
                --*remaining;
                Vec d=turn(rays[pos],-sc->sine,sc->cosine);
                d=(Vec){d.x*inverse.x,d.y*inverse.y,d.z*inverse.z};
                shade_scenery(sc,o,d,&pixels[pos]);
            }
    }
}
#endif
