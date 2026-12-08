/* Private Groundwork preview plug-in. The host passes the native reverse
 * ramp phase (1 = stowed), and uses the returned phase for all three parts. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <float.h>
#include <string.h>
#include <share.h>
#include <stdio.h>
#include <stdlib.h>
#include <wchar.h>
#include <wctype.h>
#include "tipper_pto_panel.h"
#include "tipper_pto_motion.h"
#include "pto_rpm.h"

#define PTO_STATUS_MESSAGE (WM_APP + 0x298)
enum { NO_KEY = 0, INVALID_KEY = -1, NUMPAD_ENTER = VK_RETURN + 0x100,
       CTRL_KEY = 0x200, HITCH_SAMPLE_LIFETIME_MS = 250 };

static const wchar_t *action_names[] = { L"PTO", L"Raise", L"Hold", L"Lower", L"Panel" };
static const wchar_t *defaults[][2] = {
    {L"NUMPAD0", L"NONE"}, {L"I", L"NUMPAD8"}, {L"F8", L"NUMPAD5"},
    {L"K", L"NUMPAD2"}, {L"NUMPAD9", L"NONE"}
};
static struct {
    int keys[ACTION_COUNT][2];
    BOOL show_panel, used_defaults, log_status;
    PtoPanelSettings panel;
    unsigned raise_rpm, hold_rpm, lower_rpm;
    PtoBindings bindings;
} config;

static struct {
    double last_tick;
    double last_report;
    double last_panel;
    float position;
    float air_bar, oil_bar, oil_celsius;
    float engine_rpm_floor;
    unsigned reported_dash_rpm, reported_audio_rpm;
    unsigned driver;
    enum Direction direction;
    float stick_axis;
    BOOL pto;
    BOOL ready, panel_was_visible;
    FILE *log;
} controller;
static HHOOK input_hook;
static HWND input_window;
static volatile LONG input_events;
static BYTE captured_key[NUMPAD_ENTER + 1];
static BOOL radial_managed;

static struct {
    float position;
    enum Direction direction;
    BOOL pto;
} reported = { -1.0f, HOLD, FALSE };

typedef struct {
    volatile float floor;
    volatile float dash;
    volatile float audio;
#ifdef TIPPER_STANDALONE
    volatile unsigned driver_hash;
    volatile unsigned attached_hash;
#endif
} PtoEngine;

static volatile LONG64 hitch_valid_until;
static volatile LONG64 loading_valid_until;
static volatile LONG handoff_epoch;

#ifdef GROUNDWORK_UNIFIED_PTO
enum { GAMEPLAY_SAMPLE_MS = 300, GAMEPLAY_VIEW_OFFSET = 0x3e0 };
typedef struct {
    char signature[8];
    volatile DWORD active, sequence;
    volatile BYTE controls_blocked;
    volatile BYTE journal_open;
} PtoGameplayView;

static const PtoGameplayView *gameplay_view;
static INIT_ONCE gameplay_view_init = INIT_ONCE_STATIC_INIT;
static volatile LONG64 last_gameplay_sample;

static BOOL CALLBACK locate_gameplay_view(PINIT_ONCE once, PVOID argument, PVOID *context) {
    (void)once;
    (void)argument;
    (void)context;
    const unsigned char *image = (const unsigned char *)GetModuleHandleW(NULL);
    if (!image) return TRUE;
    const IMAGE_DOS_HEADER *dos = (const IMAGE_DOS_HEADER *)image;
    const IMAGE_NT_HEADERS64 *pe = (const IMAGE_NT_HEADERS64 *)(image + dos->e_lfanew);
    const IMAGE_SECTION_HEADER *section = IMAGE_FIRST_SECTION(pe);
    for (WORD index = 0; index < pe->FileHeader.NumberOfSections; ++index) {
        if (memcmp(section[index].Name, ".ptodata", 8) && memcmp(section[index].Name, ".manptoi", 8)) continue;
        if (section[index].Misc.VirtualSize < GAMEPLAY_VIEW_OFFSET + sizeof(PtoGameplayView)) break;
        const PtoGameplayView *view =
            (const PtoGameplayView *)(image + section[index].VirtualAddress + GAMEPLAY_VIEW_OFFSET);
        if (!memcmp(view->signature, "PTOGAME2", sizeof view->signature)) gameplay_view = view;
        break;
    }
    return TRUE;
}

BOOL pto_gameplay_is_current(void) {
    InitOnceExecuteOnce(&gameplay_view_init, locate_gameplay_view, NULL, NULL);
    if (!gameplay_view) return FALSE;
    for (;;) {
        const LONG64 last = InterlockedCompareExchange64(&last_gameplay_sample, 0, 0);
        const DWORD sequence = gameplay_view->sequence;
        if (!sequence) return FALSE;
        const DWORD now = (DWORD)GetTickCount64();
        if (sequence == (DWORD)((ULONGLONG)last >> 32))
            return gameplay_view->active == 1 && !gameplay_view->controls_blocked && !gameplay_view->journal_open &&
                now - (DWORD)last <= GAMEPLAY_SAMPLE_MS;
        const LONG64 sample = (LONG64)(((ULONGLONG)sequence << 32) | now);
        if (InterlockedCompareExchange64(&last_gameplay_sample, sample, last) == last)
            return gameplay_view->active == 1 && !gameplay_view->controls_blocked && !gameplay_view->journal_open;
    }
}
#endif

BOOL pto_panel_attachment_is_current(void) {
    const ULONGLONG deadline = (ULONGLONG)InterlockedCompareExchange64(&hitch_valid_until, 0, 0);
    return deadline != 0 && GetTickCount64() < deadline;
}

BOOL pto_panel_loading_is_current(void) {
    const ULONGLONG deadline = (ULONGLONG)InterlockedCompareExchange64(&loading_valid_until, 0, 0);
    return deadline != 0 && GetTickCount64() < deadline;
}

static int base_key_code(const wchar_t *value) {
    if (_wcsicmp(value, L"NONE") == 0 || !*value) return NO_KEY;
    if (value[1] == L'\0' && ((value[0] >= L'0' && value[0] <= L'9') ||
        (towupper(value[0]) >= L'A' && towupper(value[0]) <= L'Z')))
        return (int)towupper(value[0]);
    if (_wcsnicmp(value, L"NUMPAD", 6) == 0 && wcslen(value) == 7 &&
        value[6] >= L'0' && value[6] <= L'9')
        return VK_NUMPAD0 + value[6] - L'0';
    if (towupper(value[0]) == L'F' && value[1] >= L'1' && value[1] <= L'9') {
        wchar_t *end;
        long number = wcstol(value+1, &end, 10);
        if (*end == L'\0' && number >= 1 && number <= 24) return VK_F1 + (int)number - 1;
    }
    const struct { const wchar_t *name; int key; } names[] = {
        {L"NUMPADENTER", NUMPAD_ENTER}, {L"ADD", VK_ADD}, {L"SUBTRACT", VK_SUBTRACT},
        {L"MULTIPLY", VK_MULTIPLY}, {L"DIVIDE", VK_DIVIDE}, {L"DECIMAL", VK_DECIMAL},
        {L"UP", VK_UP}, {L"DOWN", VK_DOWN}, {L"LEFT", VK_LEFT}, {L"RIGHT", VK_RIGHT},
        {L"HOME", VK_HOME}, {L"END", VK_END}, {L"INSERT", VK_INSERT}, {L"DELETE", VK_DELETE},
        {L"PAGEUP", VK_PRIOR}, {L"PAGEDOWN", VK_NEXT}, {L"SPACE", VK_SPACE}, {L"ENTER", VK_RETURN}
    };
    for (size_t i = 0; i < _countof(names); ++i)
        if (_wcsicmp(value, names[i].name) == 0) return names[i].key;
    return INVALID_KEY;
}

static int key_code(const wchar_t *value) {
    if (_wcsnicmp(value, L"CTRL+", 5) != 0)
        return base_key_code(value);
    const int base = base_key_code(value+5);
    return base > 0 ? base | CTRL_KEY : INVALID_KEY;
}

/* The unified Equipment path mirrors the MAN tipper's held stick: releasing
 * the direction returns the hydraulic valve to neutral. Legacy standalone
 * PTO bindings retain their existing latched behaviour. */
