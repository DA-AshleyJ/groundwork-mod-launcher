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

enum { PTO_PANEL_MESSAGE = WM_APP + 0x2d1, PANEL_SAMPLE_MS = 350, PANEL_REFRESH_MS = 150 };

static HHOOK window_hook;
static HWND game_window;
static volatile LONG64 valid_until;
static unsigned previous_status, previous_travel;
static int previous_direction;
static wchar_t prompt[160], previous_prompt[160], connect_key[32];
static wchar_t cargo_key[32] = L"U";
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

static void load_profile(void) {
    wchar_t spawn[64];
    GetModuleFileNameW(NULL, profile_ini, _countof(profile_ini));
    wchar_t *slash = wcsrchr(profile_ini, L'\\');
    if (!slash) return;
    wcscpy_s(slash + 1, (size_t)(_countof(profile_ini)-(slash+1-profile_ini)), L"Hooklift PTO.ini");
    GetPrivateProfileStringW(L"Vehicle", L"SpawnId", L"hooklift-probe-truck", spawn, _countof(spawn), profile_ini);
    WideCharToMultiByte(CP_UTF8, 0, spawn, -1, profile_spawn, sizeof(profile_spawn), NULL, NULL);
    GetPrivateProfileStringW(L"Vehicle", L"Title", L"Hooklift PTO", profile_title, _countof(profile_title), profile_ini);
    GetPrivateProfileStringW(L"Controls", L"ArmInstructions", L"Left stick left to lower, right to load", arm_instructions, _countof(arm_instructions), profile_ini);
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
    memcpy(&active, world+0x3170, 8);
    memcpy(&count, world+0x2e50, 8);
    if (active >= count || count > 4096) return FALSE;
    const unsigned char *fleet;
    memcpy(&fleet, world+0x2e48, 8);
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

static void read_key(const char *line, const char *action, wchar_t key[32], const wchar_t *fallback) {
    if (!*action) return;
    const size_t length = strlen(action);
    if (strncmp(line, action, length) || line[length] != ':') return;
    const char *binding = line + length + 1;
    binding += strspn(binding, " \t");
    wcscpy_s(key, 32, fallback);
    if (strncmp(binding, "Key(", 4)) return;
    binding += 4;
    if (!strncmp(binding, "Key", 3)) binding += 3;
    const char *end = strchr(binding, ')');
    if (!end || end <= binding || end-binding >= 31) return;
    const int count = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, binding,
                                         (int)(end-binding), key, 31);
    if (count) key[count] = 0;
}

static void read_controls(void) {
    wchar_t executable[MAX_PATH], profile_path[MAX_PATH], settings[MAX_PATH * 3];
    wchar_t appdata[MAX_PATH];
    char profile[64] = {0}, text[512];
    FILE *file = NULL;
    wcscpy_s(connect_key, _countof(connect_key), L"G");
    wcscpy_s(cargo_key, _countof(cargo_key), L"U");
    if (!GetModuleFileNameW(NULL, executable, _countof(executable))) return;
    wchar_t *slash = wcsrchr(executable, L'\\');
    if (!slash) return;
    *slash = 0;
    swprintf_s(profile_path, _countof(profile_path), L"%ls\\save-profile.txt", executable);
    if (_wfopen_s(&file, profile_path, L"rb") || !file) return;
    size_t length = fread(profile, 1, sizeof(profile)-1, file);
    fclose(file);
    while (length && (profile[length-1] == '\n' || profile[length-1] == '\r')) profile[--length] = 0;
    if (length != 20 || (strncmp(profile, "gws-map-", 8) && strncmp(profile, "gws-deck", 8))
        || strspn(profile + 8, "-0123456789abcdef") != length - 8) return;
    if (!GetEnvironmentVariableW(L"APPDATA", appdata, _countof(appdata))) return;
    swprintf_s(settings, _countof(settings), L"%ls\\%hs\\%hs\\config\\settings.ron", appdata, profile, profile);
    if (_wfopen_s(&file, settings, L"rb") || !file) return;
    BOOL keyboard = FALSE;
    while (fgets(text, sizeof(text), file)) {
        const char *line = text + strspn(text, " \t");
        if (!keyboard) {
            if (!strncmp(line, "keyboard_mouse:", 15)) keyboard = TRUE;
            continue;
        }
        if (*line == '}') break;
        if (!strncmp(line, "r#", 2)) line += 2;
        read_key(line, connect_action, connect_key, L"Equipment");
        read_key(line, cargo_action, cargo_key, L"Equipment");
    }
    fclose(file);
}

