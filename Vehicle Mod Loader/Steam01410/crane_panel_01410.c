#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <math.h>
#include <stdbool.h>
#include <string.h>
#include <wchar.h>
#include "crane_panel_01410.h"

enum {
    CRANE_KIND = 20,
    VEHICLE_LIST = 0x2e50,
    VEHICLE_COUNT = 0x2e58,
    ACTIVE_SLOT = 0x3178,
    WORLD_FRAME = 0x3168,
    PLAYER_ON_FOOT = 0x100c,
    VEHICLE_STRIDE = 0x620,
    VEHICLE_KIND = 0x616,
    VEHICLE_ID_PTR = 8,
    VEHICLE_ID_LENGTH = 0x10,
    PUBLICATION_LIFETIME_MS = 1500,
    PANEL_WIDTH = 372,
    PANEL_HEIGHT = 174,
    CONTROLS_WIDTH = 282,
    CONTROLS_HEIGHT = 114,
    BOOM_CONTROLS_HEIGHT = 192,
    BOOM_LIFT_HINT_Y = 166,
    HOIST_LIFT_HINT_Y = 86
};

static const COLORREF display_bg = RGB(15, 24, 29);
static const COLORREF display_band = RGB(24, 38, 46);
static const COLORREF display_edge = RGB(66, 84, 92);
static const COLORREF display_rule = RGB(45, 63, 72);
static const COLORREF display_text = RGB(239, 247, 247);
static const COLORREF display_muted = RGB(172, 190, 194);
static const COLORREF display_accent = RGB(250, 194, 93);

typedef struct PanelPublication {
    CranePanelReadings readings;
    ULONGLONG updated;
    bool show;
} PanelPublication;

static SRWLOCK publication_lock = SRWLOCK_INIT;
static PanelPublication publication;
static volatile LONG worker_started;
static HWND game_window;
static CranePanelReadings drawn_readings;

#ifdef GROUNDWORK_CRANE_CONTROLS
void crane_controls_tick(const void *world, void *equipment_state,
                         CranePanelReadings *readings, float elapsed_seconds);
#endif

static uint64_t read_u64(const unsigned char *bytes, size_t offset) {
    uint64_t value;
    memcpy(&value, bytes + offset, sizeof(value));
    return value;
}

static bool is_crane_id(const char *id, size_t length) {
    static const char prefix[] = "runtime-spawn-";
    static const char suffix[] = "-liebherr-ltm1050";
    const size_t begin = sizeof(prefix) - 1;
    const size_t end = sizeof(suffix) - 1;
    if (!id || length <= begin + end || length > 128
        || memcmp(id, prefix, begin) || memcmp(id + length - end, suffix, end)) {
        return false;
    }
    for (size_t i = begin; i < length - end; ++i) {
        if (id[i] < '0' || id[i] > '9') return false;
    }
    return true;
}

static bool active_crane(const void *state, uint32_t *slot, uint64_t *frame) {
    const unsigned char *world = state;
    if (!world || world[PLAYER_ON_FOOT]) return false;
    const uint64_t index = read_u64(world, ACTIVE_SLOT);
    const unsigned char *vehicles = (const void *)(uintptr_t)read_u64(world, VEHICLE_LIST);
    if (!vehicles || index >= read_u64(world, VEHICLE_COUNT) || index > INT32_MAX) return false;
    const unsigned char *vehicle = vehicles + (size_t)index * VEHICLE_STRIDE;
    if (vehicle[VEHICLE_KIND] != CRANE_KIND) return false;
    const char *id = (const void *)(uintptr_t)read_u64(vehicle, VEHICLE_ID_PTR);
    if (!is_crane_id(id, (size_t)read_u64(vehicle, VEHICLE_ID_LENGTH))) return false;
    *slot = (uint32_t)index;
    *frame = read_u64(world, WORLD_FRAME);
    return true;
}

