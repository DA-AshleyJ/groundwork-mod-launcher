#ifndef EC950_CAMERA_H
#define EC950_CAMERA_H

typedef struct {float x,y,z;} Vec;

struct RearCamera {
    Vec eye,forward,up;
};

struct CameraConfig {
    unsigned ec530_enabled;
    struct RearCamera ec950_rear;
};

void ec950_camera_sample(const unsigned char *ctx,const unsigned char *machine,
                         const struct RearCamera *camera);

#endif
