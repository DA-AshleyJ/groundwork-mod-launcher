#include <assert.h>
#include <math.h>
#include <stdint.h>
#include <string.h>

#include "../crane_input_01410.h"
#include "../crane_mechanics_01410.h"

static void set_map(unsigned char *packet, size_t offset, const void *node, uint64_t height)
{
    memcpy(packet + offset, &node, sizeof(node));
    memcpy(packet + offset + sizeof(node), &height, sizeof(height));
}

static void set_analogue(unsigned char *node, unsigned count, const uint8_t *keys,
                         const float *values)
{
    const uint16_t size = (uint16_t)count;
    memcpy(node + 0x36, &size, sizeof(size));
    memcpy(node + 0x38, keys, count);
    memcpy(node + 8, values, count * sizeof(*values));
}

int main(void)
{
    unsigned char packet[0x10d8] = {0};
    unsigned char digital[0x78] = {0};
    unsigned char parent[0xa8] = {0};
    unsigned char left[0xa8] = {0};
    const uint16_t held = 2;
    memcpy(digital + 0x0a, &held, sizeof(held));
    digital[0x0c] = 0x0f; /* forward */
    digital[0x0d] = 0x13; /* steer right */
    set_map(packet, 0x1080, digital, 0);

    CraneAxes axes = crane_input_axes(packet, CRANE_OUTRIGGERS);
    assert(axes.horizontal == 1.0f && axes.vertical == 1.0f);
    axes = crane_input_axes(packet, CRANE_DRIVING);
    assert(axes.horizontal == 0.0f && axes.vertical == 0.0f);
    const uint16_t single = 1;
    memcpy(digital + 0x0a, &single, sizeof(single));
    digital[0x0c] = 0x10; /* reverse is the only key in this native leaf */
    axes = crane_input_axes(packet, CRANE_BOOM);
    assert(axes.horizontal == 0.0f && axes.vertical == -1.0f);
    memcpy(digital + 0x0a, &held, sizeof(held));
    digital[0x0c] = 0x0f;

    const unsigned char *child = left;
    const uint8_t parent_keys[] = {0x0a}; /* swing right */
    const uint8_t left_keys[] = {0x00}; /* boom up */
    const float parent_values[] = {1.5f};
    const float left_values[] = {.35f};
    set_analogue(parent, 1, parent_keys, parent_values);
    set_analogue(left, 1, left_keys, left_values);
    memcpy(parent + 0x48, &child, sizeof(child));
    set_map(packet, 0x10c8, parent, 1);

    axes = crane_input_axes(packet, CRANE_BOOM);
    assert(axes.horizontal == 1.0f && fabsf(axes.vertical - .35f) < 0.001f);
    parent[0x38] = 0x09; /* swing left */
    left[0x38] = 0x01; /* boom down */
    axes = crane_input_axes(packet, CRANE_BOOM);
    assert(axes.horizontal == -1.0f && fabsf(axes.vertical + .35f) < 0.001f);
    set_map(packet, 0x10c8, parent, 9);
    axes = crane_input_axes(packet, CRANE_HOIST);
    assert(axes.horizontal == 1.0f && axes.vertical == 1.0f);
    axes = crane_carrier_axes(packet, CRANE_BOOM, .75f, -.65f);
    assert(axes.horizontal == -.75f && axes.vertical == -.65f);
    axes = crane_carrier_axes(packet, CRANE_BOOM, .03f, -.02f);
    assert(axes.horizontal == 1.0f && axes.vertical == 1.0f);
    axes = crane_carrier_axes(packet, CRANE_BOOM, NAN, 2.0f);
    assert(axes.horizontal == 1.0f && axes.vertical == 1.0f);
    axes = crane_gamepad_axes((CraneAxes){0}, CRANE_BOOM, 0, INT16_MAX, 0, 0, 1);
    assert(axes.horizontal == 0.0f && axes.vertical == 1.0f);
    axes = crane_gamepad_axes((CraneAxes){0}, CRANE_BOOM, 0, INT16_MIN, 0, 0, 1);
    assert(axes.horizontal == 0.0f && axes.vertical == -1.0f);
    axes = crane_gamepad_axes((CraneAxes){.4f, -.5f, .6f, -.7f}, CRANE_BOOM, 0, 1200, 0, 0, 1);
    assert(axes.horizontal == .4f && axes.vertical == -.5f);
    assert(axes.telescope == .6f && axes.winch == -.7f);
    axes = crane_gamepad_axes(axes, CRANE_BOOM, 0, 0, INT16_MAX, 0, 1);
    assert(axes.telescope == 1.0f && axes.winch == 0.0f);
    assert(axes.horizontal == 0.0f && axes.vertical == 0.0f);
    axes = crane_gamepad_axes(axes, CRANE_BOOM, INT16_MIN, INT16_MAX, INT16_MIN, INT16_MAX, 1);
    assert(axes.horizontal == -1.0f && axes.vertical == 1.0f);
    assert(axes.telescope == -1.0f && axes.winch == 1.0f);
    axes = crane_gamepad_axes((CraneAxes){0}, CRANE_HOIST, 0, INT16_MIN, INT16_MAX, INT16_MAX, 1);
    assert(axes.vertical == -1.0f && axes.telescope == 0.0f && axes.winch == 0.0f);
    axes = crane_gamepad_axes((CraneAxes){.4f, .5f, .6f, .7f}, CRANE_BOOM,
                            INT16_MIN, INT16_MAX, INT16_MAX, INT16_MAX, 0);
    assert(axes.horizontal == -1.0f && axes.vertical == 1.0f);
    assert(axes.telescope == 0.0f && axes.winch == 0.0f);

    const uint8_t joystick_keys[] = {0x00, 0x05, 0x06, 0x0a};
    const float joystick_values[] = {.45f, .65f, .75f, .85f};
    set_analogue(parent, 4, joystick_keys, joystick_values);
    set_map(packet, 0x10c8, parent, 0);
    axes = crane_input_axes(packet, CRANE_BOOM);
    assert(axes.horizontal == .85f && axes.vertical == .45f);
    assert(axes.telescope == .65f && axes.winch == -.75f);
    axes = crane_boom_keyboard_axes(packet, axes, 0, 1, 1, 0);
    assert(axes.horizontal == .85f && axes.vertical == 1.0f);
    assert(axes.telescope == 1.0f && axes.winch == 1.0f);
    axes = crane_boom_keyboard_axes(packet, axes, 1, 1, 1, 1);
    assert(axes.telescope == 0.0f && axes.winch == 0.0f);

    CraneRightStick right = {.needs_neutral = 1};
    crane_right_stick_step(&right, 1, 1, 0, 0); /* already held on entry */
    assert(!right.camera_look && right.needs_neutral);
    crane_right_stick_step(&right, 1, 0, 0, 0);
    assert(!right.camera_look && !right.needs_neutral);
    crane_right_stick_step(&right, 1, 1, INT16_MAX, 0);
    assert(right.camera_look);
    crane_right_stick_step(&right, 1, 1, 0, 0);
    assert(right.camera_look); /* a hold never retriggers */
    crane_right_stick_step(&right, 1, 0, 0, 0);
    crane_right_stick_step(&right, 0, 0, 0, 0); /* focus or dial loss */
    crane_right_stick_step(&right, 1, 1, 0, 0);
    assert(right.camera_look); /* a press spanning the gap is ignored */
    crane_right_stick_step(&right, 1, 0, 0, 0);
    crane_right_stick_step(&right, 1, 1, INT16_MAX, 0);
    assert(!right.camera_look && right.needs_neutral);
    crane_right_stick_step(&right, 1, 0, INT16_MAX, 0);
    assert(right.needs_neutral);
    crane_right_stick_step(&right, 1, 0, 0, 0);
    assert(!right.needs_neutral);

    uint8_t offers[3];
    for (uint8_t mode = CRANE_DRIVING; mode <= CRANE_HOIST; ++mode) {
        crane_input_offers(mode, offers);
        uint8_t present = 0;
        for (unsigned i = 0; i < 3; ++i) {
            assert(offers[i] >= CRANE_SELECT_DRIVE && offers[i] <= CRANE_SELECT_HOIST);
            present |= 1u << (offers[i] - CRANE_SELECT_DRIVE);
        }
        assert(present == (0x0fu ^ (1u << mode)));
    }
    return 0;
}
