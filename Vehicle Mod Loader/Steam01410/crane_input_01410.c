#include "crane_input_01410.h"

#include <math.h>
#include <stddef.h>
#include <string.h>

#include "crane_mechanics_01410.h"

enum {
    HELD_MAP = 0x1080, ANALOGUE_MAP = 0x10c8,
    NODE_CAPACITY = 11, MAX_HEIGHT = 8,
    DRIVE_FORWARD = 0x0f, DRIVE_REVERSE = 0x10,
    STEER_LEFT = 0x12, STEER_RIGHT = 0x13,
    BOOM_UP = 0x00, BOOM_DOWN = 0x01, STICK_IN = 0x04, STICK_OUT = 0x05,
    BUCKET_CURL = 0x06, BUCKET_DUMP = 0x07, SWING_LEFT = 0x09, SWING_RIGHT = 0x0a
};

typedef struct {
    size_t count, keys, children;
} InputTreeLayout;

/* The native search starts its index at -1 and advances it after reading the
   key at +0x0d/+0x39. Here the search index starts at zero. */
static const InputTreeLayout held_layout = {0x0a, 0x0c, 0x18};
static const InputTreeLayout analogue_layout = {0x36, 0x38, 0x48};

static const unsigned char *read_pointer(const unsigned char *address)
{
    const unsigned char *value;
    memcpy(&value, address, sizeof(value));
    return value;
}

static uint64_t read_height(const unsigned char *address)
{
    uint64_t value;
    memcpy(&value, address, sizeof(value));
    return value;
}

static const unsigned char *find_action(
    const unsigned char *map, uint8_t action, InputTreeLayout layout, unsigned *index)
{
    const unsigned char *node = read_pointer(map);
    uint64_t height = read_height(map + sizeof(void *));
    if (height > MAX_HEIGHT)
        return NULL;

    while (node != NULL) {
        uint16_t count;
        memcpy(&count, node + layout.count, sizeof(count));
        if (count > NODE_CAPACITY)
            return NULL;

        const unsigned char *keys = node + layout.keys;
        unsigned slot = 0;
        while (slot < count && keys[slot] < action)
            ++slot;
        if (slot < count && keys[slot] == action) {
            *index = slot;
            return node;
        }
        if (height == 0)
            break;
        --height;
        node = read_pointer(node + layout.children + slot * sizeof(void *));
    }
    return NULL;
}

static float action_value(const unsigned char *packet, uint8_t action, int include_held)
{
    unsigned index;
    const unsigned char *node =
        find_action(packet + ANALOGUE_MAP, action, analogue_layout, &index);
    if (node == NULL)
        return include_held && find_action(packet + HELD_MAP, action, held_layout, &index) != NULL ? 1.0f : 0.0f;

    float value;
    memcpy(&value, node + 8 + index * sizeof(value), sizeof(value));
    return isfinite(value) ? fminf(1.0f, fmaxf(0.0f, value)) : 0.0f;
}

static float action_difference(const unsigned char *packet, uint8_t positive, uint8_t negative,
                               int include_held)
{
    return packet == NULL ? 0.0f : (action_value(packet, positive, include_held) -
                                     action_value(packet, negative, include_held));
}

CraneAxes crane_keyboard_carrier_axes(const void *packet)
{
    CraneAxes axes = {0};
    if (packet != NULL) {
        const unsigned char *held = (const unsigned char *)packet + HELD_MAP;
        unsigned slot;
        axes.horizontal = (float)((find_action(held, STEER_RIGHT, held_layout, &slot) != NULL) -
                                  (find_action(held, STEER_LEFT, held_layout, &slot) != NULL));
        axes.vertical = (float)((find_action(held, DRIVE_FORWARD, held_layout, &slot) != NULL) -
                                (find_action(held, DRIVE_REVERSE, held_layout, &slot) != NULL));
    }
    return axes;
}

