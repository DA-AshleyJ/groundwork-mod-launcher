#define WIN32_LEAN_AND_MEAN
#include "tipper_pto_panel.h"
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <math.h>
#include <wchar.h>
#include <mmsystem.h>
#include "pto_rpm.h"

#if defined(GROUNDWORK_STEAM_01410)
enum { WORLD_TRAILER_DATA = 0x29f8, WORLD_TRAILER_COUNT = 0x2a00,
       WORLD_FLEET_DATA = 0x2e50, WORLD_FLEET_COUNT = 0x2e58, WORLD_ACTIVE_MACHINE = 0x3178 };
#else
enum { WORLD_TRAILER_DATA = 0x29f0, WORLD_TRAILER_COUNT = 0x29f8,
       WORLD_FLEET_DATA = 0x2e48, WORLD_FLEET_COUNT = 0x2e50, WORLD_ACTIVE_MACHINE = 0x3170 };
#endif

enum { PTO_PANEL_MESSAGE = WM_APP + 0x2d1, PANEL_SAMPLE_MS = 350, PANEL_REFRESH_MS = 150,
       PANEL_BODY_ACTION_SHIFT = 12, PANEL_CONTROL_TARGET_SHIFT = 20,
       PANEL_TIP_ONLY = 1u << 22, PANEL_DRAWBAR_ONLY = 1u << 23,
       PANEL_NATIVE_HOOK = 1u << 24,
       VIEW_TIP_ONLY = 1u << 8, VIEW_DRAWBAR_ONLY = 1u << 9, VIEW_NATIVE_HOOK = 1u << 10 };
/* Optional Steam bridge: read the simulation's current Equipment offer, then
   sample a press edge. Only the simulation can authorize a body transition. */
enum { NATIVE_HOOK_KEY_EDGE = 0x28c, NATIVE_HOOK_OFFER = 0x290, NATIVE_HOOK_BLOCKER = 0x294,
       NATIVE_HOOK_ATTACH = 7, NATIVE_HOOK_RELEASE = 8 };

static HHOOK window_hook;
static HWND game_window;
static volatile LONG64 valid_until;
static unsigned previous_status, previous_travel;
static int previous_direction;
static enum PtoControlTarget previous_target;
static BOOL previous_tip_only, previous_drawbar_only, previous_native_hook;
static const volatile uint64_t *trailer_control_state;
static BOOL trailer_cargo_controls;
static BOOL trailer_hook_controls;
static BOOL trailer_steering_controls;
static BOOL trailer_radial_controls;
static ULONGLONG last_trailer_movement;
static wchar_t prompt[160], previous_prompt[160], connect_key[32];
static wchar_t cargo_key[32] = L"U";
static wchar_t arm_lower_key[32], arm_load_key[32];
static wchar_t native_attach_key[32] = L"F9", native_release_key[32] = L"F10";
static int native_attach_vk = VK_F9, native_release_vk = VK_F10;
static BOOL native_keys_armed;

static int native_hook_vk(wchar_t key[32]) {
    if (!key[0]) return 0;
    if (!key[1] && ((key[0] >= L'a' && key[0] <= L'z') ||
        (key[0] >= L'A' && key[0] <= L'Z') || (key[0] >= L'0' && key[0] <= L'9'))) {
        if (key[0] >= L'a' && key[0] <= L'z') key[0] -= L'a' - L'A';
        return (int)key[0];
    }
    if ((key[0] == L'F' || key[0] == L'f') && key[1] >= L'1' && key[1] <= L'9') {
        wchar_t *end;
        const long n = wcstol(key + 1, &end, 10);
        if (!*end && n >= 1 && n <= 24) {
            key[0] = L'F';
            return VK_F1 + (int)n - 1;
        }
    }
    key[0] = 0;
    return 0;
}