#ifdef GROUNDWORK_UNIFIED_PTO
static BOOL binding_down(const int binding[2]) {
    for (int alias = 0; alias < 2; ++alias) {
        const int key = binding[alias];
        if (key <= 0) continue;
        const int base = key & 0xff;
        if (!(GetAsyncKeyState(base) & 0x8000)) continue;
        if ((key & CTRL_KEY) && !(GetAsyncKeyState(VK_CONTROL) & 0x8000)) continue;
        return TRUE;
    }
    return FALSE;
}
#endif

static unsigned read_rpm(const wchar_t *ini, const wchar_t *name, unsigned fallback) {
    unsigned rpm = GetPrivateProfileIntW(L"Engine", name, (INT)fallback, ini);
    return rpm >= 600 && rpm <= 1800 ? rpm : fallback;
}

static void load_config(void) {
    wchar_t ini[MAX_PATH];
    DWORD length = GetModuleFileNameW(NULL, ini, _countof(ini));
    wchar_t *name = length && length < _countof(ini) ? wcsrchr(ini, L'\\') : NULL;
    if (!name || wcscpy_s(name+1, _countof(ini) - (size_t)(name+1-ini), L"Tipper PTO.ini"))
        wcscpy_s(ini, _countof(ini), L".\\Tipper PTO.ini");
    wchar_t raw[ACTION_COUNT][2][24];
    BOOL valid = TRUE;
    for (int action = 0; action < ACTION_COUNT; ++action) {
        wchar_t alias[32];
        swprintf_s(alias, _countof(alias), L"%lsAlt", action_names[action]);
        for (int index = 0; index < 2; ++index) {
            GetPrivateProfileStringW(L"Keys", index ? alias : action_names[action],
                     defaults[action][index], raw[action][index], _countof(raw[action][index]), ini);
            int code = key_code(raw[action][index]);
            config.keys[action][index] = code;
            if (code == INVALID_KEY) valid = FALSE;
            if (code > 0)
                for (int earlier = 0; earlier <= action; ++earlier)
                    for (int previous = 0; previous < (earlier == action ? index : 2); ++previous)
                        if (config.keys[earlier][previous] == code) valid = FALSE;
        }
    }
    if (!valid) {
        config.used_defaults = TRUE;
        for (int action = 0; action < ACTION_COUNT; ++action)
            for (int index = 0; index < 2; ++index) {
                wcscpy_s(raw[action][index], _countof(raw[action][index]), defaults[action][index]);
                config.keys[action][index] = key_code(defaults[action][index]);
            }
    }
    config.show_panel = GetPrivateProfileIntW(L"Panel", L"Visible", 0, ini) != 0;
    config.log_status = GetPrivateProfileIntW(L"Diagnostics", L"StatusLog", 0, ini) != 0;
    const unsigned scale = GetPrivateProfileIntW(L"Panel", L"ScalePercent", 100, ini);
    const unsigned offset_x = GetPrivateProfileIntW(L"Panel", L"OffsetX", 16, ini);
    const unsigned offset_y = GetPrivateProfileIntW(L"Panel", L"OffsetY", 16, ini);
    config.panel.scale = scale >= 65 && scale <= 160 ? (int)scale : 100;
    config.panel.offset_x = offset_x <= 4096 ? (int)offset_x : 16;
    config.panel.offset_y = offset_y <= 4096 ? (int)offset_y : 16;
    wchar_t layout[24];
    GetPrivateProfileStringW(L"Panel", L"Layout", L"Full", layout, _countof(layout), ini);
    config.panel.compact = _wcsicmp(layout, L"Compact") == 0;
    config.raise_rpm = read_rpm(ini, L"RaiseRPM", 1300);
    config.hold_rpm = read_rpm(ini, L"HoldRPM", 800);
    config.lower_rpm = read_rpm(ini, L"LowerRPM", 700);
    wchar_t corner[24];
    GetPrivateProfileStringW(L"Panel", L"Corner", L"TopLeft", corner, _countof(corner), ini);
    if (_wcsicmp(corner, L"TopRight") == 0) config.panel.corner = TOP_RIGHT;
    else if (_wcsicmp(corner, L"BottomLeft") == 0) config.panel.corner = BOTTOM_LEFT;
    else if (_wcsicmp(corner, L"BottomRight") == 0) config.panel.corner = BOTTOM_RIGHT;
    for (int action = 0; action < ACTION_COUNT; ++action) {
        const int index = config.keys[action][1] != NO_KEY &&
            ((action != TOGGLE_PTO && action != TOGGLE_PANEL) || config.keys[action][0] == NO_KEY);
        const int code = config.keys[action][index];
        wchar_t *caption = config.bindings.key[action];
        const size_t caption_size = _countof(config.bindings.key[action]);
        if (code >= VK_NUMPAD0 && code <= VK_NUMPAD9)
            swprintf_s(caption, caption_size, L"Num %d", code - VK_NUMPAD0);
        else if (code == NO_KEY)
            wcscpy_s(caption, caption_size, L"Unbound");
        else
            wcscpy_s(caption, caption_size, raw[action][index]);
    }
}

