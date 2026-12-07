/* Exercise the native exports without installing a Windows input hook or playing audio. */
#define WIN32_LEAN_AND_MEAN
#include <assert.h>
#include <windows.h>
#include <mmsystem.h>

static BOOL fixture_focused = TRUE, hooklift_visible;
static MSG queued;
static ULONGLONG fixture_tick = 1000;

static ULONGLONG WINAPI fixture_get_tick(void) { return fixture_tick; }

static HWND WINAPI fixture_foreground(void) {
    return fixture_focused ? (HWND)(UINT_PTR)1 : NULL;
}

static DWORD WINAPI fixture_thread(HWND window, LPDWORD process) {
    *process = window ? GetCurrentProcessId() : 0;
    return window ? 1 : 0;
}

static HHOOK WINAPI fixture_hook(int id, HOOKPROC proc, HINSTANCE module, DWORD thread) {
    (void)id; (void)proc; (void)module; (void)thread;
    return (HHOOK)(UINT_PTR)1;
}

static LRESULT WINAPI fixture_next(HHOOK hook, int code, WPARAM action, LPARAM message) {
    (void)hook; (void)code; (void)action; (void)message;
    return 0;
}

static BOOL WINAPI fixture_post(HWND window, UINT code, WPARAM action, LPARAM message) {
    queued = (MSG){ .hwnd = window, .message = code, .wParam = action, .lParam = message };
    return TRUE;
}

static BOOL WINAPI fixture_sound(LPCWSTR file, HMODULE module, DWORD mode) {
    (void)file; (void)module; (void)mode;
    return TRUE;
}

static SHORT WINAPI fixture_key_state(int key) {
    (void)key;
    return 0;
}

#define TIPPER_STANDALONE
#define GROUNDWORK_UNIFIED_PTO
#define GetForegroundWindow fixture_foreground
#define GetWindowThreadProcessId fixture_thread
#define SetWindowsHookExW fixture_hook
#define CallNextHookEx fixture_next
#define PostMessageW fixture_post
#define PlaySoundW fixture_sound
#define GetKeyState fixture_key_state
#define GetTickCount64 fixture_get_tick
#include "tipper_pto.c"
#include "hooklift_pto_panel_host.c"

#if defined(GROUNDWORK_STEAM_01410)
enum { FIXTURE_TRAILER_DATA = 0x29f8, FIXTURE_TRAILER_COUNT = 0x2a00,
       FIXTURE_FLEET_DATA = 0x2e50, FIXTURE_FLEET_COUNT = 0x2e58, FIXTURE_WORLD_SIZE = 0x3180 };
#else
enum { FIXTURE_TRAILER_DATA = 0x29f0, FIXTURE_TRAILER_COUNT = 0x29f8,
       FIXTURE_FLEET_DATA = 0x2e48, FIXTURE_FLEET_COUNT = 0x2e50, FIXTURE_WORLD_SIZE = 0x3178 };
#endif

static PtoGameplayView fixture_gameplay;
static PtoReading last_hooklift_reading;

static void fixture_set_gameplay(BOOL active) {
    fixture_gameplay.active = (DWORD)active;
    ++fixture_gameplay.sequence;
}

void pto_panel_update(HWND owner, const PtoReading *reading, BOOL visible,
                      const PtoPanelSettings *settings, const PtoBindings *bindings) {
    (void)owner; (void)reading; (void)visible; (void)settings; (void)bindings;
}

void pto_panel_update_hooklift(HWND owner, const PtoReading *reading, BOOL visible) {
    (void)owner;
    last_hooklift_reading = *reading;
    hooklift_visible = visible;
}

void pto_panel_hooklift_prompt(const wchar_t *value) { (void)value; }
void pto_panel_hooklift_controls(const wchar_t *title, const wchar_t *arm, const wchar_t *idle) {
    (void)title; (void)arm; (void)idle;
}
void pto_panel_hooklift_keys(const wchar_t *connect, const wchar_t *cargo, const wchar_t *tailgate) {
    (void)connect; (void)cargo; (void)tailgate;
}
void pto_panel_hooklift_actions(const wchar_t *connect, const wchar_t *release, const wchar_t *cargo) {
    (void)connect; (void)release; (void)cargo;
}

