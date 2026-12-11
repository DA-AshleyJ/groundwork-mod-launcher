/* Build with /W4 /WX and user32.lib, kernel32.lib and gdi32.lib. No windows
   are opened. This runs the same selection functions used by the panel DLL. */
#include <assert.h>
#include <stdio.h>
#define GROUNDWORK_CRANE_CONTROLS
#include "../crane_panel_01410.c"

static unsigned tick_samples;

void crane_controls_tick(const void *world, void *equipment_state,
                         CranePanelReadings *readings, float elapsed_seconds) {
    assert(world && equipment_state && elapsed_seconds > 0);
    assert(readings && readings->byte_size == sizeof(*readings) && !readings->valid_fields);
    readings->valid_fields = CRANE_PANEL_MODE;
    ++tick_samples;
}

static void set_u64(unsigned char *bytes, size_t offset, uint64_t value) {
    memcpy(bytes + offset, &value, sizeof(value));
}

static void verify_boom_hint_fit(int width) {
    const int font_scale = MulDiv(width, PANEL_HEIGHT, CONTROLS_WIDTH);
    const int height = MulDiv(width, BOOM_CONTROLS_HEIGHT, CONTROLS_WIDTH);
    const int left = MulDiv(width, 16, PANEL_WIDTH);
    const int right = MulDiv(width, 154, PANEL_WIDTH);
    HDC dc = CreateCompatibleDC(NULL);
    HFONT text = panel_font(font_scale, 14, FW_NORMAL, L"Segoe UI");
    assert(dc && text);
    HGDIOBJ old = SelectObject(dc, text);
    assert(ARRAYSIZE(boom_hints) == 4);
    for (unsigned i = 0; i < ARRAYSIZE(boom_hints); ++i) {
        SIZE axis, action;
        assert(GetTextExtentPoint32W(dc, boom_hints[i].axis, (int)wcslen(boom_hints[i].axis), &axis));
        assert(GetTextExtentPoint32W(dc, boom_hints[i].action, (int)wcslen(boom_hints[i].action), &action));
        assert(left + axis.cx < right && right + action.cx < width - left);
        assert(MulDiv(37 + (int)i * 22, font_scale, PANEL_HEIGHT) + action.cy < height);
    }
    for (unsigned i = 0; i < ARRAYSIZE(boom_keys); ++i) {
        SIZE keys;
        assert(GetTextExtentPoint32W(dc, boom_keys[i], (int)wcslen(boom_keys[i]), &keys));
        assert(left + keys.cx < width - left);
        assert(MulDiv(126 + (int)i * 20, font_scale, PANEL_HEIGHT) + keys.cy < height);
    }
    for (unsigned i = 0; i < ARRAYSIZE(boom_toggle_hints); ++i) {
        SIZE toggle;
        assert(GetTextExtentPoint32W(dc, boom_toggle_hints[i], (int)wcslen(boom_toggle_hints[i]), &toggle));
        assert(MulDiv(width, 100, PANEL_WIDTH) + toggle.cx < width - left);
    }
    for (unsigned i = 0; i < ARRAYSIZE(boom_camera_actions); ++i) {
        SIZE action;
        assert(GetTextExtentPoint32W(dc, boom_camera_actions[i], (int)wcslen(boom_camera_actions[i]), &action));
        assert(right + action.cx < width - left);
    }
    SIZE lift;
    assert(GetTextExtentPoint32W(dc, lift_keys, (int)wcslen(lift_keys), &lift));
    assert(left + lift.cx < width - left);
    assert(MulDiv(BOOM_LIFT_HINT_Y, font_scale, PANEL_HEIGHT) + lift.cy < height);
    assert(MulDiv(HOIST_LIFT_HINT_Y, font_scale, PANEL_HEIGHT) + lift.cy
           < MulDiv(width, CONTROLS_HEIGHT, CONTROLS_WIDTH));
    SelectObject(dc, old);
    DeleteObject(text);
    DeleteDC(dc);
}

static void verify_instrument_fit(int width) {
    static const wchar_t *const samples[] = {
        L"38.0 m", L"86\x00b0", L"33.8 m", L"1.21 t", L"50.00 t", L"4 / 4"
    };
    const int height = MulDiv(width, PANEL_HEIGHT, PANEL_WIDTH);
    const RECT cell = display_rect(width, height, 20, 60, 116, 89);
    const RECT mode = display_rect(width, height, 234, 10, 357, 32);
    HDC dc = CreateCompatibleDC(NULL);
    HFONT label = panel_font(height, 13, FW_NORMAL, L"Segoe UI");
    HFONT number = panel_font(height, 22, FW_SEMIBOLD, L"Consolas");
    assert(dc && label && number);
    HGDIOBJ old = SelectObject(dc, label);
    for (unsigned i = 0; i < ARRAYSIZE(instrument_modes); ++i) {
        SIZE text;
        assert(GetTextExtentPoint32W(dc, instrument_modes[i], (int)wcslen(instrument_modes[i]), &text));
        assert(text.cx <= mode.right - mode.left && text.cy <= mode.bottom - mode.top);
    }
    for (unsigned i = 0; i < ARRAYSIZE(samples); ++i) {
        SIZE text;
        SelectObject(dc, label);
        assert(GetTextExtentPoint32W(dc, instrument_labels[i], (int)wcslen(instrument_labels[i]), &text));
        assert(text.cx <= cell.right - cell.left);
        SelectObject(dc, number);
        assert(GetTextExtentPoint32W(dc, samples[i], (int)wcslen(samples[i]), &text));
        assert(text.cx <= cell.right - cell.left && text.cy <= cell.bottom - cell.top);
    }
    SelectObject(dc, old);
    DeleteObject(number);
    DeleteObject(label);
    DeleteDC(dc);
}