static unsigned native_hook_key_edge(BOOL active, unsigned offered) {
    if (!active) { native_keys_armed = FALSE; return 0; }
    const BOOL attach = native_attach_vk && (GetAsyncKeyState(native_attach_vk) & 0x8000);
    const BOOL release = native_release_vk && (GetAsyncKeyState(native_release_vk) & 0x8000);
    if (!attach && !release) { native_keys_armed = TRUE; return 0; }
    const BOOL armed = native_keys_armed;
    native_keys_armed = FALSE;
    if (!armed || attach == release) return 0;
    if (attach && offered == NATIVE_HOOK_ATTACH) return NATIVE_HOOK_ATTACH;
    if (release && offered == NATIVE_HOOK_RELEASE) return NATIVE_HOOK_RELEASE;
    return 0;
}
static wchar_t tailgate_key[32] = L"Y", tailgate_controller[32] = L"R3";
static BOOL hydraulic_playing;
static wchar_t hydraulic_path[MAX_PATH];
static float hook_samples[4096][4];
static unsigned hook_count;
static unsigned candidate_hash;
static unsigned body_actions, previous_body_actions;
static ULONGLONG rpm_sample_time, last_panel_post;
static float rpm_floor;
static wchar_t profile_ini[MAX_PATH], profile_title[64], arm_instructions[128], idle_instructions[128];
static char profile_spawn[64], connect_action[64], cargo_action[64];
static float raise_rpm = 1300, hold_rpm = 800, lower_rpm = 700;

static void load_trailer_control_state(void) {
    const DWORD rva = GetPrivateProfileIntW(L"Vehicle", L"TrailerControlStateRva", 0, profile_ini);
    const HMODULE image = GetModuleHandleW(NULL);
    if (!image || !rva || rva % sizeof(uint64_t)) return;
    const uintptr_t address = (uintptr_t)image + rva;
    MEMORY_BASIC_INFORMATION region;
    if (!VirtualQuery((const void *)address, &region, sizeof(region)) || region.AllocationBase != image ||
        region.State != MEM_COMMIT || (region.Protect & (PAGE_GUARD | PAGE_NOACCESS)) ||
        region.RegionSize - (address - (uintptr_t)region.BaseAddress) < sizeof(uint64_t)) return;
    trailer_control_state = (const volatile uint64_t *)address;
}

static void load_profile(void) {
    wchar_t spawn[64];
    GetModuleFileNameW(NULL, profile_ini, _countof(profile_ini));
    wchar_t *slash = wcsrchr(profile_ini, L'\\');
    if (!slash) return;
    wcscpy_s(slash + 1, (size_t)(_countof(profile_ini)-(slash+1-profile_ini)), L"Hooklift PTO.ini");
    load_trailer_control_state();
    GetPrivateProfileStringW(L"Controls", L"AttachKey", L"F9",
                             native_attach_key, _countof(native_attach_key), profile_ini);
    GetPrivateProfileStringW(L"Controls", L"ReleaseKey", L"F10",
                             native_release_key, _countof(native_release_key), profile_ini);
    native_attach_vk = native_hook_vk(native_attach_key);
    native_release_vk = native_hook_vk(native_release_key);
    if (native_attach_vk == native_release_vk) {
        native_attach_vk = native_release_vk = 0;
        native_attach_key[0] = native_release_key[0] = 0;
    }
    trailer_cargo_controls = GetPrivateProfileIntW(L"Vehicle", L"TrailerCargoControls", 0, profile_ini) != 0;
    trailer_hook_controls = GetPrivateProfileIntW(L"Vehicle", L"TrailerHookControls", 0, profile_ini) != 0;
    trailer_steering_controls = GetPrivateProfileIntW(L"Vehicle", L"TrailerSteeringControls", 0, profile_ini) != 0;
    trailer_radial_controls = GetPrivateProfileIntW(L"Vehicle", L"TrailerRadialControls", 0, profile_ini) != 0;
    GetPrivateProfileStringW(L"Vehicle", L"SpawnId", L"hooklift-probe-truck", spawn, _countof(spawn), profile_ini);
    WideCharToMultiByte(CP_UTF8, 0, spawn, -1, profile_spawn, sizeof(profile_spawn), NULL, NULL);
    GetPrivateProfileStringW(L"Vehicle", L"Title", L"Hooklift PTO", profile_title, _countof(profile_title), profile_ini);
    GetPrivateProfileStringW(L"Controls", L"ArmInstructions", HOOKLIFT_ARM_CONTROLS,
                             arm_instructions, _countof(arm_instructions), profile_ini);
    if (!wcscmp(arm_instructions, L"Left stick: left loads, right lowers") ||
        !wcscmp(arm_instructions, L"Left stick: left to lower, right to load") ||
        !wcscmp(arm_instructions, L"Left stick left to lower, right to load"))
        wcscpy_s(arm_instructions, _countof(arm_instructions), HOOKLIFT_ARM_CONTROLS);
    GetPrivateProfileStringW(L"Controls", L"IdleInstructions", L"Equipment > PTO OFF returns the stick to steering",
                             idle_instructions, _countof(idle_instructions), profile_ini);
    wchar_t binding[64];
    GetPrivateProfileStringW(L"Controls", L"ConnectAction", L"low-loader-hitch-toggle",
                             binding, _countof(binding), profile_ini);
    WideCharToMultiByte(CP_UTF8, 0, binding, -1, connect_action, sizeof(connect_action), NULL, NULL);
    GetPrivateProfileStringW(L"Controls", L"CargoAction", L"low-loader-cargo-toggle",
                             binding, _countof(binding), profile_ini);
    WideCharToMultiByte(CP_UTF8, 0, binding, -1, cargo_action, sizeof(cargo_action), NULL, NULL);
    const unsigned raise = GetPrivateProfileIntW(L"Engine", L"RaiseRPM", 1300, profile_ini);
    const unsigned hold = GetPrivateProfileIntW(L"Engine", L"HoldRPM", 800, profile_ini);
    const unsigned lower = GetPrivateProfileIntW(L"Engine", L"LowerRPM", 700, profile_ini);
    if (raise >= 600 && raise <= 1800) raise_rpm = (float)raise;
    if (hold >= 600 && hold <= 1800) hold_rpm = (float)hold;
    if (lower >= 600 && lower <= 1800) lower_rpm = (float)lower;
    pto_panel_hooklift_controls(profile_title, arm_instructions, idle_instructions);
    wchar_t connect_label[64], release_label[64], cargo_label[64];
    GetPrivateProfileStringW(L"Controls", L"Connect", L"Connect body", connect_label, _countof(connect_label), profile_ini);
    GetPrivateProfileStringW(L"Controls", L"Release", L"Release body", release_label, _countof(release_label), profile_ini);
    GetPrivateProfileStringW(L"Controls", L"Cargo", L"Secure / release cargo", cargo_label, _countof(cargo_label), profile_ini);
    pto_panel_hooklift_actions(connect_label, release_label, cargo_label);
    wchar_t hooks_path[MAX_PATH];
    wcscpy_s(hooks_path, _countof(hooks_path), profile_ini);
    slash = wcsrchr(hooks_path, L'\\');
    if (slash) {
        wcscpy_s(slash+1, (size_t)(_countof(hooks_path)-(slash+1-hooks_path)), L"hooklift-hook-positions.bin");
        FILE *file = NULL;
        if (!_wfopen_s(&file, hooks_path, L"rb") && file) {
            unsigned count = 0;
            if (fread(&count, sizeof(count), 1, file) == 1 && count > 1 && count <= 4096 &&
                fread(hook_samples, sizeof(hook_samples[0]), count, file) == count) hook_count = count;
            fclose(file);
        }
    }
}

