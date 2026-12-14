#ifndef EC530_FLEET_DRAW_H
#define EC530_FLEET_DRAW_H

/* Low-detail reflection meshes for the 160x100 mirrors and reversing cameras.
   +Z is the front of the vehicle. Positions are live, never map spawns. */
enum FleetShape {
    F_K440, F_MAN, F_RIGID, F_TRACTOR, F_PICKUP, F_HAULER, F_LOADER, F_DOZER,
    F_EXCAVATOR, F_EWR, F_CRANE, F_UK, F_PLATFORM, F_LOWLOADER, F_BODY
};
enum {F_STEEL=0x43494f, F_DARK=0x22252a, F_TYRE=0x25272a, F_GLASS=0x435b68,
      F_CHROME=0xb8bcc1, F_YELLOW=0xe7a627, F_RED=0xd9372d};

static int fleet_named(const unsigned char *id,const char *name,int suffix) {
    uint64_t size=read64(id+8);
    const char *ptr=(const char *)(uintptr_t)read64(id);
    size_t length=strlen(name);
    return ptr && size>=length && size<=96 &&
           !memcmp(ptr+(suffix?size-length:0),name,length);
}

static float fleet_angle(float angle) {
    return fabsf(angle)<100.f?angle:0.f;
}

static int fleet_machine(const unsigned char *m,struct ReflectedVehicle *p) {
    float yaw=at(m,0x5a0),pitch=at(m,0x5a4),roll=at(m,0x5a8);
    if(!isfinite(yaw+pitch+roll)) return 0;
    float cy=cosf(yaw),sy=sinf(yaw),cr=cosf(roll),sr=sinf(roll);
    float cp=cosf(pitch),sp=sinf(pitch);
    p->axis[0]=turn((Vec){cr,-sr,0},sy,cy);
    p->axis[1]=turn((Vec){sr*cp,cr*cp,sp},sy,cy);
    p->axis[2]=cross(p->axis[0],p->axis[1]);
    p->paint=F_YELLOW;
    switch(m[0x616]) {
    case 9:
        p->shape=fleet_named(m+8,"-man8",1)?F_MAN:F_K440;
        p->paint=p->shape==F_MAN?0xe4e4de:F_RED;
        p->tip=fminf(.97f,fmaxf(0,at(m,0x5e4)));
        break;
    case 10: case 16: case 18:
        p->shape=F_TRACTOR;
        p->paint=fleet_named(m+8,"-scania-xt-6x4",1)?0xf1f0e6:0xdededa;
        break;
    case 11: case 22: case 23:
        p->shape=m[0x616]==22?F_RIGID:F_PICKUP;
        p->paint=m[0x616]==22?0xd52439:0xb4bbc5;
        if(m[0x616]==22) p->tip=fminf(.90757f,fmaxf(0,at(m,0x5e4)));
        break;
    case 21: p->shape=F_HAULER; break;
    case 0: case 1: case 13: case 14: case 25: case 27:
        p->shape=fleet_named(m+8,"-volvo-ewr130e",1)?F_EWR:F_EXCAVATOR;
        p->slew=fleet_angle(at(m,0x5dc));
        p->boom=fleet_angle(at(m,0x5c8));
        p->stick=fleet_angle(at(m,0x5d4));
        p->bucket=fleet_angle(at(m,0x5d8));
        break;
    case 15: case 29: p->shape=F_LOADER; break;
    case 6: case 19: case 26: case 30: p->shape=F_DOZER; break;
    case 20: p->shape=F_CRANE; break;
    default: return 0;
    }
    return 1;
}

static int fleet_trailer(const unsigned char *m,struct ReflectedVehicle *p) {
    Vec q={at(m,0x178),at(m,0x17c),at(m,0x180)};
    float w=at(m,0x184),n=dot(q,q)+w*w;
    if(!(n>.98f && n<1.02f) || m[0x230]>1) return 0;
    for(unsigned i=0;i<3;++i) {
        Vec a={0}; if(i==0) a.x=1; else if(i==1) a.y=1; else a.z=1;
        p->axis[i]=add(a,scale(cross(q,add(cross(q,a),scale(a,w))),2.f/n));
    }
    p->shape=m[0x230]?F_PLATFORM:F_LOWLOADER;
    p->paint=0x858b92;
    if(fleet_named(m+0x48,"runtime-aggregate-tipper-",0)) {
        p->shape=F_UK;
        p->paint=0xb0b6bd;
        p->tip=(1.f-fminf(1,fmaxf(0,at(m,GW_TRAILER_BED_PHASE))))*.855211f;
    } else if(fleet_named(m+0x48,"runtime-low-loader-0",0)) {
        p->shape=F_BODY;
    }
    return 1;
}

