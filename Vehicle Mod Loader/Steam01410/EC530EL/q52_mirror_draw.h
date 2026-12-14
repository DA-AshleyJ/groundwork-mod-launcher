/* Dunfell Q52. The fixed rear frame and both glass surfaces move together.
   Mirror projections sit outboard of the rails so the steps, rear corners and
   ground can be seen together. The texture axes are transposed to put its
   long edge along the vertical axis of the glass. */
#include "q52_mirror_shell.h"
struct Q52MirrorCache {
    Vec rays[WIDTH*HEIGHT];
    struct MirrorPixel shell[WIDTH*HEIGHT];
    int ready;
};
static void draw_q52_mirror(const struct Scene *s,uint32_t *canvas,unsigned which) {
    static struct Q52MirrorCache cache[2];
    static struct MirrorPixel samples[WIDTH*HEIGHT];
    static Vec world[WIDTH*HEIGHT];
    struct Q52MirrorCache *m=cache+which;
    Vec centre=glass_eye,aim=glass_aim;
    if(which){centre.x=-centre.x;aim.x=-aim.x;}
    Vec forward=unit(aim);
    Vec right=unit(cross((Vec){0,1,0},forward));
    Vec up=cross(forward,right);
    if (!m->ready) {
        for(unsigned y=0;y<HEIGHT;++y) {
            float dx=(2.f*(y+.5f)/HEIGHT-1.f)*glass_tx;
            for(unsigned x=0;x<WIDTH;++x) {
                float dy=(1.f-2.f*(x+.5f)/WIDTH)*glass_ty;
                unsigned i=y*WIDTH+x;
                Vec r=unit(add(forward,add(scale(right,dx),scale(up,dy))));
                m->rays[i]=r;
                float t=fminf(1.f,fmaxf(0,r.y)*2.4f);
                unsigned red=(unsigned)(189-74*t),green=(unsigned)(214-46*t),blue=(unsigned)(233-27*t);
                m->shell[i]=(struct MirrorPixel){SCENERY_RANGE,0xff000000u|(blue<<16)|(green<<8)|red};
            }
        }
        for(unsigned i=glass_offset[which];i<glass_offset[which+1];++i) {
            const struct GlassFragment *g=glass_part+i;
            m->shell[g->pixel]=(struct MirrorPixel){g->mm*.001f,g->color};
        }
        m->ready=1;
    }
    memcpy(samples,m->shell,sizeof samples);
    Vec ax=camera_world(s,(Vec){1,0,0}),ay=camera_world(s,(Vec){0,1,0}),az=cross(ax,ay);
    for(unsigned i=0;i<WIDTH*HEIGHT;++i) {
        Vec v=m->rays[i];
        world[i]=add(scale(ax,v.x),add(scale(ay,v.y),scale(az,v.z)));
    }
    struct ReflectionView lens={add(s->root,camera_world(s,centre)),
        camera_world(s,forward),camera_world(s,scale(up,-1.f)),camera_world(s,scale(right,-1.f)),
        WIDTH,HEIGHT,glass_ty,glass_tx};
    draw_reflected_world(s,&lens,world,samples,canvas);
}