static CranePanelReadings select_readings(const CranePanelReadings *sample,
                                          uint32_t slot, uint64_t frame) {
    CranePanelReadings result = {0};
    if (!sample || sample->byte_size != sizeof(*sample) || sample->vehicle_slot != slot
        || frame - sample->world_frame > 2) return result;
    result = *sample;
    if (!isfinite(result.suspended_load_kg) || result.suspended_load_kg < 0)
        result.valid_fields &= ~CRANE_PANEL_LOAD;
    if (!isfinite(result.rated_load_kg) || result.rated_load_kg < 0)
        result.valid_fields &= ~CRANE_PANEL_RATED_LOAD;
    if (!isfinite(result.boom_length_m) || result.boom_length_m <= 0)
        result.valid_fields &= ~CRANE_PANEL_BOOM_LENGTH;
    if (!isfinite(result.boom_angle_deg) || fabsf(result.boom_angle_deg) > 180)
        result.valid_fields &= ~CRANE_PANEL_BOOM_ANGLE;
    if (!isfinite(result.working_radius_m) || result.working_radius_m < 0)
        result.valid_fields &= ~CRANE_PANEL_RADIUS;
    if (result.legs_supported > 4) result.valid_fields &= ~CRANE_PANEL_SUPPORT;
    if (result.mode < CRANE_PANEL_DRIVE || result.mode > CRANE_PANEL_HOIST)
        result.valid_fields &= ~CRANE_PANEL_MODE;
    if (!(result.valid_fields & CRANE_PANEL_MODE) || result.mode != CRANE_PANEL_BOOM)
        result.valid_fields &= ~CRANE_PANEL_RIGHT_STICK_CAMERA;
    return result;
}

static PanelPublication latest_publication(void) {
    AcquireSRWLockShared(&publication_lock);
    PanelPublication snapshot = publication;
    ReleaseSRWLockShared(&publication_lock);
    return snapshot;
}

static void draw_word(HDC dc, int width, int height, int x, int y,
                      COLORREF colour, const wchar_t *value) {
    SetTextColor(dc, colour);
    TextOutW(dc, MulDiv(x, width, PANEL_WIDTH), MulDiv(y, height, PANEL_HEIGHT),
             value, (int)wcslen(value));
}

static void measure(wchar_t *out, size_t size, bool valid, const wchar_t *format, double value) {
    if (valid) swprintf_s(out, size, format, value);
    else wcscpy_s(out, size, L"\x2014");
}

static HFONT panel_font(int height, int points, int weight, const wchar_t *family) {
    return CreateFontW(-MulDiv(points, height, PANEL_HEIGHT), 0, 0, 0, weight,
                       FALSE, FALSE, FALSE, DEFAULT_CHARSET, OUT_DEFAULT_PRECIS,
                       CLIP_DEFAULT_PRECIS, ANTIALIASED_QUALITY, DEFAULT_PITCH, family);
}

static RECT display_rect(int width, int scale, int left, int top, int right, int bottom) {
    return (RECT){MulDiv(left, width, PANEL_WIDTH), MulDiv(top, scale, PANEL_HEIGHT),
                  MulDiv(right, width, PANEL_WIDTH), MulDiv(bottom, scale, PANEL_HEIGHT)};
}

static void fill_display(HDC dc, RECT rect, COLORREF colour) {
    SetDCBrushColor(dc, colour);
    FillRect(dc, &rect, (HBRUSH)GetStockObject(DC_BRUSH));
}

static void frame_display(HDC dc, RECT area) {
    fill_display(dc, area, display_bg);
    SetDCBrushColor(dc, display_edge);
    FrameRect(dc, &area, (HBRUSH)GetStockObject(DC_BRUSH));
    SetBkMode(dc, TRANSPARENT);
}

static void cell_text(HDC dc, RECT bounds, COLORREF colour, UINT alignment,
                      const wchar_t *value) {
    SetTextColor(dc, colour);
    DrawTextW(dc, value, -1, &bounds, alignment | DT_SINGLELINE | DT_NOPREFIX | DT_END_ELLIPSIS);
}

