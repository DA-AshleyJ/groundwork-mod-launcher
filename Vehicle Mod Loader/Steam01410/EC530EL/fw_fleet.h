#pragma once
#include <stdint.h>

void fw30_pilot(uint64_t owner,float reach,float slew,float lower,float curl);
void fw46_pilot(uint64_t owner,float reach,float slew,float lower,float curl);
void fw_valves(float arm,float down);
void fw_select(unsigned model);