static int event_key(const MSG *event) {
    int key = (int)event->wParam;
    const BOOL extended = (event->lParam & (1L << 24)) != 0;
    if (key == VK_RETURN && extended) return NUMPAD_ENTER;
    if (!extended) {
        switch (key) {
            case VK_INSERT: return VK_NUMPAD0;
            case VK_END: return VK_NUMPAD1;
            case VK_DOWN: return VK_NUMPAD2;
            case VK_NEXT: return VK_NUMPAD3;
            case VK_LEFT: return VK_NUMPAD4;
            case VK_CLEAR: return VK_NUMPAD5;
            case VK_RIGHT: return VK_NUMPAD6;
            case VK_HOME: return VK_NUMPAD7;
            case VK_UP: return VK_NUMPAD8;
            case VK_PRIOR: return VK_NUMPAD9;
            case VK_DELETE: return VK_DECIMAL;
        }
    }
    return key;
}

static LRESULT CALLBACK read_input(int code, WPARAM action, LPARAM message) {
    if (code >= 0 && action == PM_REMOVE) {
        MSG *event = (MSG *)message;
        if (event->message == PTO_STATUS_MESSAGE && event->hwnd == input_window) {
            const LONG epoch = (LONG)(((UINT_PTR)event->lParam >> 7) & 0x1ffffff);
            if (epoch == (InterlockedCompareExchange(&handoff_epoch, 0, 0) & 0x1ffffff)) {
                PtoReading reading = {
                    .angle_tenths = (unsigned)(event->wParam & 1023),
                    .air_tenths = (unsigned)((event->wParam >> 10) & 255),
                    .oil_bar = (unsigned)((event->wParam >> 18) & 255),
                    .oil_celsius = (unsigned)((event->wParam >> 26) & 255),
                    .direction = (int)(event->lParam & 3) - 1,
                    .pto = (event->lParam & 4) != 0,
                    .payload_unit = (enum PtoPayloadUnit)((event->lParam >> 4) & 3),
                    .cargo_only = (event->lParam & 64) != 0,
                    .stick_control = (event->lParam & 32) != 0,
                };
                const DWORD payload_bits = (DWORD)((UINT_PTR)event->lParam >> 32);
                memcpy(&reading.payload, &payload_bits, sizeof reading.payload);
                const BOOL visible = (event->lParam & 8) != 0 && pto_gameplay_is_current() &&
                    (reading.cargo_only ? pto_panel_loading_is_current() : pto_panel_attachment_is_current());
                pto_panel_update(input_window, &reading, visible, &config.panel, &config.bindings);
            }
            event->message = WM_NULL;
        }
        if (event->hwnd == input_window &&
            (event->message == WM_KEYDOWN || event->message == WM_KEYUP)) {
            const int base = event_key(event);
            if (base > 0 && base < (int)_countof(captured_key)) {
                const BOOL fresh = event->message == WM_KEYDOWN && !(event->lParam & (1L << 30));
                if (fresh) captured_key[base] = FALSE;
                if (captured_key[base]) {
                    if (event->message == WM_KEYUP) captured_key[base] = FALSE;
                    event->message = WM_NULL;
                } else if (fresh && GetForegroundWindow() == input_window && pto_gameplay_is_current()
#ifdef TIPPER_STANDALONE
                           && pto_panel_attachment_is_current()
#endif
#ifdef GROUNDWORK_UNIFIED_PTO
                           && !pto_hooklift_is_current()
#endif
                ) {
                    const int key = (GetKeyState(VK_CONTROL) & 0x8000) ? base | CTRL_KEY : base;
                    for (int binding = 0; binding < ACTION_COUNT; ++binding) {
                        if (config.keys[binding][0] != key && config.keys[binding][1] != key) continue;
                        if (radial_managed && (!controller.pto || binding == TOGGLE_PTO ||
                                               binding == TOGGLE_PANEL)) continue;
                        captured_key[base] = TRUE;
                        InterlockedOr(&input_events, 1L << binding);
                        event->message = WM_NULL;
                        break;
                    }
                }
            }
        }
    }
    return CallNextHookEx(NULL, code, action, message);
}