static BOOL profile_matches(const unsigned char *world) {
    if (!world) return FALSE;
    uint64_t active, count;
    memcpy(&active, world+WORLD_ACTIVE_MACHINE, 8);
    memcpy(&count, world+WORLD_FLEET_COUNT, 8);
    if (active >= count || count > 4096) return FALSE;
    const unsigned char *fleet;
    memcpy(&fleet, world+WORLD_FLEET_DATA, 8);
    if (!fleet) return FALSE;
    const unsigned char *machine = fleet + active*0x620;
    uint64_t length;
    const char *name;
    memcpy(&name, machine+8, 8);
    memcpy(&length, machine+16, 8);
    return machine[0x616] == 9 && profile_spawn[0] &&
           length == strlen(profile_spawn) && name && !memcmp(name, profile_spawn, (size_t)length);
}

static void hydraulic_audio(BOOL working) {
    if (working == hydraulic_playing) return;
    if (!working) {
        PlaySoundW(NULL, NULL, 0);
        hydraulic_playing = FALSE;
        return;
    }
    if (!hydraulic_path[0]) {
        if (!GetModuleFileNameW(NULL, hydraulic_path, _countof(hydraulic_path))) return;
        wchar_t *slash = wcsrchr(hydraulic_path, L'\\');
        if (!slash) return;
        wcscpy_s(slash + 1, (size_t)(_countof(hydraulic_path) - (slash + 1 - hydraulic_path)),
                  L"hooklift-hydraulic.wav");
    }
    hydraulic_playing = PlaySoundW(hydraulic_path, NULL,
                                   SND_FILENAME | SND_ASYNC | SND_LOOP | SND_NODEFAULT);
}

static uint64_t read_u64(const unsigned char *p) {
    uint64_t value;
    memcpy(&value, p, sizeof(value));
    return value;
}