static void uk_handoffs(void) {
    PtoEngine engine = { .driver_hash = 7, .attached_hash = 7 };
    GroundworkTipperPhaseWithEngine(1, &engine);
    assert(pto_panel_attachment_is_current());
    config.keys[START_LOWER][0] = 'K';
    MSG event = { .hwnd = input_window, .message = WM_KEYUP, .wParam = 'K' };
    read_input(0, PM_REMOVE, (LPARAM)&event);
    assert(event.message == WM_KEYUP);
    event.message = WM_KEYDOWN;
    read_input(0, PM_REMOVE, (LPARAM)&event);
    assert(event.message == WM_NULL && captured_key['K']);

    input_events = (1L << TOGGLE_PTO) | (1L << START_RAISE);
    controller.last_tick -= .05;
    GroundworkTipperPhaseWithEngine(1, &engine);
    assert(controller.pto && controller.direction == RAISE && engine.floor > 0);
    const float position = controller.position;

    engine.driver_hash = engine.attached_hash = 9;
    input_events = (1L << TOGGLE_PTO) | (1L << START_LOWER);
    GroundworkTipperPhaseWithEngine(1, &engine);
    assert(pto_panel_attachment_is_current());
    assert(!controller.pto && controller.direction == HOLD && engine.floor == 0);
    assert(controller.position == position && input_events == 0);
    event.message = WM_KEYUP;
    read_input(0, PM_REMOVE, (LPARAM)&event);
    assert(event.message == WM_NULL && !captured_key['K']);

    engine.floor = 900;
    input_events = 1L << TOGGLE_PTO;
    InterlockedExchange64(&hitch_valid_until, 1);
    GroundworkTipperPhaseWithEngine(1, &engine);
    assert(!controller.pto && engine.floor == 0 && input_events == 0);

    fixture_focused = FALSE;
    controller.engine_rpm_floor = engine.floor = 1100;
    controller.direction = LOWER;
    GroundworkTipperPhaseWithEngine(1, &engine);
    assert(!pto_panel_attachment_is_current() && controller.direction == HOLD && engine.floor == 0);
    fixture_focused = TRUE;

    fixture_set_gameplay(FALSE);
    GroundworkTipperPhaseWithCargoView(1, &engine, 1.5f, TRUE);
    event.message = WM_KEYDOWN;
    read_input(0, PM_REMOVE, (LPARAM)&event);
    assert(event.message == WM_KEYDOWN && input_events == 0);
    assert(!pto_panel_attachment_is_current() && !pto_panel_loading_is_current());
    fixture_set_gameplay(TRUE);
    GroundworkTipperPhaseWithEngine(1, &engine);
    assert(pto_panel_attachment_is_current());
}