static void sample_fleet(const unsigned char *world,const unsigned char *self,Vec root,
                         struct ReflectedFleet *out) {
    /* Sorted nearest first for predictable work in a busy yard. Never follow
       a stale renderer pointer or store an ID pointer across the tick. */
    out->count=0;
    for(unsigned trailer=0;trailer<2;++trailer) {
        uint64_t count=read64(world+(trailer?GW_WORLD_TRAILER_COUNT:GW_WORLD_FLEET_COUNT));
        const unsigned char *m=(const unsigned char *)(uintptr_t)
            read64(world+(trailer?GW_WORLD_TRAILERS:GW_WORLD_FLEET));
        if(!m || !count || count>4096) continue;
        unsigned stride=trailer?GW_TRAILER_STRIDE:0x620;
        for(uint64_t i=0;i<count;++i,m+=stride) {
            if(!trailer && (m==self || m[0x604] || (read64(m)>>63))) continue;
            struct ReflectedVehicle p={0};
            memcpy(&p.position,m+(trailer?0x188:0x594),sizeof(Vec));
            Vec delta=sub(p.position,root);
            p.distance2=dot(delta,delta);
            if(!(p.distance2<96.f*96.f)) continue;
            unsigned index=out->count;
            if(index==FLEET_LIMIT && p.distance2>=out->items[index-1].distance2) continue;
            if(!(trailer?fleet_trailer(m,&p):fleet_machine(m,&p))) continue;
            while(index && p.distance2<out->items[index-1].distance2) {
                if(index<FLEET_LIMIT) out->items[index]=out->items[index-1];
                --index;
            }
            out->items[index]=p;
            if(out->count<FLEET_LIMIT) ++out->count;
        }
    }
}

struct FleetRaster {
    const struct ReflectionView *view;
    const Vec *rays;
    struct MirrorPixel *pixels;
};
struct FleetFrame {
    const struct FleetRaster *raster;
    Vec base,x,y,z;
};

static Vec fleet_vector(const struct FleetFrame *f,Vec p) {
    return (Vec){dot(p,f->x),dot(p,f->y),dot(p,f->z)};
}
static Vec fleet_point(const struct FleetFrame *f,float x,float y,float z) {
    return add(f->base,add(scale(f->x,x),add(scale(f->y,y),scale(f->z,z))));
}
static struct FleetFrame fleet_hinge(struct FleetFrame f,float y,float z,float angle) {
    f.base=fleet_point(&f,0,y,z);
    f.y=add(scale(f.y,cosf(angle)),scale(f.z,sinf(angle)));
    f.z=cross(f.x,f.y);
    return f;
}

/* Project each oriented part tightly before casting rays in its local frame.
   Near-plane crossings keep conservative bounds. All passes use metres along
   the same unit ray including glass, the excavator itself, loose soil and trees. */