static float read_float(const unsigned char *p) {
    float value;
    memcpy(&value, p, sizeof(value));
    return value;
}

static void read_binding(const char *line, const char *action, const char *binding_type,
                         wchar_t key[32], const wchar_t *fallback) {
    if (!*action) return;
    const size_t length = strlen(action);
    if (strncmp(line, action, length) || line[length] != ':') return;
    const char *binding = line + length + 1;
    binding += strspn(binding, " \t");
    wcscpy_s(key, 32, fallback);
    const size_t type_length = strlen(binding_type);
    if (strncmp(binding, binding_type, type_length)) return;
    binding += type_length;
    if (!strncmp(binding, "Key", 3)) binding += 3;
    const char *end = strchr(binding, ')');
    if (!end || end <= binding || end-binding >= 31) return;
    const int count = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, binding,
                                         (int)(end-binding), key, 31);
    if (count) key[count] = 0;
    if (!wcscmp(key, L"RightThumb")) wcscpy_s(key, 32, L"R3");
    if (!wcscmp(key, L"LeftThumb")) wcscpy_s(key, 32, L"L3");
}

static void read_controls(void) {
    wchar_t executable[MAX_PATH], profile_path[MAX_PATH], settings[MAX_PATH * 3];
    wchar_t appdata[MAX_PATH];
    char profile[64] = {0}, text[512];
    FILE *file = NULL;
    wcscpy_s(connect_key, _countof(connect_key), L"G");
    /* Steam's default tipper bindings also drive the native hook axis;
       honour an explicit remap or unbound action in the active save profile. */
    wcscpy_s(arm_lower_key, _countof(arm_lower_key), L"K");
    wcscpy_s(arm_load_key, _countof(arm_load_key), L"I");
    wcscpy_s(cargo_key, _countof(cargo_key), L"U");
    wcscpy_s(tailgate_key, _countof(tailgate_key), L"Y");
    wcscpy_s(tailgate_controller, _countof(tailgate_controller), L"R3");
    if (!GetModuleFileNameW(NULL, executable, _countof(executable))) return;
    wchar_t *slash = wcsrchr(executable, L'\\');
    if (!slash) return;
    *slash = 0;
    swprintf_s(profile_path, _countof(profile_path), L"%ls\\save-profile.txt", executable);
    if (_wfopen_s(&file, profile_path, L"rb") || !file) return;
    size_t length = fread(profile, 1, sizeof(profile)-1, file);
    fclose(file);
    while (length && (profile[length-1] == '\n' || profile[length-1] == '\r')) profile[--length] = 0;
    if (length != 20 || (strncmp(profile, "gws-map-", 8) && strncmp(profile, "gws-deck", 8)
                         && strncmp(profile, "gws-drg-", 8))
        || strspn(profile + 8, "-0123456789abcdef") != length - 8) return;
    if (!GetEnvironmentVariableW(L"APPDATA", appdata, _countof(appdata))) return;
    swprintf_s(settings, _countof(settings), L"%ls\\%hs\\%hs\\config\\settings.ron", appdata, profile, profile);
    if (_wfopen_s(&file, settings, L"rb") || !file) return;
    enum { DEFAULT_BINDINGS, KEYBOARD_BINDINGS, CONTROLLER_BINDINGS } bindings = DEFAULT_BINDINGS;
    while (fgets(text, sizeof(text), file)) {
        const char *line = text + strspn(text, " \t");
        if (bindings == DEFAULT_BINDINGS) {
            if (strstr(line, "{}")) continue;
            if (!strncmp(line, "keyboard_mouse:", 15)) bindings = KEYBOARD_BINDINGS;
            if (!strncmp(line, "xbox_controller:", 16)) bindings = CONTROLLER_BINDINGS;
            continue;
        }
        if (*line == '}') {
            bindings = DEFAULT_BINDINGS;
            continue;
        }
        if (!strncmp(line, "r#", 2)) line += 2;
        if (bindings == KEYBOARD_BINDINGS) {
            read_binding(line, "tipper-lower", "Key(", arm_lower_key, L"");
            read_binding(line, "tipper-raise", "Key(", arm_load_key, L"");
            read_binding(line, connect_action, "Key(", connect_key, L"Equipment");
            read_binding(line, cargo_action, "Key(", cargo_key, L"Equipment");
            read_binding(line, "low-loader-sideboards-toggle", "Key(", tailgate_key, L"");
        } else {
            read_binding(line, "low-loader-sideboards-toggle", "Button(", tailgate_controller, L"");
        }
    }
    fclose(file);
}

