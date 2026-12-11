#ifndef GWS_CRANE_RIGGING_01410_H
#define GWS_CRANE_RIGGING_01410_H

#include <stddef.h>
#include <stdint.h>

typedef struct {
    uint32_t tag;
    float x, y, z;
} TaggedPoint;

/* Groundwork 0.1.4.10 carrier-pose routine, RVA 0x784D450. Its 32-byte
   output is XYZW rotation, then XYZ translation and one padding lane. */
typedef void (*NativeCarrierPose)(float out[8], const void *record);

_Static_assert(sizeof(TaggedPoint) == 16, "Native rigging point size changed");
_Static_assert(offsetof(TaggedPoint, x) == 4, "Native rigging point position changed");

/* Preserve the caller's result on failure so the native route can continue. */
__declspec(dllexport) int GroundworkCraneReadLiftTip(const void *world, const void *record,
                                                    TaggedPoint *out, NativeCarrierPose carrier_pose);
/* World position of the saddle where a sling rests inside the hook. */
__declspec(dllexport) int GroundworkCraneReadLiftHook(const void *world, const void *record,
                                                     TaggedPoint *out, NativeCarrierPose carrier_pose);

/* Direct native constraint from the boom tip to the saddle, in metres. */
__declspec(dllexport) float GroundworkCraneReadLiftLength(const void *world, const void *record);

/* Apply the crane span only while solving that crane's deployed native rope. */
__declspec(dllexport) int GroundworkCraneSolveLiftTip(void *world, const void *record, TaggedPoint *out,
                                                     NativeCarrierPose carrier_pose);
__declspec(dllexport) float GroundworkCraneOwnedLiftLength(const void *rigging_state);
/* Desired direct-lift sling span (attach calibration plus payout travel),
   for the native sling write the refresh otherwise recomputes from lugs. */
__declspec(dllexport) float GroundworkCraneOwnedSlingLength(const void *rigging_state);

#endif