static void fleet_part(const struct FleetFrame *f,Vec centre,Vec h,unsigned rgb,int wheel) {
    const struct FleetRaster *r=f->raster;
    const struct ReflectionView *v=r->view;
    Vec delta=sub(centre,v->origin);
    float radius=sqrtf(dot(h,h));
    struct RasterBounds b;
    if(!projected_bounds(v,delta,radius,&b)) return;
    float z=dot(delta,v->forward);
    if(z>radius+.12f) {
        Vec d={dot(delta,v->right),dot(delta,v->up),z};
        Vec dx=scale((Vec){dot(f->x,v->right),dot(f->x,v->up),dot(f->x,v->forward)},h.x);
        Vec dy=scale((Vec){dot(f->y,v->right),dot(f->y,v->up),dot(f->y,v->forward)},h.y);
        Vec dz=scale((Vec){dot(f->z,v->right),dot(f->z,v->up),dot(f->z,v->forward)},h.z);
        float xl=FLT_MAX,xh=-FLT_MAX,yl=FLT_MAX,yh=-FLT_MAX;
        for(unsigned i=0;i<8;i++) {
            Vec a=add(d,i&1?dx:scale(dx,-1));
            a=add(a,i&2?dy:scale(dy,-1));
            a=add(a,i&4?dz:scale(dz,-1));
            float x=a.x/a.z,y=a.y/a.z;
            xl=fminf(xl,x);xh=fmaxf(xh,x);
            yl=fminf(yl,y);yh=fmaxf(yh,y);
        }
        b.left=(int)fmaxf(0,ceilf(.5f*v->width*(1+xl/v->tan_x)-.5f));
        b.right=(int)fminf((float)v->width-1,floorf(.5f*v->width*(1+xh/v->tan_x)-.5f));
        b.top=(int)fmaxf(0,ceilf(.5f*v->height*(1-yh/v->tan_y)-.5f));
        b.bottom=(int)fminf((float)v->height-1,floorf(.5f*v->height*(1-yl/v->tan_y)-.5f));
    }
    float near_distance=sqrtf(dot(delta,delta))-radius;
    Vec eye=fleet_vector(f,scale(delta,-1));
    Vec sun=fleet_vector(f,(Vec){-.55f,.69f,.47f});
    uint32_t paint=scenery_rgba(rgb,rgb);
    for(int y=b.top;y<=b.bottom;++y) for(int x=b.left;x<=b.right;++x) {
        unsigned pos=(unsigned)y*v->width+(unsigned)x;
        struct MirrorPixel *pixel=r->pixels+pos;
        if(pixel->distance<=near_distance) continue;
        Vec ray=fleet_vector(f,r->rays[pos]);
        float enter=.12f,leave=pixel->distance;
        if(!clip_slab(eye.x,ray.x,-h.x,h.x,&enter,&leave)) continue;
        float light;
        uint32_t color=paint;
        if(wheel) {
            float a=ray.y*ray.y+ray.z*ray.z;
            float b0=eye.y*ray.y+eye.z*ray.z,c=eye.y*eye.y+eye.z*eye.z-h.y*h.y;
            float disc=b0*b0-a*c;
            if(disc<0) continue;
            if(a>1e-7f) {
                float root=sqrtf(disc);
                enter=fmaxf(enter,(-b0-root)/a);
                if(enter>fminf(leave,(-b0+root)/a)) continue;
            } else if(c>0) continue;
            Vec p=add(eye,scale(ray,enter));
            if(fabsf(p.x)>h.x-.002f) {
                float u=(p.y*p.y+p.z*p.z)/(h.y*h.y);
                if(u<.32f) color=scenery_rgba(u<.07f?F_STEEL:F_CHROME,F_STEEL);
                light=p.x<0?-sun.x:sun.x;
            } else light=(sun.y*p.y+sun.z*p.z)/h.y;
        } else {
            if(!clip_slab(eye.y,ray.y,-h.y,h.y,&enter,&leave)
               || !clip_slab(eye.z,ray.z,-h.z,h.z,&enter,&leave)) continue;
            Vec p=add(eye,scale(ray,enter));
            if(fabsf(p.y)>h.y-.001f) light=p.y<0?-sun.y:sun.y;
            else if(fabsf(p.x)>h.x-.001f) light=p.x<0?-sun.x:sun.x;
            else light=p.z<0?-sun.z:sun.z;
        }
        if(enter>=pixel->distance) continue;
        pixel->distance=enter;
        pixel->color=tint(color,.73f+.46f*fmaxf(0,light));
    }
}

static void fleet_box(const struct FleetFrame *f,float x,float y,float z,
                      float width,float height,float length,unsigned rgb) {
    fleet_part(f,fleet_point(f,x,y,z),(Vec){width*.5f,height*.5f,length*.5f},rgb,0);
}
static void fleet_axle(const struct FleetFrame *f,float z,float track,float radius) {
    for(int side=-1;side<=1;side+=2)
        fleet_part(f,fleet_point(f,side*.5f*track,radius,z),(Vec){radius*.35f,radius,radius},F_TYRE,1);
}

