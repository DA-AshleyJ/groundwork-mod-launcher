#ifndef GWS_CRANE_CONTROLS_01410_H
#define GWS_CRANE_CONTROLS_01410_H

#include "crane_panel_01410.h"

/* Runs once per native simulation step, on the crane's Equipment state. */
void crane_controls_tick(const void *world, void *equipment, CranePanelReadings *readings,
                         float seconds);

#endif
