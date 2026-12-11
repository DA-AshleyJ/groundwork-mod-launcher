#ifndef GWS_CRANE_INPUT_01410_H
#define GWS_CRANE_INPUT_01410_H

#include <stdint.h>

enum {
    CRANE_SELECT_DRIVE = 16, CRANE_SELECT_OUTRIGGERS,
    CRANE_SELECT_BOOM, CRANE_SELECT_HOIST
};

typedef struct {
    float horizontal, vertical, telescope, winch;
} CraneAxes;

typedef struct {
    uint8_t camera_look, click_armed, needs_neutral;
} CraneRightStick;

/*
 * Read the exact 0.1.4.10 input packet used by the native input dispatcher.
 * The packet stays owned by the game. The returned axes contain no pointers.
 */
CraneAxes crane_input_axes(const void *packet, uint8_t mode);
CraneAxes crane_carrier_axes(const void *packet, uint8_t mode, float steering, float tip);
CraneAxes crane_keyboard_carrier_axes(const void *packet);
CraneAxes crane_boom_keyboard_axes(const void *packet, CraneAxes axes, int retract, int extend,
                                  int pay_out, int haul_in);
CraneAxes crane_gamepad_axes(CraneAxes native, uint8_t mode, int16_t left_x, int16_t left_y,
                            int16_t right_x, int16_t right_y, int right_hydraulics);
void crane_right_stick_step(CraneRightStick *state, int available, int clicked,
                            int16_t right_x, int16_t right_y);

/*
 * The dial has three available command sectors. Offer the other three modes
 * and leave the current one selected. Values are native dial action IDs.
 */
void crane_input_offers(uint8_t mode, uint8_t offers[3]);

#endif