static double now_seconds(void) {
    LARGE_INTEGER frequency, counter;
    QueryPerformanceFrequency(&frequency);
    QueryPerformanceCounter(&counter);
    return (double)counter.QuadPart / (double)frequency.QuadPart;
}

static void report(double now) {
    if (!config.log_status) return;
    if (controller.direction == reported.direction && controller.pto == reported.pto &&
        (controller.position == reported.position || now - controller.last_report < 0.20))
        return;

    if (controller.log == NULL) {
        controller.log = _wfsopen(L"Tipper PTO status.log", L"w", _SH_DENYWR);
        if (controller.log && config.used_defaults)
            fputs("Unrecognised or duplicate binding. Using default keys.\n", controller.log);
    }
    if (controller.log != NULL) {
        fprintf(controller.log, "PTO %s | %s | %.2f degrees\n",
                controller.pto ? "ON" : "OFF",
                controller.direction == RAISE ? "RAISE" :
                controller.direction == LOWER ? "LOWER" : "HOLD",
                controller.position * 49.0f);
        fflush(controller.log);
    }
    controller.last_report = now;
    reported.position = controller.position;
    reported.direction = controller.direction;
    reported.pto = controller.pto;
}

static void update_gauges(double now, float dt, BOOL visible, BOOL cargo_only,
                          enum PtoPayloadUnit payload_unit, float payload) {
    const BOOL lifting = controller.direction == RAISE;
    const BOOL lowering = controller.direction == LOWER;
    const float demand = lifting ? 175.0f + 24.0f * (1.0f-controller.position)
                       : lowering ? 15.0f : controller.pto ? 7.0f : 0.0f;
    const float air_target = lifting || lowering ? 7.8f : 8.6f;
    controller.air_bar += (air_target-controller.air_bar) * dt * 0.55f;
    controller.oil_bar += (demand-controller.oil_bar) * dt * 6.0f;
    const float heat_target = controller.pto ? (lifting ? 94.0f : 63.0f) : 27.0f;
    controller.oil_celsius += (heat_target-controller.oil_celsius) * dt * 0.019f;
    if (input_hook && (visible != controller.panel_was_visible ||
                       (visible && now-controller.last_panel >= 0.05))) {
        const WPARAM angle = (WPARAM)(controller.position * 490.0f + 0.5f);
        const WPARAM air = (WPARAM)(controller.air_bar * 10.0f + 0.5f);
        const WPARAM oil = (WPARAM)(controller.oil_bar + 0.5f);
        const WPARAM temperature = (WPARAM)(controller.oil_celsius + 0.5f);
        DWORD payload_bits;
        memcpy(&payload_bits, &payload, sizeof payload_bits);
        const UINT_PTR flags = (UINT_PTR)(controller.direction + 1 + (controller.pto ? 4 : 0) +
                                         (visible ? 8 : 0)) | ((UINT_PTR)payload_unit << 4)
                              | (radial_managed ? 32 : 0)
                              | (cargo_only ? 64 : 0)
                              | ((UINT_PTR)(InterlockedCompareExchange(&handoff_epoch, 0, 0) & 0x1ffffff) << 7);
        PostMessageW(input_window, PTO_STATUS_MESSAGE,
                     angle | (air << 10) | (oil << 18) | (temperature << 26),
                     (LPARAM)(flags | ((UINT_PTR)payload_bits << 32)));
        controller.last_panel = now;
        controller.panel_was_visible = visible;
    }
}