static void fleet_bed(struct FleetFrame f,float rear,float floor,float length,float height,
                      float angle,unsigned paint) {
    struct FleetFrame bed=fleet_hinge(f,floor,rear,-angle);
    fleet_box(&bed,0,0,length*.5f,2.49f,.15f,length,F_STEEL);
    fleet_box(&bed,0,height*.5f,.04f,2.40f,height,.08f,paint);
    fleet_box(&bed,0,height*.55f,length,2.44f,height*1.12f,.10f,paint);
    for(int side=-1;side<=1;side+=2) {
        fleet_box(&bed,side*1.19f,height*.5f,length*.5f,.09f,height,length,paint);
        fleet_box(&bed,side*1.19f,height,length*.5f,.18f,.09f,length,F_CHROME);
        if(length<7.f) for(unsigned i=0;i<=5;++i)
            fleet_box(&bed,side*1.24f,height*.5f,length*i*.2f,.08f,height,.085f,0x91979d);
    }
}

static void fleet_lorry(struct FleetFrame f,const struct ReflectedVehicle *v) {
    int small=v->shape==F_RIGID;
    int tractor=v->shape==F_TRACTOR;
    float nose=small?2.94f:tractor?3.45f:4.43f;
    float tail=small?-3.31f:tractor?-3.20f:-4.37f;
    float roof=small?3.06f:tractor?3.78f:3.44f;
    float length=small?1.84f:2.13f;
    float centre=nose-length*.5f;
    float glass=roof-.94f;
    if(small) fleet_box(&f,0,.82f,-.52f,1.10f,.64f,4.60f,F_STEEL);
    else fleet_box(&f,0,.83f,(tail+nose)*.5f,1.50f,.48f,nose-tail,F_STEEL);
    fleet_box(&f,0,(glass+.68f)*.5f,centre,2.34f,glass-.68f,length,v->paint);
    fleet_box(&f,0,glass+.42f,centre,2.26f,.87f,length-.10f,F_GLASS);
    fleet_box(&f,0,roof-.085f,centre,2.31f,.17f,length-.07f,v->paint);
    fleet_box(&f,0,glass+.40f,nose-length+.15f,2.32f,.95f,.32f,v->paint);
    fleet_box(&f,0,.60f,nose-.14f,2.40f,.29f,.35f,F_STEEL);
    fleet_box(&f,0,1.15f,nose,1.52f,.75f,.10f,F_DARK);
    for(int side=-1;side<=1;side+=2) {
        fleet_box(&f,side*1.1f,glass+.4f,nose-.09f,.10f,.88f,.16f,v->paint);
        fleet_box(&f,side*1.32f,glass+.37f,nose-.18f,.16f,.41f,.13f,F_DARK);
        fleet_box(&f,side*.96f,.93f,nose,.28f,.19f,.07f,0xffebb6);
        fleet_box(&f,side*1.04f,.75f,tail,.32f,.17f,.12f,0xef2824);
        fleet_box(&f,side*.94f,.80f,0,.45f,.61f,1.5f,0x929498);
    }
    fleet_axle(&f,small?1.623f:tractor?2.10f:3.00f,small?2.f:2.03f,small?.529f:.55f);
    fleet_axle(&f,small?-1.623f:-2.40f,small?1.78f:2.f,small?.529f:.55f);
    if(!small) {
        fleet_axle(&f,-1.05f,2.f,.55f);
        if(!tractor) fleet_axle(&f,1.58f,2.f,.55f);
    }
    if(tractor) fleet_box(&f,0,1.27f,-1.65f,1.2f,.15f,1.0f,F_DARK);
    else if(v->shape==F_MAN) fleet_box(&f,0,1.19f,-1.08f,1.12f,.24f,6.0f,F_STEEL);
    else if(small) {
        /* The DT-44 pivots one metre inboard of the tailgate. */
        struct FleetFrame bed=fleet_hinge(f,1.059455f,-2.266655f,-v->tip);
        fleet_bed(bed,-1.043345f,.11f,4.42f,1.20f,0,0xc0bfc0);
    } else fleet_bed(f,tail,1.17f,nose-tail-length-.36f,1.51f,v->tip,0xc0bfc0);
}