static BOOL indexed_body(const char *identity, uint64_t length, const char *prefix, size_t size) {
    if (!identity || length <= size || length > size + 20 || memcmp(identity, prefix, size)) return FALSE;
    for (uint64_t i = size; i < length; ++i) if (identity[i] < '0' || identity[i] > '9') return FALSE;
    return TRUE;
}

static const wchar_t *body_profile(const char *identity, uint64_t length, unsigned *capabilities) {
    static const char tipper[] = "runtime-man-hooklift-tipper-";
    static const char flatbed[] = "runtime-man-hooklift-flatbed-";
    static const char dropside[] = "runtime-man-hooklift-dropside-";
    static const char cage[] = "runtime-man-hooklift-cage-";
    static const char bolster[] = "runtime-man-hooklift-bolster-";
    if (indexed_body(identity, length, tipper, sizeof tipper - 1)) {
        *capabilities = PTO_BODY_TIP | PTO_BODY_TAILGATE;
        return L"runtime-low-loader-0";
    }
    if (indexed_body(identity, length, flatbed, sizeof flatbed - 1) ||
            indexed_body(identity, length, dropside, sizeof dropside - 1) ||
            indexed_body(identity, length, cage, sizeof cage - 1) ||
            indexed_body(identity, length, bolster, sizeof bolster - 1)) {
        *capabilities = PTO_BODY_SECURE;
        return L"runtime-low-loader-1";
    }
    static const char prefix[] = "runtime-low-loader-";
    if (!identity || length != sizeof prefix || memcmp(identity, prefix, sizeof prefix - 1))
        return NULL;
    const char suffix = identity[sizeof prefix - 1];
    if (suffix == '0') {
        *capabilities = PTO_BODY_TIP | PTO_BODY_TAILGATE;
        return L"runtime-low-loader-0";
    }
    if (suffix == '1' || (suffix >= 'A' && suffix <= 'Z')) {
        *capabilities = PTO_BODY_SECURE;
        return L"runtime-low-loader-1";
    }
    return NULL;
}