static void update_engine(PtoEngine *engine, float dt) {
    const float target = !controller.pto ? 0 :
        (float)(controller.direction == RAISE ? config.raise_rpm :
                controller.direction == LOWER ? config.lower_rpm : config.hold_rpm);
    controller.engine_rpm_floor = pto_rpm_step(controller.engine_rpm_floor, target, dt);
    engine->floor = controller.engine_rpm_floor;
}

static void release_controls(PtoEngine *engine) {
    controller.direction = HOLD;
    controller.stick_axis = 0.0f;
    controller.pto = FALSE;
    controller.engine_rpm_floor = 0;
    engine->floor = 0;
    InterlockedExchange(&input_events, 0);
}

static void report_engine(const PtoEngine *engine) {
    if (!controller.log) return;
    const unsigned dash = (unsigned)(engine->dash + 0.5f);
    const unsigned audio = (unsigned)(engine->audio + 0.5f);
    if (!dash && !audio) return;
    const unsigned rounded_dash = (dash + 12) / 25 * 25;
    const unsigned rounded_audio = (audio + 12) / 25 * 25;
    if (rounded_dash == controller.reported_dash_rpm && rounded_audio == controller.reported_audio_rpm)
        return;
    fprintf(controller.log, "TT-66 tachometer %u RPM | engine sound %u RPM\n", dash, audio);
    fflush(controller.log);
    controller.reported_dash_rpm = rounded_dash;
    controller.reported_audio_rpm = rounded_audio;
}

