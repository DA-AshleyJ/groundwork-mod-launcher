#ifndef EC530_REAR_DRAW_H
#define EC530_REAR_DRAW_H

/* The camera is attached to the rear counterweight, so its view follows
   the upper body as the operator slews. It shares the mirrors' world pass. */
static void draw_rear(const struct Scene *s,uint32_t *canvas) {
    enum {REAR_W=144,REAR_H=90};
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
    float yaw=s->heading+s->slew,sin_yaw=sinf(yaw),cos_yaw=cosf(yaw);
    Vec origin=add(s->root,turn(centre,sin_yaw,cos_yaw));
    struct ReflectionView camera={origin,turn(forward,sin_yaw,cos_yaw),
                                   turn(right,sin_yaw,cos_yaw),turn(up,sin_yaw,cos_yaw),
                                   REAR_W,REAR_H,1.15f,.72f};
    struct MirrorPixel samples[REAR_H*REAR_W];
    Vec rays[REAR_H*REAR_W];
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
