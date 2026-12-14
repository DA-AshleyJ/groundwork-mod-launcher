#include <stddef.h>
#include "fw_fleet.h"

/* Each binding routine requires its own exact GLB root marker. Both rigs
   can be live at once and the visual pass must update parked machines too. */
void *fw30_bind(const void *,uint64_t,const void *,uint64_t);
void *fw46_bind(const void *,uint64_t,const void *,uint64_t);
void fw30_lines(const void *,const void *,uint64_t,uint32_t,void *);
void fw46_lines(const void *,const void *,uint64_t,uint32_t,void *);

__declspec(dllexport) void *FwBind(const void *ecs,uint64_t index,const void *tree,uint64_t height) {
    fw30_bind(ecs,index,tree,height);
    fw46_bind(ecs,index,tree,height);
    return NULL;
}

__declspec(dllexport) void FwLines(const void *ecs,const void *world,uint64_t component,uint32_t tick,void *reserved) {
    fw30_lines(ecs,world,component,tick,reserved);
    fw46_lines(ecs,world,component,tick,reserved);
}