static float update_pto(float native_phase, PtoEngine *engine,
                        enum PtoPayloadUnit payload_unit, float payload, BOOL loading) {
    const double now = now_seconds();
    if (!controller.ready) {
        load_config();
#ifndef TIPPER_STANDALONE
        controller.position = native_phase >= 0 && native_phase <= 1 ? 1 - native_phase : 0;
#else
        (void)native_phase;
#endif
        controller.last_tick = now;
        controller.air_bar = 8.6f;
        controller.oil_celsius = 27.0f;
        controller.ready = TRUE;
    }

    const double elapsed = now - controller.last_tick;
    float dt = (float)(elapsed < 0.1 ? elapsed : 0.1);
    controller.last_tick = now;
    DWORD foreground_pid = 0;
    const HWND foreground = GetForegroundWindow();
    const DWORD input_thread = GetWindowThreadProcessId(foreground, &foreground_pid);
    const BOOL focused = foreground_pid == GetCurrentProcessId() && pto_gameplay_is_current();
#ifdef TIPPER_STANDALONE
    /* The native bridge supplies an attachment hash only in the supported tipper path. */
    const unsigned driver = engine->driver_hash;
    const BOOL hitched = driver && engine->attached_hash == driver;
#else
    const unsigned driver = 1;
    const BOOL hitched = TRUE;
#endif
#ifdef GROUNDWORK_UNIFIED_PTO
    const BOOL hooklift_active = pto_hooklift_is_current();
#else
    const BOOL hooklift_active = FALSE;
#endif
    const BOOL controls_active = focused && hitched && !hooklift_active;
    const BOOL cargo_only = focused && !hitched && !hooklift_active && loading &&
        payload_unit == PTO_PAYLOAD_CUBIC_METRES && _finite((double)payload) && payload >= 0.0f;
    const unsigned next_driver = controls_active ? driver : 0;
    if (next_driver != controller.driver || (controls_active && !pto_panel_attachment_is_current())) {
        InterlockedIncrement(&handoff_epoch);
        InterlockedExchange64(&hitch_valid_until, 0);
        release_controls(engine);
        controller.driver = next_driver;
        if (radial_managed && controls_active && native_phase >= 0 && native_phase <= 1)
            controller.position = 1 - native_phase;
        controller.last_panel = now - 1;
        dt = 0;
    }
    InterlockedExchange64(&hitch_valid_until,
                         controls_active ? (LONG64)(GetTickCount64() + HITCH_SAMPLE_LIFETIME_MS) : 0);
    InterlockedExchange64(&loading_valid_until,
                         cargo_only ? (LONG64)(GetTickCount64() + HITCH_SAMPLE_LIFETIME_MS) : 0);
    if (!input_hook && (controls_active || cargo_only)) {
        input_window = foreground;
        input_hook = SetWindowsHookExW(WH_GETMESSAGE, read_input, NULL, input_thread);
        if (input_hook) reported.position = -1;
    }
    if (!controls_active) {
        release_controls(engine);
        update_gauges(now, dt, cargo_only, cargo_only,
                      cargo_only ? payload_unit : PTO_PAYLOAD_UNAVAILABLE,
                      cargo_only ? payload : 0.0f);
        report(now);
        return 1 - controller.position;
    }
    const LONG pressed = InterlockedExchange(&input_events, 0);
    if (pressed & (1L << TOGGLE_PANEL)) config.show_panel = !config.show_panel;
    if (pressed & (1L << TOGGLE_PTO)) {
        controller.pto = !controller.pto;
        if (controller.direction == RAISE && !controller.pto)
            controller.direction = HOLD;
    }
    if (pressed & (1L << SELECT_HOLD) || ((pressed & (1L << START_RAISE)) && (pressed & (1L << START_LOWER))))
        controller.direction = HOLD;
    else if (pressed & (1L << START_LOWER))
        controller.direction = LOWER;
    else if (pressed & (1L << START_RAISE) && controller.pto)
        controller.direction = RAISE;

#ifdef GROUNDWORK_UNIFIED_PTO
    if (radial_managed) {
        if (!controller.pto) {
            controller.direction = HOLD;
        } else {
            const float stick = controller.stick_axis;
            if (stick > 0.12f) controller.direction = RAISE;
            else if (stick < -0.12f) controller.direction = LOWER;
            else {
                const BOOL raise = binding_down(config.keys[START_RAISE]);
                const BOOL lower = binding_down(config.keys[START_LOWER]);
                controller.direction = raise == lower ? HOLD : raise ? RAISE : LOWER;
            }
        }
    }
#endif

    tipper_pto_step(&controller.position, &controller.direction, dt);
    if (!_finite((double)payload) || payload < 0.0f)
        payload_unit = PTO_PAYLOAD_UNAVAILABLE;
    if (payload_unit == PTO_PAYLOAD_UNAVAILABLE || payload == 0.0f)
        payload = 0.0f;
    update_engine(engine, dt);
    update_gauges(now, dt, config.show_panel && pto_panel_attachment_is_current(), FALSE, payload_unit, payload);
    report(now);
    report_engine(engine);
    return 1 - controller.position;
}