static const wchar_t *const instrument_labels[] = {
    L"Boom length", L"Boom angle", L"Working radius",
    L"Hook load", L"Rated load", L"Legs supported"
};
static const wchar_t *const instrument_modes[] = {
    L"", L"DRIVE", L"OUTRIGGERS", L"BOOM", L"HOIST"
};

static void paint_panel(HDC dc, RECT area, CranePanelReadings readings) {
    static const uint32_t channels[] = {
        CRANE_PANEL_BOOM_LENGTH, CRANE_PANEL_BOOM_ANGLE, CRANE_PANEL_RADIUS,
        CRANE_PANEL_LOAD, CRANE_PANEL_RATED_LOAD, CRANE_PANEL_SUPPORT
    };
    const uint32_t fields = readings.valid_fields;
    const int width = area.right - area.left;
    const int height = area.bottom - area.top;
    HFONT heading = panel_font(height, 17, FW_SEMIBOLD, L"Segoe UI");
    HFONT small = panel_font(height, 13, FW_NORMAL, L"Segoe UI");
    HFONT numeric = panel_font(height, 22, FW_SEMIBOLD, L"Consolas");
    frame_display(dc, area);
    fill_display(dc, display_rect(width, height, 1, 1, 371, 34), display_band);
    fill_display(dc, display_rect(width, height, 1, 34, 371, 35), display_rule);
    fill_display(dc, display_rect(width, height, 1, 1, 4, 34), display_accent);

    HGDIOBJ previous_font = SelectObject(dc, heading);
    cell_text(dc, display_rect(width, height, 15, 7, 233, 32), display_text, DT_LEFT,
              L"Crane instruments");
    SelectObject(dc, small);
    if (fields & CRANE_PANEL_MODE)
        cell_text(dc, display_rect(width, height, 234, 10, 357, 32), display_accent, DT_RIGHT,
                  instrument_modes[readings.mode]);

    wchar_t values[6][32];
    measure(values[0], 32, (fields & CRANE_PANEL_BOOM_LENGTH) != 0, L"%.1f m", readings.boom_length_m);
    measure(values[1], 32, (fields & CRANE_PANEL_BOOM_ANGLE) != 0, L"%.0f\x00b0", readings.boom_angle_deg);
    measure(values[2], 32, (fields & CRANE_PANEL_RADIUS) != 0, L"%.1f m", readings.working_radius_m);
    measure(values[3], 32, (fields & CRANE_PANEL_LOAD) != 0, L"%.2f t", readings.suspended_load_kg / 1000.0);
    measure(values[4], 32, (fields & CRANE_PANEL_RATED_LOAD) != 0, L"%.2f t", readings.rated_load_kg / 1000.0);
    if (fields & CRANE_PANEL_SUPPORT) swprintf_s(values[5], 32, L"%u / 4", readings.legs_supported);
    else wcscpy_s(values[5], 32, L"\x2014");

    for (int i = 0; i < 6; ++i) {
        const int x = 12 + (i % 3) * 118;
        const int y = 43 + (i / 3) * 53;
        fill_display(dc, display_rect(width, height, x, y, x + 111, y + 47), display_band);
        fill_display(dc, display_rect(width, height, x, y + 46, x + 111, y + 47), display_rule);
        SelectObject(dc, small);
        cell_text(dc, display_rect(width, height, x + 8, y + 3, x + 104, y + 20),
                  display_muted, DT_LEFT, instrument_labels[i]);
        SelectObject(dc, numeric);
        cell_text(dc, display_rect(width, height, x + 8, y + 17, x + 104, y + 46),
                  (fields & channels[i]) ? display_text : display_muted, DT_LEFT, values[i]);
    }
    SelectObject(dc, small);
    if ((fields & (CRANE_PANEL_MODE - 1)) != CRANE_PANEL_MODE - 1)
        draw_word(dc, width, height, 15, 150, display_muted, L"\x2014  Reading unavailable");

    SelectObject(dc, previous_font);
    DeleteObject(numeric);
    DeleteObject(small);
    DeleteObject(heading);
}

