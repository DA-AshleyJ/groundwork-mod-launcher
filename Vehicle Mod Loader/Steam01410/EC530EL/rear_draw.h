#ifndef EC530_REAR_DRAW_H
#define EC530_REAR_DRAW_H

/* Apply slew in the undercarriage frame before chassis pitch, roll and yaw. */
static Vec camera_world(const struct Scene *s,Vec p) {
    p=turn(p,sinf(s->slew),cosf(s->slew));
    p=tilt(p,sinf(s->pitch),cosf(s->pitch));
    float c=cosf(s->roll),r=sinf(s->roll);
    return turn((Vec){p.x*c+p.y*r,p.y*c-p.x*r,p.z},sinf(s->heading),cosf(s->heading));
}

/* The camera is attached to the rear counterweight, so its view follows
   the upper body as the operator slews. It shares the mirrors' world pass. */
static void draw_rear(const struct Scene *s,uint32_t *canvas) {
    enum {REAR_W=WIDTH,REAR_H=HEIGHT};
    Vec centre={0,2.85f,-4.05f};
    Vec right={1,0,0};
    Vec forward=unit((Vec){0,-.32f,-1});
    Vec up=cross(right,forward);
    if (s->rear_camera) {
        centre=s->rear_camera->eye;
        forward=s->rear_camera->forward;
        up=s->rear_camera->up;
        right=unit(cross(forward,up));
    }
    Vec origin=add(s->root,camera_world(s,centre));
    struct ReflectionView camera={origin,camera_world(s,forward),camera_world(s,right),
                                   camera_world(s,up),REAR_W,REAR_H,1.76f,1.10f};
    if (!s->rear_camera) {
        /* The EC530 counterweight display is a wide strip. Cover the
           blind areas beside the tail as well as the centre line. */
        camera.tan_x=2.48f;
        camera.tan_y=1.15f;
    }
    /* One worker produces every feed. Keep the full 256x160 buffers off
       the Windows thread stack, which may be only 1 MiB. */
    static struct MirrorPixel samples[REAR_H*REAR_W];
    static Vec rays[REAR_H*REAR_W];
    for(unsigned y=0;y<REAR_H;++y) {
        float v=(1.0f-2.0f*(y+.5f)/REAR_H)*camera.tan_y;
        for(unsigned x=0;x<REAR_W;++x) {
            float u=(2.0f*(x+.5f)/REAR_W-1.0f)*camera.tan_x;
            unsigned pos=y*REAR_W+x;
            rays[pos]=unit(add(camera.forward,add(scale(camera.right,u),scale(camera.up,v))));
            samples[pos]=(struct MirrorPixel){SCENERY_RANGE,0xffcaa777};
        }
    }
    draw_reflected_world(s,&camera,rays,samples,canvas);
}
#endif