static void man_handoff(void) {
    unsigned char world[FIXTURE_WORLD_SIZE] = {0}, machine[0x620] = {0};
    const unsigned char *fleet = machine;
    const char *spawn = "hooklift-probe-truck";
    const uint64_t one = 1, length = (uint64_t)strlen(spawn);
    float engine[0x28c / sizeof(float)] = {0};
    memcpy(world + FIXTURE_FLEET_DATA, &fleet, sizeof fleet);
    memcpy(world + FIXTURE_FLEET_COUNT, &one, sizeof one);
    memcpy(machine + 8, &spawn, sizeof spawn);
    memcpy(machine + 16, &length, sizeof length);
    machine[0x616] = 9;
    wcscpy_s(profile_ini, _countof(profile_ini), L"fixture");
    strcpy_s(profile_spawn, _countof(profile_spawn), spawn);

    GroundworkHookliftPtoView(1, 20, 0, world, engine);
    assert(pto_hooklift_is_current() && !hooklift_visible && engine[0] == 0);
    GroundworkHookliftPtoView(2, 20, -1, world, engine);
    assert(queued.message == PTO_PANEL_MESSAGE);
    read_panel_message(0, PM_REMOVE, (LPARAM)&queued);
    assert(hooklift_visible);
    rpm_sample_time = GetTickCount64() - 100;
    GroundworkHookliftPtoView(2, 21, -1, world, engine);
    assert(engine[0] > 0 && hydraulic_playing);

    volatile uint64_t drawbar = UINT64_C(21) << 48 | UINT64_C(1) << 32;
    trailer_control_state = &drawbar;
    GroundworkHookliftPtoView(2, 21, -1, world, engine);
    read_panel_message(0, PM_REMOVE, (LPARAM)&queued);
    assert(hooklift_visible && last_hooklift_reading.control_target == PTO_TRUCK_WITH_TRAILER);
    assert(last_hooklift_reading.angle_tenths == 21 && last_hooklift_reading.direction == -1);
    drawbar |= 1;
    GroundworkHookliftPtoView(2, 21, -1, world, engine);
    read_panel_message(0, PM_REMOVE, (LPARAM)&queued);
    assert(hooklift_visible && last_hooklift_reading.control_target == PTO_TRAILER);
    assert(last_hooklift_reading.angle_tenths == 21 && last_hooklift_reading.direction == 0);
    assert(last_hooklift_reading.hooklift_actions == 0);
    trailer_cargo_controls = TRUE;
    drawbar &= (UINT64_C(1) << 48) - 1;
    GroundworkHookliftPtoView(2, 21, -1, world, engine);
    read_panel_message(0, PM_REMOVE, (LPARAM)&queued);
    assert(last_hooklift_reading.control_target == PTO_TRAILER);
    assert(last_hooklift_reading.hooklift_actions == PTO_BODY_SECURE);
    drawbar |= UINT64_C(21) << 48;
    drawbar += UINT64_C(100) << 48;
    GroundworkHookliftPtoView(2, 21, -1, world, engine);
    read_panel_message(0, PM_REMOVE, (LPARAM)&queued);
    assert(last_hooklift_reading.angle_tenths == 121 && last_hooklift_reading.direction == 1);
    assert(last_hooklift_reading.hooklift_actions == 0);
    trailer_steering_controls = trailer_radial_controls = trailer_hook_controls = TRUE;
    drawbar = (UINT64_C(1000) << 48) | (UINT64_C(1) << 32) | 1u;
    GroundworkHookliftPtoView(2, 21, -1, world, engine);
    read_panel_message(0, PM_REMOVE, (LPARAM)&queued);
    assert(last_hooklift_reading.control_target == PTO_TRAILER);
    assert(last_hooklift_reading.hooklift_actions ==
           (PTO_BODY_CONNECT | PTO_BODY_SECURE | PTO_DRAWBAR_RADIAL | PTO_TRAILER_STEERING));
    drawbar &= ~UINT64_C(1);
    GroundworkHookliftPtoView(2, 21, -1, world, engine);
    read_panel_message(0, PM_REMOVE, (LPARAM)&queued);
    assert(last_hooklift_reading.control_target == PTO_TRUCK_WITH_TRAILER);
    assert(last_hooklift_reading.hooklift_actions == (PTO_DRAWBAR_HITCH | PTO_DRAWBAR_RADIAL));
    trailer_steering_controls = trailer_radial_controls = trailer_hook_controls = FALSE;
    trailer_cargo_controls = FALSE;
    drawbar &= ~(UINT64_C(1) << 32);
    GroundworkHookliftPtoView(2, 21, -1, world, engine);
    read_panel_message(0, PM_REMOVE, (LPARAM)&queued);
    assert(hooklift_visible && last_hooklift_reading.control_target == PTO_TRUCK);
    assert(last_hooklift_reading.angle_tenths == 21 && last_hooklift_reading.direction == -1);
    trailer_control_state = NULL;
    GroundworkHookliftPtoView(2, 22, -1, world, engine);

    MSG late_panel = queued;
    fixture_set_gameplay(FALSE);
    read_panel_message(0, PM_REMOVE, (LPARAM)&late_panel);
    assert(!hooklift_visible);
    GroundworkHookliftPtoView(2, 21, -1, world, engine);
    assert(!pto_hooklift_is_current() && engine[0] == 0 && !hydraulic_playing);
    fixture_set_gameplay(TRUE);
    GroundworkHookliftPtoView(2, 21, -1, world, engine);
    read_panel_message(0, PM_REMOVE, (LPARAM)&queued);
    assert(hooklift_visible);

    // The app can leave the simulation without another export call.
    fixture_tick += GAMEPLAY_SAMPLE_MS + 1;
    assert(!pto_gameplay_is_current() && pto_hooklift_is_current());
    fixture_set_gameplay(TRUE);
    assert(pto_gameplay_is_current());

    PtoEngine uk_engine = { .driver_hash = 7, .attached_hash = 7 };
    input_events = 1L << TOGGLE_PTO;
    GroundworkTipperPhaseWithEngine(1, &uk_engine);
    assert(!pto_panel_attachment_is_current() && !controller.pto && input_events == 0);

    GroundworkHookliftPtoView(1, 21, 0, world, engine);
    assert(pto_hooklift_is_current() && engine[0] == 0 && !hydraulic_playing);
    read_panel_message(0, PM_REMOVE, (LPARAM)&queued);
    assert(!hooklift_visible);

    rpm_floor = engine[0] = 1100;
    fixture_focused = FALSE;
    GroundworkHookliftPtoView(2, 21, -1, world, engine);
    assert(!pto_hooklift_is_current() && engine[0] == 0 && !hydraulic_playing);
    fixture_focused = TRUE;
    machine[0x616] = 10;
    GroundworkHookliftPtoView(2, 21, -1, world, engine);
    assert(!pto_hooklift_is_current() && engine[0] == 0);
}