static void body_prompt(const unsigned char *world, unsigned travel, BOOL use_legacy_candidate) {
    candidate_hash = 0;
    body_actions = 0;
    wcscpy_s(prompt, _countof(prompt), use_legacy_candidate ? L"Align the hook with a body pickup bar"
            : L"Lower and line up the hook with a pickup bar");
    if (!world) return;
    const uint64_t active = read_u64(world + WORLD_ACTIVE_MACHINE), count = read_u64(world + WORLD_FLEET_COUNT);
    if (active >= count || count > 4096) return;
    const unsigned char *fleet = (const unsigned char *)(uintptr_t)read_u64(world + WORLD_FLEET_DATA);
    if (!fleet) return;
    const unsigned char *truck = fleet + active * 0x620;
    const unsigned char *bodies = (const unsigned char *)(uintptr_t)read_u64(world + WORLD_TRAILER_DATA);
    const uint64_t body_count = read_u64(world + WORLD_TRAILER_COUNT);
    if (!bodies || body_count > 4096) return;
    /* Mounted/grounded status is useful even without the optional legacy
       proximity samples. The checked native offer drives real action hints. */
    float hitch[3] = {0};
    if (use_legacy_candidate && hook_count >= 2) {
        const float phase = (float)travel / 1000.f;
        unsigned segment = 0;
        while (segment+2 < hook_count && hook_samples[segment+1][0] < phase) ++segment;
        const float fraction = (phase-hook_samples[segment][0]) /
            (hook_samples[segment+1][0]-hook_samples[segment][0]);
        float hook[3];
        for (unsigned axis=0; axis<3; ++axis)
            hook[axis] = hook_samples[segment][axis+1] +
                fraction*(hook_samples[segment+1][axis+1]-hook_samples[segment][axis+1]);
        const float heading = read_float(truck + 0x5a0), sine = sinf(heading), cosine = cosf(heading);
        hitch[0] = read_float(truck+0x594)+cosine*hook[0]+sine*hook[2];
        hitch[1] = read_float(truck+0x598)+hook[1];
        hitch[2] = read_float(truck+0x59c)-sine*hook[0]+cosine*hook[2];
    }
    float nearest = 4.f;
    wchar_t candidate[96] = {0};
    for (uint64_t i = 0; i < body_count; ++i) {
        const unsigned char *body = bodies + i * 0x238;
        const uint64_t name_length = read_u64(body + 0x50);
        const char *id = (const char *)(uintptr_t)read_u64(body + 0x48);
        unsigned supported = 0;
        const wchar_t *key = body_profile(id, name_length, &supported);
        if (!key) continue;
        wchar_t name[96];
        GetPrivateProfileStringW(L"Platforms", key, supported == PTO_BODY_SECURE ? L"Flatbed" : L"Tipper",
                                 name, _countof(name), profile_ini);
        if (read_u64(body) == 1 && read_u64(body + 8) == active) {
            candidate_hash = 0;
            const BOOL stowed = body[0x232] == 2 && body[0x230] == 0;
            const BOOL grounded = body[0x232] == 4 && body[0x230] == 0 &&
                                  read_float(body + 0x1e4) == 1.f;
            const unsigned configured = GetPrivateProfileIntW(L"BodyCapabilities", key, supported, profile_ini);
            body_actions = grounded ? PTO_BODY_RELEASE : stowed ? configured & supported : 0;
            if (grounded)
                swprintf_s(prompt, _countof(prompt), L"Release %ls using %ls", name, connect_key);
            else
                swprintf_s(prompt, _countof(prompt), stowed ? L"%ls connected" : L"%ls on the hook", name);
            return;
        }
        if (!use_legacy_candidate || hook_count < 2 || read_u64(body) || (body[0x232] != 0 && body[0x232] != 4) || body[0x230]) continue;
        const float x = read_float(body + 0x178), y = read_float(body + 0x17c);
        const float z = read_float(body + 0x180), w = read_float(body + 0x184);
        const float by = 1.755f, bz = 4.43f;
        const float px = read_float(body + 0x188) + 2*(x*y*by + x*z*bz + w*(y*bz-z*by));
        const float py = read_float(body + 0x18c) + by + 2*(y*z*bz - (x*x+z*z)*by - w*x*bz);
        const float pz = read_float(body + 0x190) + bz + 2*(y*z*by - (x*x+y*y)*bz + w*x*by);
        const float dx = px-hitch[0], dy = py-hitch[1], dz = pz-hitch[2];
        const float distance = dx*dx + dy*dy + dz*dz;
        if (distance <= nearest) {
            nearest = distance;
            wcscpy_s(candidate, _countof(candidate), name);
            unsigned hash = 2166136261u;
            for (uint64_t byte=0; byte<name_length; ++byte) hash = (hash ^ (unsigned char)id[byte]) * 16777619u;
            candidate_hash = hash;
        }
    }
    if (candidate[0]) {
        body_actions = PTO_BODY_CONNECT;
        swprintf_s(prompt, _countof(prompt), L"Connect %ls using %ls", candidate, connect_key);
    }
}

BOOL pto_hooklift_is_current(void) {
    const ULONGLONG deadline = (ULONGLONG)InterlockedCompareExchange64(&valid_until, 0, 0);
    return deadline != 0 && GetTickCount64() < deadline;
}

#ifndef GROUNDWORK_UNIFIED_PTO
BOOL pto_panel_attachment_is_current(void) {
    return pto_hooklift_is_current();
}

BOOL pto_panel_loading_is_current(void) {
    return FALSE;
}
#endif

static LRESULT CALLBACK read_panel_message(int code, WPARAM action, LPARAM message) {
    if (code >= 0 && action == PM_REMOVE) {
        MSG *event = (MSG *)message;
        if (event->message == PTO_PANEL_MESSAGE && event->hwnd == game_window) {
            const PtoReading reading = {
                .angle_tenths = (unsigned)(event->lParam & 1023),
                .direction = (int)((event->lParam >> 10) & 3) - 1,
                .pto = event->wParam == 2,
                .hooklift_actions = ((unsigned)event->lParam >> PANEL_BODY_ACTION_SHIFT) & PTO_BODY_ACTION_MASK,
                .control_target = (enum PtoControlTarget)(((unsigned)event->lParam >> PANEL_CONTROL_TARGET_SHIFT) & 3u),
                .tipper_pto = ((unsigned)event->lParam & PANEL_TIP_ONLY) != 0,
                .drawbar_pto = ((unsigned)event->lParam & PANEL_DRAWBAR_ONLY) != 0,
                .native_hook_controls = ((unsigned)event->lParam & PANEL_NATIVE_HOOK) != 0,
            };
            pto_panel_hooklift_prompt(prompt);
            pto_panel_update_hooklift(game_window, &reading,
                                      event->wParam == 2 && pto_gameplay_is_current() && pto_hooklift_is_current());
            event->message = WM_NULL;
        }
    }
    return CallNextHookEx(NULL, code, action, message);
}