typedef struct ControlHint {
    const wchar_t *axis;
    const wchar_t *action;
} ControlHint;

static const ControlHint boom_hints[] = {
    {L"Left stick \x2190/\x2192", L"Slew left / right"},
    {L"Left stick \x2191/\x2193", L"Raise / lower boom"},
    {L"Right stick \x2190/\x2192", L"Retract / extend boom"},
    {L"Right stick \x2191/\x2193", L"Pay out / haul in"}
};

static const wchar_t *const boom_camera_actions[] = {
    L"Look left / right", L"Look up / down"
};

static const wchar_t *const boom_toggle_hints[] = {
    L"Click right stick for camera", L"Click right stick for hydraulics"
};

static const wchar_t *const boom_keys[] = {
    L"A / D slew    W / S luff",
    L"Comma/period telescope   I/K winch"
};
static const wchar_t lift_keys[] = L"G / A Attach or release";
static const wchar_t release_keys[] = L"Load attached   G / A Release";

static void paint_controls(HDC dc, RECT area, CranePanelReadings readings) {
    static const ControlHint outrigger_hints[] = {
        {L"Stick left / right", L"Retract / extend beams"},
        {L"Stick up / down", L"Lower / raise jacks"}
    };
    static const ControlHint hoist_hints[] = {
        {L"Stick left / right", L"Retract / extend boom"},
        {L"Stick up / down", L"Pay out / haul in"}
    };
    if (!(readings.valid_fields & CRANE_PANEL_MODE) ||
        readings.mode < CRANE_PANEL_OUTRIGGERS || readings.mode > CRANE_PANEL_HOIST) return;
    const bool boom = readings.mode == CRANE_PANEL_BOOM;
    const bool camera = (readings.valid_fields & CRANE_PANEL_RIGHT_STICK_CAMERA) != 0;
    const bool outriggers = readings.mode == CRANE_PANEL_OUTRIGGERS;
    const wchar_t *caption = boom ? L"Boom" : outriggers ? L"Outriggers" : L"Hoist";
    const ControlHint *hints = boom ? boom_hints : outriggers ? outrigger_hints : hoist_hints;
    const unsigned hint_count = boom ? ARRAYSIZE(boom_hints) : ARRAYSIZE(hoist_hints);
    const int width = area.right - area.left;
    const int font_scale = MulDiv(width, PANEL_HEIGHT, CONTROLS_WIDTH);
    HFONT heading = panel_font(font_scale, 17, FW_SEMIBOLD, L"Segoe UI");
    HFONT body = panel_font(font_scale, 14, FW_NORMAL, L"Segoe UI");
    frame_display(dc, area);
    fill_display(dc, display_rect(width, font_scale, 1, 1, 371, 33), display_band);
    fill_display(dc, display_rect(width, font_scale, 1, 1, 5, 33), display_accent);
    if (boom)
        fill_display(dc, display_rect(width, font_scale, 1, 78, 371, 122), display_band);
    HGDIOBJ previous_font = SelectObject(dc, heading);
    draw_word(dc, width, font_scale, 16, 7, display_text, caption);
    SelectObject(dc, body);
    if (boom) draw_word(dc, width, font_scale, 100, 10, display_accent, boom_toggle_hints[camera]);
    for (unsigned i = 0; i < hint_count; ++i) {
        const int y = 37 + (int)i * 22;
        const wchar_t *action = hints[i].action;
        if (boom && camera && i >= 2) action = boom_camera_actions[i - 2];
        draw_word(dc, width, font_scale, 16, y, display_muted, hints[i].axis);
        draw_word(dc, width, font_scale, 154, y, display_text, action);
    }
    if (boom) {
        draw_word(dc, width, font_scale, 16, 126, display_muted, boom_keys[0]);
        draw_word(dc, width, font_scale, 16, 146, display_muted, boom_keys[1]);
    }
    if (!outriggers) {
        const bool attached = (readings.valid_fields & CRANE_PANEL_LOAD_ATTACHED) != 0;
        draw_word(dc, width, font_scale, 16, boom ? BOOM_LIFT_HINT_Y : HOIST_LIFT_HINT_Y,
                  display_accent, attached ? release_keys : lift_keys);
    }
    SelectObject(dc, previous_font);
    DeleteObject(body);
    DeleteObject(heading);
}