static const wchar_t *body_profile(const char *identity, uint64_t length, unsigned *capabilities) {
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

static void body_prompt(const unsigned char *world, unsigned travel) {
    candidate_hash = 0;
    body_actions = 0;
    wcscpy_s(prompt, _countof(prompt), L"Align the hook with a body pickup bar");
    if (!world) return;
    const uint64_t active = read_u64(world + 0x3170), count = read_u64(world + 0x2e50);
    if (active >= count || count > 4096) return;
    const unsigned char *fleet = (const unsigned char *)(uintptr_t)read_u64(world + 0x2e48);
    if (!fleet) return;
    const unsigned char *truck = fleet + active * 0x620;
    const unsigned char *bodies = (const unsigned char *)(uintptr_t)read_u64(world + 0x29f0);
    const uint64_t body_count = read_u64(world + 0x29f8);
    if (!bodies || body_count > 4096) return;
    if (hook_count < 2) return;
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
    float hitch[3] = {read_float(truck+0x594)+cosine*hook[0]+sine*hook[2],
                      read_float(truck+0x598)+hook[1],
                      read_float(truck+0x59c)-sine*hook[0]+cosine*hook[2]};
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
        if (read_u64(body) || (body[0x232] != 0 && body[0x232] != 4) || body[0x230]) continue;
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
                .hooklift_actions = (unsigned)(event->lParam >> 12),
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
    if (!profile_ini[0]) load_profile();
    const HWND foreground = GetForegroundWindow();
    DWORD process = 0;
    const DWORD thread = GetWindowThreadProcessId(foreground, &process);
    const BOOL was_current = pto_hooklift_is_current();
    if (!status || process != GetCurrentProcessId() || !pto_gameplay_is_current() ||
        !profile_matches(world)) status = 0;
    const ULONGLONG now = GetTickCount64();
    if (status == 2) {
        const float dt = rpm_sample_time ? fminf((float)(now-rpm_sample_time) * .001f, .1f) : 0;
        rpm_sample_time = now;
        const float target = direction < 0 ? raise_rpm : direction > 0 ? lower_rpm : hold_rpm;
        rpm_floor = pto_rpm_step(rpm_floor, target, dt);
    } else {
        rpm_sample_time = 0;
        rpm_floor = 0;
    }
    *engine_floor = rpm_floor;
    if (status && (!connect_key[0] || (status == 2 && previous_status != 2))) {
        read_controls();
        pto_panel_hooklift_keys(connect_key, cargo_key);
    }
    if (status) body_prompt(world, travel);
    else body_actions = 0;
    *(volatile unsigned *)((volatile unsigned char *)engine_floor + 0x288) = status ? candidate_hash : 0;
    InterlockedExchange64(&valid_until, status ? (LONG64)(now + PANEL_SAMPLE_MS) : 0);
    hydraulic_audio(status == 2 && direction != 0 && travel > 0 && travel < 1000);
    if (!window_hook) {
        if (status != 2) return;
        game_window = foreground;
        window_hook = SetWindowsHookExW(WH_GETMESSAGE, read_panel_message, NULL, thread);
        if (!window_hook) return;
    }
    const BOOL refresh = status == 2 && now - last_panel_post >= PANEL_REFRESH_MS;
    if (!refresh && (!status || was_current) && status == previous_status &&
        travel == previous_travel && direction == previous_direction &&
        body_actions == previous_body_actions &&
        !wcscmp(prompt, previous_prompt)) return;
    wcscpy_s(previous_prompt, _countof(previous_prompt), prompt);
    previous_status = status;
    previous_travel = travel;
    previous_direction = direction;
    previous_body_actions = body_actions;
    if (PostMessageW(game_window, PTO_PANEL_MESSAGE, status,
                     (LPARAM)((travel & 1023u) | ((unsigned)(direction + 1) << 10) | (body_actions << 12))))
        last_panel_post = now;
}