__declspec(dllexport) void GroundworkHookliftPtoView(unsigned status, unsigned travel, int direction,
                                                  const unsigned char *world, volatile float *engine_floor) {
    const BOOL tip_only = (status & VIEW_TIP_ONLY) != 0;
    const BOOL drawbar_only = (status & VIEW_DRAWBAR_ONLY) != 0;
    const BOOL dedicated = tip_only || drawbar_only;
    const BOOL native_hook = (status & VIEW_NATIVE_HOOK) != 0;
    status &= ~(VIEW_TIP_ONLY | VIEW_DRAWBAR_ONLY | VIEW_NATIVE_HOOK);
    if (!status && !previous_status) {
        native_hook_key_edge(FALSE, 0);
        if (native_hook)
            *(volatile unsigned *)((volatile unsigned char *)engine_floor + NATIVE_HOOK_KEY_EDGE) = 0;
        return;
    }
    if (!profile_ini[0]) load_profile();
    const HWND foreground = GetForegroundWindow();
    DWORD process = 0;
    const DWORD thread = GetWindowThreadProcessId(foreground, &process);
    const BOOL was_current = pto_hooklift_is_current();
    if (!status || process != GetCurrentProcessId() || !pto_gameplay_is_current() ||
        !profile_matches(world)) status = 0;
    const ULONGLONG now = GetTickCount64();
    // The opted-in runtime publishes selection in byte 0, attachment in byte 4
    // and trailer travel in bytes 6 and 7. The truck retains its normal publisher.
    const uint64_t trailer_state = status && !dedicated && trailer_control_state ? *trailer_control_state : 0;
    const enum PtoControlTarget target = drawbar_only ? PTO_TRAILER
        : ((trailer_state >> 32) & 0xffu) != 1 ? PTO_TRUCK
        : (trailer_state & 0xffu) == 1 ? PTO_TRAILER : PTO_TRUCK_WITH_TRAILER;
    if (!dedicated && target == PTO_TRAILER) {
        travel = min((unsigned)(trailer_state >> 48), 1000u);
        direction = 0;
        if (previous_target == PTO_TRAILER) {
            if (travel != previous_travel) {
                direction = travel > previous_travel ? 1 : -1;
                last_trailer_movement = now;
            } else if (now - last_trailer_movement < PANEL_REFRESH_MS) {
                direction = previous_direction;
            }
        }
    } else {
        last_trailer_movement = 0;
    }
    const BOOL native_active = native_hook && status == 2 && !dedicated && target != PTO_TRAILER;
    // Native hooklift has its own hydraulic loop; do not add an engine RPM floor.
    if (status == 2 && !native_active) {
        const float dt = rpm_sample_time ? fminf((float)(now-rpm_sample_time) * .001f, .1f) : 0;
        rpm_sample_time = now;
        const float target_rpm = direction < 0 ? raise_rpm : direction > 0 ? lower_rpm : hold_rpm;
        rpm_floor = pto_rpm_step(rpm_floor, target_rpm, dt);
    } else {
        rpm_sample_time = 0;
        rpm_floor = 0;
    }
    *engine_floor = rpm_floor;
    if (status && (!connect_key[0] || (status == 2 && previous_status != 2))) {
        read_controls();
        wchar_t tailgate[64];
        swprintf_s(tailgate, _countof(tailgate), L"%ls%ls%ls", tailgate_key,
                   tailgate_key[0] && tailgate_controller[0] ? L" / " : L"", tailgate_controller);
        pto_panel_hooklift_keys(connect_key, cargo_key, tailgate);
        pto_panel_native_hook_keys(arm_lower_key, arm_load_key, native_attach_key, native_release_key);
    }
    if (dedicated) {
        candidate_hash = 0;
        body_actions = 0;
        prompt[0] = 0;
    } else if (status && target != PTO_TRAILER) body_prompt(world, travel, !native_hook);
    else {
        body_actions = status && trailer_cargo_controls && (travel == 0 || travel == 1000)
                       ? PTO_BODY_SECURE : 0;
        if (status && trailer_hook_controls && travel == 1000)
            body_actions |= PTO_BODY_CONNECT;
        candidate_hash = 0;
        prompt[0] = 0;
    }
    if (!dedicated && status && target == PTO_TRAILER && trailer_steering_controls)
        body_actions |= PTO_TRAILER_STEERING;
    if (!dedicated && status && target != PTO_TRAILER && (trailer_hook_controls || trailer_radial_controls))
        body_actions |= PTO_DRAWBAR_HITCH;
    if (!dedicated && status && trailer_radial_controls)
        body_actions |= PTO_DRAWBAR_RADIAL;
    *(volatile unsigned *)((volatile unsigned char *)engine_floor + 0x288) = status ? candidate_hash : 0;
    if (native_hook) {
        volatile unsigned char *bridge = (volatile unsigned char *)engine_floor;
        const unsigned radial = native_active ? *(volatile unsigned *)(bridge + NATIVE_HOOK_OFFER) : 0;
        const unsigned blocker = native_active ? *(volatile unsigned *)(bridge + NATIVE_HOOK_BLOCKER) : 0;
        *(volatile unsigned *)(bridge + NATIVE_HOOK_KEY_EDGE) = native_hook_key_edge(native_active, radial);
        body_actions &= ~(PTO_BODY_CONNECT | PTO_BODY_RELEASE);
        if (radial == NATIVE_HOOK_ATTACH) {
            body_actions |= PTO_BODY_CONNECT;
            wcscpy_s(prompt, _countof(prompt), L"Attach Body: hook aligned with pickup bar");
        } else if (radial == NATIVE_HOOK_RELEASE) {
            body_actions |= PTO_BODY_RELEASE;
            wcscpy_s(prompt, _countof(prompt), L"Body ready to release");
        } else if (blocker) {
            const wchar_t *hint = NULL;
            switch (blocker) {
            case 1: hint = L"Attach Body: set the parking brake"; break;
            case 2: hint = L"Hooklift: lower the arm fully"; break;
            case 3: hint = L"Hooklift: stop and release the arm control"; break;
            case 4: hint = L"Attach Body: back up to a free hooklift body"; break;
            case 5: hint = L"Attach Body: line up the hook and pickup bar"; break;
            case 6: hint = L"Hooklift: more than one body in range"; break;
            case 7: hint = L"Release Body: lower the body onto level ground"; break;
            }
            if (hint) wcscpy_s(prompt, _countof(prompt), hint);
        } else if (!wcsncmp(prompt, L"Connect ", 8) || !wcsncmp(prompt, L"Release ", 8)) {
            wcscpy_s(prompt, _countof(prompt), L"Position the hook or lower the body");
        }
    } else {
        native_hook_key_edge(FALSE, 0);
    }
    InterlockedExchange64(&valid_until, status ? (LONG64)(now + PANEL_SAMPLE_MS) : 0);
    hydraulic_audio(status == 2 && direction != 0 && travel > 0 && travel < 1000);
    if (status != 2 && previous_status != 2) {
        previous_status = status;
        return;
    }
    if (!window_hook) {
        if (status != 2) return;
        game_window = foreground;
        window_hook = SetWindowsHookExW(WH_GETMESSAGE, read_panel_message, NULL, thread);
        if (!window_hook) return;
    }
    const BOOL refresh = status == 2 && now - last_panel_post >= PANEL_REFRESH_MS;
    if (!refresh && (!status || was_current) && status == previous_status &&
        travel == previous_travel && direction == previous_direction &&
        body_actions == previous_body_actions && target == previous_target &&
        tip_only == previous_tip_only && drawbar_only == previous_drawbar_only &&
        native_active == previous_native_hook &&
        !wcscmp(prompt, previous_prompt)) return;
    wcscpy_s(previous_prompt, _countof(previous_prompt), prompt);
    previous_status = status;
    previous_travel = travel;
    previous_direction = direction;
    previous_body_actions = body_actions;
    previous_target = target;
    previous_tip_only = tip_only;
    previous_drawbar_only = drawbar_only;
    previous_native_hook = native_active;
    if (PostMessageW(game_window, PTO_PANEL_MESSAGE, status,
                     (LPARAM)((travel & 1023u) | ((unsigned)(direction + 1) << 10) |
                     (body_actions << PANEL_BODY_ACTION_SHIFT) | ((unsigned)target << PANEL_CONTROL_TARGET_SHIFT) |
                     (tip_only ? PANEL_TIP_ONLY : 0) | (drawbar_only ? PANEL_DRAWBAR_ONLY : 0) |
                     (native_active ? PANEL_NATIVE_HOOK : 0))))
        last_panel_post = now;
}
