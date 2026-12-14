#ifndef FW30_MIRROR_DRAW_H
#define FW30_MIRROR_DRAW_H

/* The two mirrors are mounted to the upper, not the tracks. The model
   uses a taller and more forward glass at the driver's door. Render the
   nearby body in upper coordinates so it cannot rotate away from the cab. */
static void fw30_box(struct FleetFrame *top,float x,float y,float z,float w,float h,float d,unsigned colour){
    fleet_box(top,x*.666f,y*.748f,z*.58f,w*.666f,h*.748f,d*.58f,colour);
}
static void draw_fw30_upper(const struct FleetRaster *r) {
    struct FleetFrame top={r,{0,0,0},{1,0,0},{0,1,0},{0,0,1}};
    const unsigned paint=0xfdb620,graphite=0x414144;
    /* Counterweight, side cabinets and the black rubbing strip. */
    fw30_box(&top,0,2.72f,-4.42f,3.74f,1.54f,1.42f,graphite);
    fw30_box(&top,0,2.11f,-1.25f,4.32f,.37f,6.50f,graphite);
    fw30_box(&top,0,2.93f,-2.01f,4.14f,1.30f,4.10f,paint);
    fw30_box(&top,0,3.67f,-2.24f,3.78f,.21f,3.52f,graphite);
    fw30_box(&top,1.42f,3.19f,1.50f,1.22f,1.85f,2.10f,0x5e727b);
    fw30_box(&top,1.42f,4.14f,1.50f,1.29f,.14f,2.18f,graphite);
    fw30_box(&top,1.42f,2.64f,1.50f,1.28f,.88f,2.10f,graphite);
    for(unsigned i=0;i<3;++i)
        fw30_box(&top,2.04f,3.48f,.49f+i*.94f,.07f,1.31f,.09f,graphite);
    for(int side=-1;side<=1;side+=2) {
        /* Perforated walkways with individual tread edges. */
        fw30_box(&top,side*2.28f,1.93f,-1.54f,.36f,.09f,4.05f,F_DARK);
        for(unsigned j=0;j<19;++j)
            fw30_box(&top,side*2.28f,1.99f,.41f-j*.218f,.38f,.044f,.17f,F_STEEL);
        fw30_box(&top,side*2.09f,2.94f,-2.98f,.075f,1.19f,1.43f,graphite);
        for(unsigned j=0;j<5;++j)
            fw30_box(&top,side*2.14f,2.59f+j*.16f,-2.98f,.044f,.048f,1.25f,F_DARK);
        fw30_box(&top,side*2.12f,3.07f,-.85f,.052f,1.58f,.052f,0xe85a00);
        fw30_box(&top,side*2.12f,3.85f,-1.58f,.052f,.052f,1.51f,0xe85a00);
    }
}

static void draw_fw30_tracks(const struct FleetRaster *r,float slew) {
    struct FleetFrame top={r,{0,0,0},{1,0,0},{0,1,0},{0,0,1}};
    struct FleetFrame tracks=top;
    tracks.x=turn(top.x,-sinf(slew),cosf(slew));
    tracks.z=turn(top.z,-sinf(slew),cosf(slew));
    for(int side=-1;side<=1;side+=2) {
        fleet_box(&tracks,side*1.295f,.46f,0,.8f,.87f,4.88f,F_DARK);
        for(int i=-8;i<=8;++i)
            fleet_box(&tracks,side*1.295f,.89f,i*.267f,.8f,.08f,.23f,0x414144);
    }
}

struct FW30XMirror {
    Vec rays[VIEW_W*VIEW_H];
    struct MirrorPixel upper[VIEW_W*VIEW_H],shell[VIEW_W*VIEW_H];
    int ready;
    float track_slew;
};

static void draw_fw30_mirror(const struct Scene *s,uint32_t *canvas,unsigned which) {
    static const Vec centres[]={{1.68f,2.86f,1.483f},
                                {-1.433f,2.343f,.156f}};
    static const Vec normals[]={{-.148799f,-.329397f,-.932393f},
                                {.349697f,-.071999f,-.934092f}};
    Vec centre=add(centres[which],scale(normals[which],.055f));
    /* Small offset towards the convex outer edge clears the mirror housing. */
    centre.x+=which?-.09f:.09f;
    Vec forward=unit((Vec){which?-.31f:.26f,which?-.22f:-.30f,-1});
    Vec right=unit(cross((Vec){0,1,0},forward));
    Vec up=cross(forward,right);
    struct ReflectionView camera={centre,forward,right,up,VIEW_W,VIEW_H,.54f,.91f};
    static struct MirrorPixel samples[VIEW_H*VIEW_W];
    static Vec rays[VIEW_H*VIEW_W];
    /* The mirrors and upper stay rigid together. Cache depth, not just
       colour, so live objects can still pass in front of the tracks. */
    static struct FW30XMirror cache[2];
    struct FW30XMirror *m=cache+which;
    if(!m->ready) {
        for(unsigned y=0;y<VIEW_H;++y) {
            float dy=(1.f-2.f*(y+.5f)/VIEW_H)*camera.tan_y;
            for(unsigned x=0;x<VIEW_W;++x) {
                float dx=(2.f*(x+.5f)/VIEW_W-1.f)*camera.tan_x;
                unsigned pos=y*VIEW_W+x;
                m->rays[pos]=unit(add(forward,add(scale(right,dx),scale(up,dy))));
                m->upper[pos]=(struct MirrorPixel){SCENERY_RANGE,0xffcaa777};
            }
        }
        const struct FleetRaster upper={&camera,m->rays,m->upper};
        draw_fw30_upper(&upper);
    }
    if(!m->ready || fabsf(m->track_slew-s->slew)>=TRACK_REFRESH_RADIANS) {
        memcpy(m->shell,m->upper,sizeof m->shell);
        const struct FleetRaster tracks={&camera,m->rays,m->shell};
        draw_fw30_tracks(&tracks,s->slew);
        m->track_slew=s->slew;
        m->ready=1;
    }
    memcpy(samples,m->shell,sizeof samples);
    /* The world and local depth buffers use the same metric ray length. */
    camera.origin=add(s->root,camera_world(s,centre));
    camera.forward=camera_world(s,forward);
    camera.right=camera_world(s,right);
    camera.up=camera_world(s,up);
    Vec ax=camera_world(s,(Vec){1,0,0}),ay=camera_world(s,(Vec){0,1,0});
    Vec az=cross(ax,ay);
    for(unsigned i=0;i<VIEW_W*VIEW_H;++i) {
        Vec p=m->rays[i];
        rays[i]=add(scale(ax,p.x),add(scale(ay,p.y),scale(az,p.z)));
    }
    draw_reflected_world(s,&camera,rays,samples,canvas);
}
#endif