/* These entry points preserve the existing engine block and old host ABI.
 * Use an unavailable value (negative or non-finite) when a sample is missing. */
__declspec(dllexport) float GroundworkTipperPhaseWithEngine(float native_phase, PtoEngine *engine) {
    return update_pto(native_phase, engine, PTO_PAYLOAD_UNAVAILABLE, 0.0f, FALSE);
}

__declspec(dllexport) float GroundworkTipperPhaseWithCargo(float native_phase, PtoEngine *engine,
                                                         float payload_kg) {
    return update_pto(native_phase, engine, PTO_PAYLOAD_KG, payload_kg, FALSE);
}

__declspec(dllexport) float GroundworkTipperPhaseWithCargoVolume(float native_phase, PtoEngine *engine,
                                                               float payload_m3) {
    return update_pto(native_phase, engine, PTO_PAYLOAD_CUBIC_METRES, payload_m3, FALSE);
}

__declspec(dllexport) float GroundworkTipperPhaseWithCargoView(float native_phase, PtoEngine *engine,
                                                             float payload_m3, BOOL loading) {
    return update_pto(native_phase,engine,PTO_PAYLOAD_CUBIC_METRES,payload_m3,loading);
}

/* The Equipment dial owns activation in hosts which call this entry point. */
__declspec(dllexport) unsigned GroundworkTipperRadialPto(unsigned command) {
    radial_managed = TRUE;
    if ((command == 1 || command == 2) && controller.driver &&
        pto_panel_attachment_is_current() && pto_gameplay_is_current()) {
        controller.pto = command == 1;
        config.show_panel = controller.pto;
        controller.direction = HOLD;
        InterlockedExchange(&input_events, 0);
    }
    return controller.pto ? 1u : 0u;
}

/* The Steam vehicle input bridge supplies the right-stick vertical axis.
 * Positive raises the bed, negative lowers it. */
__declspec(dllexport) void GroundworkTipperStick(float axis) {
    controller.stick_axis = _finite((double)axis) ? axis : 0.0f;
}