static void fleet_towed(struct FleetFrame f,const struct ReflectedVehicle *v) {
    if(v->shape==F_BODY) {
        fleet_bed(f,-2.8f,.12f,5.6f,1.3f,0,v->paint);
        return;
    }
    int uk=v->shape==F_UK;
    float length=uk?9.13f:v->shape==F_LOWLOADER?11.95f:9.9f;
    float centre=uk?1.11f:0;
    float floor=uk?1.48f:v->shape==F_LOWLOADER?.88f:1.24f;
    fleet_box(&f,0,floor-.26f,centre,1.50f,.35f,length,F_STEEL);
    if(uk) fleet_bed(f,-3.35f,floor,8.94f,2.03f,v->tip,v->paint);
    else fleet_box(&f,0,floor,centre,2.58f,.20f,length,0x8c8b84);
    for(unsigned i=0;i<3;++i)
        fleet_axle(&f,centre-length*.5f+.86f+1.20f*i,2.06f,uk?.51f:.44f);
    fleet_box(&f,0,.65f,centre-length*.5f,2.37f,.19f,.20f,F_STEEL);
}

static void fleet_excavator(struct FleetFrame f,const struct ReflectedVehicle *v) {
    if(v->shape==F_EWR) {
        fleet_axle(&f,-1.36f,2.23f,.51f);
        fleet_axle(&f,1.37f,2.23f,.51f);
    } else for(int side=-1;side<=1;side+=2)
        fleet_box(&f,side*1.23f,.5f,0,.81f,1.f,5.20f,F_DARK);
    fleet_box(&f,0,.85f,0,2.5f,.70f,3.84f,F_STEEL);
    f.x=add(scale(f.x,cosf(v->slew)),scale(f.z,-sinf(v->slew)));
    f.z=cross(f.x,f.y);
    fleet_box(&f,0,1.82f,-1.13f,3.20f,1.55f,4.22f,v->paint);
    fleet_box(&f,0,1.83f,-3.13f,3.23f,1.60f,.55f,F_STEEL);
    fleet_box(&f,1.05f,2.61f,.52f,1.28f,1.92f,1.91f,F_GLASS);
    fleet_box(&f,1.05f,3.62f,.52f,1.33f,.16f,2.03f,v->paint);
    struct FleetFrame boom=fleet_hinge(f,2.f,.35f,v->boom);
    fleet_box(&boom,0,.4f,2.75f,.62f,.78f,5.7f,v->paint);
    struct FleetFrame stick=fleet_hinge(boom,.4f,5.5f,v->stick);
    fleet_box(&stick,0,0,1.45f,.53f,.62f,3.f,v->paint);
    struct FleetFrame bucket=fleet_hinge(stick,0,2.9f,v->bucket);
    fleet_box(&bucket,0,-.25f,.48f,1.75f,.88f,1.15f,F_STEEL);
}

static void draw_fleet(const struct ReflectedFleet *fleet,const struct ReflectionView *view,
                       const Vec *rays,struct MirrorPixel *pixels) {
    const struct FleetRaster raster={view,rays,pixels};
    for(unsigned i=0;i<fleet->count;++i) {
        const struct ReflectedVehicle *v=fleet->items+i;
        struct RasterBounds bounds;
        float radius=(v->shape==F_EXCAVATOR || v->shape==F_EWR || v->shape==F_UK)?13.f:8.f;
        if(!projected_bounds(view,sub(v->position,view->origin),radius,&bounds)) continue;
        struct FleetFrame f={&raster,v->position,v->axis[0],v->axis[1],v->axis[2]};
        switch(v->shape) {
        case F_TRACTOR: case F_MAN: case F_K440: case F_RIGID: fleet_lorry(f,v); break;
        case F_UK: case F_LOWLOADER: case F_BODY: case F_PLATFORM: fleet_towed(f,v); break;
        case F_EXCAVATOR: case F_EWR: fleet_excavator(f,v); break;
        default:
            fleet_box(&f,0,1.07f,0,2.6f,1.35f,5.40f,v->paint);
            fleet_box(&f,0,2.20f,.43f,1.86f,1.78f,2.1f,F_GLASS);
            fleet_box(&f,0,3.14f,.43f,1.94f,.21f,2.18f,v->paint);
            fleet_axle(&f,-1.84f,2.15f,.74f);
            fleet_axle(&f,1.84f,2.15f,.74f);
            if(v->shape==F_LOADER || v->shape==F_DOZER)
                fleet_box(&f,0,.6f,3.52f,3.08f,1.19f,1.05f,F_STEEL);
            break;
        }
    }
}
#endif