static LRESULT CALLBACK panel_window(HWND window, UINT message, WPARAM wparam, LPARAM lparam) {
    if (message == WM_NCHITTEST) return HTTRANSPARENT;
    if (message == WM_MOUSEACTIVATE) return MA_NOACTIVATE;
    if (message == WM_PAINT) {
        PAINTSTRUCT paint;
        HDC dc = BeginPaint(window, &paint);
        RECT bounds;
        GetClientRect(window, &bounds);
        HDC buffer = CreateCompatibleDC(dc);
        HBITMAP bitmap = buffer ? CreateCompatibleBitmap(dc, bounds.right, bounds.bottom) : NULL;
        void (*paint_view)(HDC, RECT, CranePanelReadings) =
            GetWindowLongPtrW(window, GWLP_USERDATA) ? paint_controls : paint_panel;
        if (bitmap) {
            HGDIOBJ previous = SelectObject(buffer, bitmap);
            paint_view(buffer, bounds, drawn_readings);
            BitBlt(dc, 0, 0, bounds.right, bounds.bottom, buffer, 0, 0, SRCCOPY);
            SelectObject(buffer, previous);
            DeleteObject(bitmap);
        } else paint_view(dc, bounds, drawn_readings);
        if (buffer) DeleteDC(buffer);
        EndPaint(window, &paint);
        return 0;
    }
    return DefWindowProcW(window, message, wparam, lparam);
}

static bool position_panel(HWND panel, bool controls) {
    if (!panel || GetForegroundWindow() != game_window || IsIconic(game_window)) return false;
    RECT client;
    POINT top_left = {0, 0};
    if (!GetClientRect(game_window, &client) || !ClientToScreen(game_window, &top_left)) return false;
    UINT dpi = GetDpiForWindow(game_window);
    if (!dpi) dpi = 96;
    const int margin = MulDiv(16, (int)dpi, 96);
    const int desired_width = controls ? CONTROLS_WIDTH : PANEL_WIDTH;
    const int controls_height = drawn_readings.mode == CRANE_PANEL_BOOM ? BOOM_CONTROLS_HEIGHT : CONTROLS_HEIGHT;
    const int desired_height = controls ? controls_height : PANEL_HEIGHT;
    int width = MulDiv(desired_width, (int)dpi, 96);
    if (width > client.right - 2 * margin) width = client.right - 2 * margin;
    if (width < 255) return false;
    const int height = MulDiv(desired_height, width, desired_width);
    if (height + 2 * margin > client.bottom) return false;
    RECT existing;
    const int x = top_left.x + (controls ? margin : client.right - margin - width);
    const int y = top_left.y + (controls ? (client.bottom - height) / 2 : margin);
    GetWindowRect(panel, &existing);
    if (!IsWindowVisible(panel) || existing.left != x || existing.top != y
        || existing.right != x + width || existing.bottom != y + height) {
        SetWindowPos(panel, HWND_TOP, x, y, width, height, SWP_NOACTIVATE | SWP_SHOWWINDOW);
    }
    return true;
}