CraneAxes crane_input_axes(const void *packet, uint8_t mode)
{
    CraneAxes axes = {0};
    if (packet == NULL || mode == CRANE_DRIVING || mode > CRANE_HOIST)
        return axes;

    const unsigned char *input = packet;
    axes.horizontal = action_difference(input, SWING_RIGHT, SWING_LEFT, 1);
    axes.vertical = action_difference(input, BOOM_UP, BOOM_DOWN, 1);
    if (axes.horizontal == 0.0f)
        axes.horizontal = action_difference(input, STEER_RIGHT, STEER_LEFT, 1);
    if (axes.vertical == 0.0f)
        axes.vertical = action_difference(input, DRIVE_FORWARD, DRIVE_REVERSE, 1);
    if (mode == CRANE_BOOM) {
        /* These aliases come from configured joystick axes. Treat held keys
           such as W/S as carrier bindings and keep them on the primary pair. */
        axes.telescope = action_difference(input, STICK_OUT, STICK_IN, 0);
        axes.winch = action_difference(input, BUCKET_DUMP, BUCKET_CURL, 0);
    }
    return axes;
}

CraneAxes crane_carrier_axes(const void *packet, uint8_t mode, float steering, float tip)
{
    const float man_deadzone = .08f;
    CraneAxes axes = crane_input_axes(packet, mode);
    /* The MAN PTO uses native steering first and flips its left-positive
       convention. The signed tip input preserves the truck's mapped keys. */
    if (fabsf(steering) > man_deadzone && fabsf(steering) <= 1.0f)
        axes.horizontal = -steering;
    if (fabsf(tip) > man_deadzone && fabsf(tip) <= 1.0f)
        axes.vertical = tip;
    return axes;
}

CraneAxes crane_boom_keyboard_axes(const void *packet, CraneAxes axes, int retract, int extend,
                                  int pay_out, int haul_in)
{
    if (retract || extend)
        axes.telescope = (float)(!!extend - !!retract);
    if (pay_out || haul_in) {
        /* I/K can also resolve to native lift/tip. Keep W/S available for
           luffing while assigning I/K exclusively to the winch. */
        axes.vertical = crane_keyboard_carrier_axes(packet).vertical;
        axes.winch = (float)(!!pay_out - !!haul_in);
    }
    return axes;
}

static float thumb_axis(int16_t raw)
{
    const float normal = raw / (raw < 0 ? 32768.0f : 32767.0f);
    const float deadzone = .12f;
    const float magnitude = fmaxf((fabsf(normal) - deadzone) / (1.0f - deadzone), 0.0f);
    return copysignf(magnitude, normal);
}

void crane_right_stick_step(CraneRightStick *state, int available, int clicked,
                            int16_t right_x, int16_t right_y)
{
    if (!available) {
        state->click_armed = 0;
        state->needs_neutral = 1;
        return;
    }
    if (clicked) {
        if (state->click_armed) {
            state->camera_look = !state->camera_look;
            state->needs_neutral = 1;
        }
        state->click_armed = 0;
    } else {
        state->click_armed = 1;
        if (!state->camera_look && thumb_axis(right_x) == 0.0f && thumb_axis(right_y) == 0.0f)
            state->needs_neutral = 0;
    }
}

CraneAxes crane_gamepad_axes(CraneAxes native, uint8_t mode, int16_t left_x, int16_t left_y,
                            int16_t right_x, int16_t right_y, int right_hydraulics)
{
    const float x = thumb_axis(left_x);
    const float y = thumb_axis(left_y);
    if (mode == CRANE_BOOM && right_hydraulics) {
        const float telescope = thumb_axis(right_x);
        const float winch = thumb_axis(right_y);
        /* Native packets can alias either stick to excavator controls. When
           the pad is used, take all four directions from the same device. */
        if (x != 0.0f || y != 0.0f || telescope != 0.0f || winch != 0.0f)
            return (CraneAxes){x, y, telescope, winch};
        return native;
    }
    if (mode == CRANE_BOOM)
        native.telescope = native.winch = 0.0f;
    if (x != 0.0f)
        native.horizontal = x;
    if (y != 0.0f)
        native.vertical = y;
    return native;
}

void crane_input_offers(uint8_t mode, uint8_t offers[3])
{
    if (mode > CRANE_HOIST)
        mode = CRANE_DRIVING;
    size_t slot = 0;
    for (uint8_t candidate = CRANE_DRIVING; candidate <= CRANE_HOIST; ++candidate) {
        if (candidate != mode)
            offers[slot++] = CRANE_SELECT_DRIVE + candidate;
    }
}