int main(void) {
    static const char crane[] = "runtime-spawn-17-liebherr-ltm1050";
    static const char invalid[] = "runtime-spawn-x7-liebherr-ltm1050";
    static const char drill[] = "dr-64";
    unsigned char world[0x3180] = {0};
    unsigned char vehicles[2 * VEHICLE_STRIDE] = {0};
    unsigned char *vehicle = vehicles + VEHICLE_STRIDE;
    set_u64(world, VEHICLE_LIST, (uintptr_t)vehicles);
    set_u64(world, VEHICLE_COUNT, 2);
    set_u64(world, ACTIVE_SLOT, 1);
    set_u64(world, WORLD_FRAME, 302);
    vehicle[VEHICLE_KIND] = CRANE_KIND;
    set_u64(vehicle, VEHICLE_ID_PTR, (uintptr_t)crane);
    set_u64(vehicle, VEHICLE_ID_LENGTH, sizeof(crane) - 1);
    uint32_t slot;
    uint64_t frame;
    assert(active_crane(world, &slot, &frame) && slot == 1 && frame == 302);

    assert(!select_readings(NULL, slot, frame).valid_fields);
    CranePanelReadings readings = {0};
    assert(!select_readings(&readings, slot, frame).valid_fields);
    readings.byte_size = sizeof(readings);
    readings.valid_fields = CRANE_PANEL_LOAD | CRANE_PANEL_RATED_LOAD | CRANE_PANEL_BOOM_LENGTH
                          | CRANE_PANEL_BOOM_ANGLE | CRANE_PANEL_RADIUS | CRANE_PANEL_SUPPORT
                          | CRANE_PANEL_MODE;
    readings.world_frame = frame;
    readings.vehicle_slot = slot;
    readings.mode = CRANE_PANEL_OUTRIGGERS;
    readings.suspended_load_kg = 0;
    readings.rated_load_kg = -1;
    readings.boom_length_m = 11.4f;
    readings.boom_angle_deg = NAN;
    readings.working_radius_m = 10;
    readings.legs_supported = 5;
    assert(select_readings(&readings, slot, frame).valid_fields
           == (CRANE_PANEL_LOAD | CRANE_PANEL_BOOM_LENGTH | CRANE_PANEL_RADIUS | CRANE_PANEL_MODE));
    readings.valid_fields |= CRANE_PANEL_RIGHT_STICK_CAMERA;
    assert(!(select_readings(&readings, slot, frame).valid_fields & CRANE_PANEL_RIGHT_STICK_CAMERA));
    readings.mode = CRANE_PANEL_BOOM;
    assert(select_readings(&readings, slot, frame).valid_fields & CRANE_PANEL_RIGHT_STICK_CAMERA);
    assert(!select_readings(&readings, slot, frame + 3).valid_fields);
    assert(!select_readings(&readings, slot + 1, frame).valid_fields);
    assert(!select_readings(&readings, slot, frame - 1).valid_fields);

    world[PLAYER_ON_FOOT] = 1;
    assert(!active_crane(world, &slot, &frame));
    world[PLAYER_ON_FOOT] = 0;
    set_u64(world, ACTIVE_SLOT, 2);
    assert(!active_crane(world, &slot, &frame));
    set_u64(world, ACTIVE_SLOT, 1);
    set_u64(vehicle, VEHICLE_ID_PTR, (uintptr_t)invalid);
    set_u64(vehicle, VEHICLE_ID_LENGTH, sizeof(invalid) - 1);
    assert(!active_crane(world, &slot, &frame));
    set_u64(vehicle, VEHICLE_ID_PTR, (uintptr_t)drill);
    set_u64(vehicle, VEHICLE_ID_LENGTH, sizeof(drill) - 1);
    assert(!active_crane(world, &slot, &frame));

    GroundworkCranePanelTick(world, &readings, world, 0.02f);
    GroundworkCranePanelTick(world, &readings, world, 0.02f);
    assert(tick_samples == 2 && readings.valid_fields == CRANE_PANEL_MODE);
    verify_boom_hint_fit(255);
    verify_boom_hint_fit(423);
    verify_instrument_fit(255);
    verify_instrument_fit(372);
    verify_instrument_fit(558);
    puts("Crane-only selection, verified zeros, absent/invalid fields and stale telemetry passed.");
    return 0;
}
