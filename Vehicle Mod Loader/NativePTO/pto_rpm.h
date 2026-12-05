#ifndef PTO_RPM_H
#define PTO_RPM_H

static float pto_rpm_step(float current, float target, float dt) {
    const float difference = target - current;
    const float limit = dt * (difference > 0 ? 850.0f : 650.0f);
    return current + (difference > limit ? limit : difference < -limit ? -limit : difference);
}

#endif