static DWORD WINAPI panel_worker(void *context) {
    (void)context;
    static const wchar_t name[] = L"GroundworkCraneInstrumentPanel";
    HINSTANCE instance = GetModuleHandleW(NULL);
    WNDCLASSW window_class = {0};
    window_class.lpfnWndProc = panel_window;
    window_class.hInstance = instance;
    window_class.lpszClassName = name;
    if (!RegisterClassW(&window_class) && GetLastError() != ERROR_CLASS_ALREADY_EXISTS) {
        InterlockedExchange(&worker_started, 0);
        return 1;
    }
    HWND panel = CreateWindowExW(WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TRANSPARENT,
                                 name, L"", WS_POPUP | WS_DISABLED,
                                 0, 0, PANEL_WIDTH, PANEL_HEIGHT, game_window,
                                 NULL, instance, NULL);
    if (!panel) {
        InterlockedExchange(&worker_started, 0);
        return 1;
    }
    HWND controls = CreateWindowExW(WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TRANSPARENT,
                                    name, L"", WS_POPUP | WS_DISABLED,
                                    0, 0, CONTROLS_WIDTH, CONTROLS_HEIGHT, game_window,
                                    NULL, instance, NULL);
    if (controls) SetWindowLongPtrW(controls, GWLP_USERDATA, 1);
    while (IsWindow(game_window)) {
        MSG message;
        while (PeekMessageW(&message, NULL, 0, 0, PM_REMOVE)) {
            TranslateMessage(&message);
            DispatchMessageW(&message);
        }
        PanelPublication snapshot = latest_publication();
        if (snapshot.show && GetTickCount64() - snapshot.updated <= PUBLICATION_LIFETIME_MS
            && position_panel(panel, false)) {
            /* Update only on a new display value, rather than every game tick. */
            snapshot.readings.world_frame = 0;
            if (memcmp(&drawn_readings, &snapshot.readings, sizeof(drawn_readings))) {
                drawn_readings = snapshot.readings;
                InvalidateRect(panel, NULL, FALSE);
                if (controls) InvalidateRect(controls, NULL, FALSE);
            }
            const bool show_controls = (drawn_readings.valid_fields & CRANE_PANEL_MODE)
                                    && drawn_readings.mode >= CRANE_PANEL_OUTRIGGERS;
            if (controls && (!show_controls || !position_panel(controls, true))
                && IsWindowVisible(controls)) ShowWindow(controls, SW_HIDE);
        } else {
            if (IsWindowVisible(panel)) ShowWindow(panel, SW_HIDE);
            if (controls && IsWindowVisible(controls)) ShowWindow(controls, SW_HIDE);
        }
        MsgWaitForMultipleObjects(0, NULL, FALSE, 120, QS_ALLINPUT);
    }
    DestroyWindow(panel);
    if (controls) DestroyWindow(controls);
    InterlockedExchange(&worker_started, 0);
    return 0;
}

__declspec(dllexport) void GroundworkCranePanelTick(const void *world, CranePanelReadings *readings,
                                                    void *equipment_state, float elapsed_seconds) {
#ifdef GROUNDWORK_CRANE_CONTROLS
    if (equipment_state) {
        if (readings) *readings = (CranePanelReadings){.byte_size = sizeof(*readings)};
        crane_controls_tick(world, equipment_state, readings, elapsed_seconds);
    }
#else
    (void)equipment_state;
    (void)elapsed_seconds;
#endif
    uint32_t slot;
    uint64_t frame;
    PanelPublication next = {0};
    next.show = active_crane(world, &slot, &frame);
    if (!next.show && !InterlockedCompareExchange(&worker_started, 0, 0)) return;
    if (next.show) {
        next.updated = GetTickCount64();
        next.readings = select_readings(readings, slot, frame);
    }
    AcquireSRWLockExclusive(&publication_lock);
    publication = next;
    ReleaseSRWLockExclusive(&publication_lock);
    if (!next.show || InterlockedCompareExchange(&worker_started, 1, 0)) return;

    HWND foreground = GetForegroundWindow();
    DWORD process = 0;
    GetWindowThreadProcessId(foreground, &process);
    if (process == GetCurrentProcessId()) {
        game_window = foreground;
        HANDLE thread = CreateThread(NULL, 0, panel_worker, NULL, 0, NULL);
        if (thread) {
            CloseHandle(thread);
            return;
        }
    }
    InterlockedExchange(&worker_started, 0);
}