static void flatbed_candidates(void) {
    unsigned char world[FIXTURE_WORLD_SIZE] = {0}, machine[0x620] = {0}, bodies[4][0x238] = {0};
    const unsigned char *fleet = machine, *body_vector = bodies[0];
    const char *const identities[] = {
        "runtime-low-loader-1", "runtime-low-loader-B",
        "runtime-low-loader-C", "runtime-low-loader-2",
    };
    const float x_positions[] = {1.0f, 1.7f, 0.6f, 0.1f};
    const uint64_t one = 1, count = _countof(identities), length = 20;
    const float w = 1.0f, y = -1.755f, z = -4.43f;
    memcpy(world + FIXTURE_FLEET_DATA, &fleet, sizeof fleet);
    memcpy(world + FIXTURE_FLEET_COUNT, &one, sizeof one);
    memcpy(world + FIXTURE_TRAILER_DATA, &body_vector, sizeof body_vector);
    memcpy(world + FIXTURE_TRAILER_COUNT, &count, sizeof count);
    for (unsigned i = 0; i < _countof(bodies); ++i) {
        memcpy(bodies[i] + 0x48, &identities[i], sizeof identities[i]);
        memcpy(bodies[i] + 0x50, &length, sizeof length);
        memcpy(bodies[i] + 0x184, &w, sizeof w);
        memcpy(bodies[i] + 0x188, &x_positions[i], sizeof x_positions[i]);
        memcpy(bodies[i] + 0x18c, &y, sizeof y);
        memcpy(bodies[i] + 0x190, &z, sizeof z);
    }
    hook_count = 2;
    hook_samples[1][0] = 1.0f;
    body_prompt(world, 0);
    unsigned nearest = 2166136261u;
    for (const char *c = identities[2]; *c; ++c)
        nearest = (nearest ^ (unsigned char)*c) * 16777619u;
    assert(candidate_hash == nearest && body_actions == PTO_BODY_CONNECT);
    assert(wcsstr(prompt, L"Connect Flatbed"));

    memcpy(bodies[1], &one, sizeof one);
    bodies[1][0x232] = 2;
    body_prompt(world, 0);
    assert(!candidate_hash && body_actions == PTO_BODY_SECURE);
    assert(!wcscmp(prompt, L"Flatbed connected"));
}

int main(void) {
    gameplay_view = &fixture_gameplay;
    assert(!pto_gameplay_is_current());
    fixture_set_gameplay(TRUE);
    assert(pto_gameplay_is_current());
    fixture_gameplay.journal_open = TRUE;
    fixture_set_gameplay(TRUE);
    assert(!pto_gameplay_is_current());
    assert(!pto_gameplay_is_current());
    fixture_gameplay.journal_open = FALSE;
    assert(pto_gameplay_is_current());
    fixture_gameplay.controls_blocked = TRUE;
    assert(!pto_gameplay_is_current());
    fixture_gameplay.controls_blocked = FALSE;
    assert(pto_gameplay_is_current());
    uk_handoffs();
    man_handoff();
    flatbed_candidates();
    const char *const flatbeds[] = { "runtime-low-loader-1", "runtime-low-loader-A", "runtime-low-loader-Z" };
    unsigned capabilities = 0;
    assert(!wcscmp(body_profile("runtime-low-loader-0", 20, &capabilities), L"runtime-low-loader-0"));
    assert(capabilities == (PTO_BODY_TIP | PTO_BODY_TAILGATE));
    for (unsigned i = 0; i < _countof(flatbeds); ++i) {
        assert(!wcscmp(body_profile(flatbeds[i], 20, &capabilities), L"runtime-low-loader-1"));
        assert(capabilities == PTO_BODY_SECURE);
        assert(!body_profile(flatbeds[i], 19, &capabilities));
    }
    assert(!body_profile("runtime-low-loader-2", 20, &capabilities));
    assert(!body_profile("runtime-low-loader-21", 21, &capabilities));
    assert(!body_profile("runtime-low-loader-a", 20, &capabilities));
    assert(!body_profile("runtime-low-loadee-A", 20, &capabilities));
    wchar_t key[32] = L"U";
    read_binding("low-loader-cargo-toggle: Key(KeyR),", "low-loader-cargo-toggle", "Key(", key, L"Equipment");
    assert(!wcscmp(key, L"R"));
    read_binding("low-loader-cargo-toggle: None,", "low-loader-cargo-toggle", "Key(", key, L"Equipment");
    assert(!wcscmp(key, L"Equipment"));
    read_binding("low-loader-sideboards-toggle: Button(LeftThumb),",
                 "low-loader-sideboards-toggle", "Button(", key, L"");
    assert(!wcscmp(key, L"L3"));
    puts("PASS: shared PTO hides in menus, rejects stale commands and displays the active truck or trailer");
    return 0;
}
