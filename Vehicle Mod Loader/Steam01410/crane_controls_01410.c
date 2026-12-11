#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <xinput.h>

#include <math.h>
#include <stdint.h>
#include <string.h>

#include "../NativePTO/pto_rpm.h"
#include "crane_controls_01410.h"
#include "crane_input_01410.h"
#include "crane_mechanics_01410.h"

enum {
    ON_FOOT = 0x100c, FLEET = 0x2e50, FLEET_COUNT = 0x2e58,
    WORLD_FRAME = 0x3168, SELECTED = 0x3178, RECORD_BYTES = 0x620,
    RECORD_ID = 8, RECORD_ID_LENGTH = 0x10, RECORD_KIND = 0x616, DR64_KIND = 20,
    RECORD_ENGINE_RPM = 0x3b0, RECORD_SPEED = 0x5b4, RECORD_BRAKE = 0x607,
    ROPE_ATTACHED_TAG = 0x1208, ROPE_OWNER_PRESENT = 0x1228, ROPE_OWNER = 0x1230,
    ROPE_DEPLOYED = 0x1464, ROPE_OWNER_KIND = 0x1467,
    ACTION_LIFT_DEPLOY = 0x2d, ACTION_LIFT_ATTACH = 0x2e,
    OFFER_WORLD = 0x00, OFFER_SLOT = 0x08, OFFER_PRIMARY = 0x10, OFFER_STEERING = 0x11,
    MENU_POINTER = 0x18,
    REQUEST_SLOT = 0x30, REQUEST_ACTION = 0x38, RPM_DRIVER = 0x48, RPM_FLOOR = 0x50,
    OFFER_IDENTITY = 0xb8,
    OFFER_FRAME = 0xc0, REQUEST_IDENTITY = 0xd0, REQUEST_FRAME = 0xd8,
    OFFER_WHEEL = 0xf0, REQUEST_WHEEL = 0xf2,
    CRANE_CACHE_CAPACITY = 32
};

typedef struct {
    const unsigned char *record;
    uint64_t identity, index, frame;
} CraneDriver;

typedef struct {
    uint64_t identity, index, frame;
    uint64_t lift_frame;
    uint32_t applied_fields;
    float rpm_floor;
    uint8_t lift_armed, lift_pending;
    CraneRightStick right_stick;
    CraneMechanics mechanics;
    CranePose pose;
} CraneUnit;

typedef struct {
    uint64_t identity, index, frame;
    CraneAxes axes;
} CapturedInput;

static SRWLOCK controls_lock = SRWLOCK_INIT;
static CapturedInput captured;
static CraneUnit units[CRANE_CACHE_CAPACITY];
static uint64_t last_frame;
static CraneUnit *last_driver;
static const unsigned char *equipment_live;
static DWORD gamepad_slot = XUSER_MAX_COUNT;
static ULONGLONG gamepad_search_after;

static uint64_t read_qword(const void *address)
{
    uint64_t value;
    memcpy(&value, address, sizeof(value));
    return value;
}

static void write_qword(void *address, uint64_t value)
{
    memcpy(address, &value, sizeof(value));
}

static float read_float(const void *address)
{
    float value;
    memcpy(&value, address, sizeof(value));
    return value;
}

static int find_crane(const unsigned char *world, uint64_t index, CraneDriver *driver)
{
    static const char prefix[] = "runtime-spawn-";
    static const char suffix[] = "-liebherr-ltm1050";
    const size_t start = sizeof(prefix) - 1, tail = sizeof(suffix) - 1;
    if (index >= read_qword(world + FLEET_COUNT) || index > INT32_MAX)
        return 0;
    const unsigned char *fleet = (const unsigned char *)(uintptr_t)read_qword(world + FLEET);
    if (fleet == NULL)
        return 0;
    const unsigned char *record = fleet + RECORD_BYTES * index;
    if (record[RECORD_KIND] != DR64_KIND)
        return 0;
    const unsigned char *name = (const unsigned char *)(uintptr_t)read_qword(record + RECORD_ID);
    const uint64_t length = read_qword(record + RECORD_ID_LENGTH);
    if (name == NULL || length <= start + tail || length > start + tail + 20 ||
        memcmp(name, prefix, start) != 0 || memcmp(name + length - tail, suffix, tail) != 0)
        return 0;
    for (size_t i = start; i < length - tail; ++i) {
        if (name[i] < '0' || name[i] > '9')
            return 0;
    }

    uint32_t hash = 0x811c9d00u | DR64_KIND;
    for (size_t i = 0; i < length; ++i)
        hash = (hash ^ name[i]) * 0x01000193u;
    *driver = (CraneDriver){record, (UINT64_C(1) << 32) | hash, index,
                            read_qword(world + WORLD_FRAME)};
    return 1;
}

static int find_driver(const unsigned char *world, CraneDriver *driver)
{
    return world != NULL && world[ON_FOOT] == 0 &&
           find_crane(world, read_qword(world + SELECTED), driver);
}

static int find_record(const unsigned char *world, const void *record, CraneDriver *driver)
{
    if (world == NULL || record == NULL)
        return 0;
    const uintptr_t address = (uintptr_t)record;
    const uintptr_t fleet = (uintptr_t)read_qword(world + FLEET);
    if (fleet == 0 || address < fleet || (address - fleet) % RECORD_BYTES != 0)
        return 0;
    return find_crane(world, (address - fleet) / RECORD_BYTES, driver);
}

static void observe_world(const unsigned char *world)
{
    const uint64_t frame = read_qword(world + WORLD_FRAME);
    /* The game rotates world buffers. A nearby snapshot can be older than
       the simulation frame without representing a new session. */
    if (frame < last_frame && last_frame - frame > 8) {
        memset(units, 0, sizeof(units));
        memset(&captured, 0, sizeof(captured));
        last_driver = NULL;
        last_frame = frame;
    }
    if (frame > last_frame)
        last_frame = frame;
}

static CraneUnit *get_unit(const CraneDriver *driver, int allocate)
{
    CraneUnit *oldest = units;
    for (size_t i = 0; i < CRANE_CACHE_CAPACITY; ++i) {
        CraneUnit *unit = &units[i];
        if (unit->identity == driver->identity && unit->index == driver->index)
            return unit;
        if (unit->identity == 0 || unit->frame < oldest->frame)
            oldest = unit;
    }
    if (!allocate)
        return NULL;
    *oldest = (CraneUnit){.identity = driver->identity, .index = driver->index,
                          .frame = UINT64_MAX};
    oldest->mechanics.need_neutral = 1;
    crane_pose(&oldest->mechanics, &oldest->pose);
    return oldest;
}

static int focused(void)
{
    DWORD process = 0;
    const HWND window = GetForegroundWindow();
    if (window != NULL)
        GetWindowThreadProcessId(window, &process);
    return process == GetCurrentProcessId();
}

static int read_gamepad(XINPUT_STATE *state)
{
    if (gamepad_slot < XUSER_MAX_COUNT) {
        if (XInputGetState(gamepad_slot, state) == ERROR_SUCCESS)
            return 1;
        gamepad_slot = XUSER_MAX_COUNT;
    }
    const ULONGLONG now = GetTickCount64();
    if (now < gamepad_search_after)
        return 0;
    gamepad_search_after = now + 1000;
    for (DWORD slot = 0; slot < XUSER_MAX_COUNT; ++slot) {
        if (XInputGetState(slot, state) == ERROR_SUCCESS) {
            gamepad_slot = slot;
            return 1;
        }
    }
    return 0;
}

static int key_down(int key)
{
    return (GetAsyncKeyState(key) & 0x8000) != 0;
}

static int lift_gamepad_down(void)
{
    XINPUT_STATE pad;
    return read_gamepad(&pad) && (pad.Gamepad.wButtons & XINPUT_GAMEPAD_A) != 0;
}

static int owns_rope(const unsigned char *world, uint64_t index)
{
    return world[ROPE_DEPLOYED] == 1 && world[ROPE_OWNER_KIND] == DR64_KIND &&
           read_qword(world + ROPE_OWNER_PRESENT) == 1 && read_qword(world + ROPE_OWNER) == index;
}

/* 0x2d samples G/A. A new press deploys a stowed rope (1) or invokes the
   native hook/release path directly for that crane's deployed rope (2).
   0x2e only picks up the same press after automatic deployment. */
__declspec(dllexport) int GroundworkCraneLiftPressed(const void *world, uint32_t action)
{
    if (action != ACTION_LIFT_DEPLOY && action != ACTION_LIFT_ATTACH)
        return 0;

    CraneDriver driver;
    const int seated = find_driver(world, &driver);
    const int in_focus = seated && focused();
    AcquireSRWLockExclusive(&controls_lock);
    CraneUnit *unit = seated ? get_unit(&driver, 0) : NULL;
    const int dial_open = equipment_live != NULL && read_qword(equipment_live + MENU_POINTER) != 0;
    const int operating = unit != NULL && unit == last_driver &&
                          (unit->mechanics.mode == CRANE_BOOM || unit->mechanics.mode == CRANE_HOIST);
    if (!in_focus || dial_open || !operating) {
        if (last_driver != NULL)
            last_driver->lift_armed = last_driver->lift_pending = 0;
        ReleaseSRWLockExclusive(&controls_lock);
        return 0;
    }

    const unsigned char *bytes = world;
    const int own_rope = owns_rope(bytes, driver.index);
    if (unit->lift_frame != driver.frame) {
        unit->lift_pending = 0;
        unit->lift_frame = driver.frame;
    }
    if (action == ACTION_LIFT_ATTACH) {
        const int attach = unit->lift_pending && own_rope;
        unit->lift_pending = 0;
        ReleaseSRWLockExclusive(&controls_lock);
        return attach;
    }

    const int pad_pressed = lift_gamepad_down();
    const int modified = key_down(VK_CONTROL) || key_down(VK_MENU) ||
                         key_down(VK_LWIN) || key_down(VK_RWIN);
    const int down = key_down('G') || pad_pressed;
    int outcome = 0;
    if (!down) {
        unit->lift_armed = 1;
    } else if (unit->lift_armed) {
        unit->lift_armed = 0;
        if (modified && !pad_pressed) {
            unit->lift_pending = 0;
        } else if (own_rope) {
            unit->lift_pending = 0;
            outcome = 2;
        } else if (bytes[ROPE_DEPLOYED] == 0) {
            unit->lift_pending = 1;
            outcome = 1;
        }
    }
    ReleaseSRWLockExclusive(&controls_lock);
    return outcome;
}

__declspec(dllexport) int GroundworkCraneSuppressOrbit(const void *world)
{
    CraneDriver driver;
    if (!find_driver(world, &driver))
        return 0;
    AcquireSRWLockShared(&controls_lock);
    const CraneUnit *unit = get_unit(&driver, 0);
    const int suppress = unit != NULL && unit->mechanics.mode == CRANE_BOOM &&
                         (unit != last_driver || !unit->right_stick.camera_look);
    ReleaseSRWLockShared(&controls_lock);
    return suppress;
}

__declspec(dllexport) int GroundworkCraneRouteInput(const void *world, void *record,
                                                  const void *packet, const float *native_inputs)
{
    CraneDriver driver;
    if (!find_driver(world, &driver) || driver.record != record)
        return 0;

    const int in_focus = focused();
    AcquireSRWLockExclusive(&controls_lock);
    captured = (CapturedInput){0};
    CraneUnit *unit = get_unit(&driver, 0);
    const int dial_open = equipment_live != NULL && read_qword(equipment_live + MENU_POINTER) != 0;
    const int available = in_focus && !dial_open && native_inputs != NULL;
    const uint8_t mode = unit != NULL ? unit->mechanics.mode : CRANE_DRIVING;
    XINPUT_STATE pad = {0};
    const int has_pad = available && mode != CRANE_DRIVING && read_gamepad(&pad);
    if (mode == CRANE_BOOM && unit == last_driver) {
        crane_right_stick_step(&unit->right_stick, has_pad,
                               (pad.Gamepad.wButtons & XINPUT_GAMEPAD_RIGHT_THUMB) != 0,
                               pad.Gamepad.sThumbRX, pad.Gamepad.sThumbRY);
    }
    if (available) {
        /* The DR64 solver uses the same channel ordering as the MAN.
           The leading four floats carry driving axes; index 5 is tip. */
        const int right_hydraulics = mode != CRANE_BOOM ||
            (!unit->right_stick.camera_look && (!has_pad || !unit->right_stick.needs_neutral));
        CraneAxes axes = right_hydraulics
            ? crane_carrier_axes(packet, mode, native_inputs[3], native_inputs[5])
            : crane_keyboard_carrier_axes(packet);
        const int boom_keys = mode == CRANE_BOOM && !key_down(VK_CONTROL) && !key_down(VK_MENU) &&
                              !key_down(VK_LWIN) && !key_down(VK_RWIN);
        const int retract = boom_keys && key_down(VK_OEM_COMMA);
        const int extend = boom_keys && key_down(VK_OEM_PERIOD);
        const int pay_out = boom_keys && key_down('I');
        const int haul_in = boom_keys && key_down('K');
        axes = crane_boom_keyboard_axes(packet, axes, retract, extend, pay_out, haul_in);
        const CraneAxes keys = axes;
        if (has_pad) {
            axes = crane_gamepad_axes(axes, mode, pad.Gamepad.sThumbLX, pad.Gamepad.sThumbLY,
                                    pad.Gamepad.sThumbRX, pad.Gamepad.sThumbRY, right_hydraulics);
            if (retract || extend)
                axes.telescope = keys.telescope;
            if (pay_out || haul_in)
                axes.winch = keys.winch;
        }
        captured = (CapturedInput){driver.identity, driver.index, driver.frame, axes};
    }
    const int divert = unit != NULL && !unit->pose.allow_drive;
    if (divert && unit->mechanics.mode != CRANE_DRIVING)
        ((unsigned char *)record)[RECORD_BRAKE] = 1;
    ReleaseSRWLockExclusive(&controls_lock);
    return divert;
}

static uint8_t read_mode(unsigned char *equipment, const CraneDriver *driver)
{
    const uint8_t wheel = equipment[REQUEST_WHEEL];
    const uint8_t request = wheel != 0 ? wheel : equipment[REQUEST_ACTION];
    const uint64_t requested_frame = read_qword(equipment + REQUEST_FRAME);
    equipment[REQUEST_ACTION] = 0;
    equipment[REQUEST_WHEEL] = 0;
    if (request < CRANE_SELECT_DRIVE || request > CRANE_SELECT_HOIST ||
        read_qword(equipment + REQUEST_SLOT) != driver->index + 1 ||
        read_qword(equipment + REQUEST_IDENTITY) != driver->identity ||
        driver->frame - requested_frame > 4)
        return CRANE_KEEP_MODE;
    if (request != CRANE_SELECT_DRIVE && !(fabsf(read_float(driver->record + RECORD_SPEED)) <= .06f))
        return CRANE_KEEP_MODE;
    return request - CRANE_SELECT_DRIVE;
}

void crane_controls_tick(const void *world, void *state, CranePanelReadings *readings, float seconds)
{
    unsigned char *equipment = state;
    if (equipment == NULL)
        return;
    write_qword(equipment + OFFER_WORLD, 0);
    write_qword(equipment + RPM_DRIVER, 0);
    CraneDriver driver;
    AcquireSRWLockExclusive(&controls_lock);
    equipment_live = equipment;
    if (world != NULL)
        observe_world(world);
    if (!find_driver(world, &driver)) {
        last_driver = NULL;
        write_qword(equipment + MENU_POINTER, 0);
        equipment[REQUEST_ACTION] = 0;
        equipment[REQUEST_WHEEL] = 0;
        ReleaseSRWLockExclusive(&controls_lock);
        return;
    }

    CraneUnit *unit = get_unit(&driver, 1);
    if (unit != last_driver) {
        unit->mechanics.need_neutral = 1;
        unit->right_stick = (CraneRightStick){.needs_neutral = 1};
        unit->lift_armed = unit->lift_pending = 0;
    }
    last_driver = unit;
    const uint8_t requested_mode = read_mode(equipment, &driver);
    const int input_allowed = focused() && read_qword(equipment + MENU_POINTER) == 0;
    if (!input_allowed) {
        if (unit->mechanics.mode == CRANE_BOOM)
            crane_right_stick_step(&unit->right_stick, 0, 0, 0, 0);
        unit->lift_armed = unit->lift_pending = 0;
    }
    if (unit->frame != driver.frame || requested_mode != CRANE_KEEP_MODE) {
        const int fresh = captured.identity == driver.identity && captured.index == driver.index &&
                          driver.frame - captured.frame <= 2 && input_allowed;
        const CraneCommands commands = {
            .seconds = unit->frame == driver.frame ? 0 : seconds,
            .horizontal = fresh ? captured.axes.horizontal : 0,
            .vertical = fresh ? captured.axes.vertical : 0,
            .requested_mode = requested_mode,
            .outriggers = CRANE_ALL_OUTRIGGERS,
            .enabled = (uint8_t)fresh,
            .telescope = fresh ? captured.axes.telescope : 0,
            .winch = fresh ? captured.axes.winch : 0,
        };
        const uint8_t old_mode = unit->mechanics.mode;
        crane_step(&unit->mechanics, &commands);
        if (old_mode != unit->mechanics.mode) {
            unit->right_stick = (CraneRightStick){.needs_neutral = 1};
            unit->lift_armed = unit->lift_pending = 0;
        }
        if (unit->mechanics.mode != CRANE_DRIVING && fresh) {
            const float primary = fmaxf(fabsf(commands.horizontal), fabsf(commands.vertical));
            const float secondary = fmaxf(fabsf(commands.telescope), fabsf(commands.winch));
            const float magnitude = fmaxf(primary, secondary);
            const int moving = !unit->mechanics.need_neutral && magnitude >= .05f;
            const float target = moving ? 800.0f + 500.0f * magnitude : 800.0f;
            const float dt = isfinite(commands.seconds) ? fminf(fmaxf(commands.seconds, 0), .1f) : 0;
            if (unit->rpm_floor == 0.0f) {
                const float native_rpm = read_float(driver.record + RECORD_ENGINE_RPM);
                unit->rpm_floor = native_rpm >= 400.0f && native_rpm <= 1800.0f ? native_rpm : 800.0f;
            }
            unit->rpm_floor = pto_rpm_step(unit->rpm_floor, target, dt);
        } else {
            unit->rpm_floor = 0.0f;
        }
        crane_pose(&unit->mechanics, &unit->pose);
        unit->frame = driver.frame;
    }

    /* The native action dispatcher can skip neutral input packets entirely. */
    if (input_allowed && (unit->mechanics.mode == CRANE_BOOM || unit->mechanics.mode == CRANE_HOIST) &&
        !key_down('G') && !lift_gamepad_down())
        unit->lift_armed = 1;

    uint8_t offers[3];
    crane_input_offers(unit->mechanics.mode, offers);
    equipment[OFFER_PRIMARY] = offers[0];
    equipment[OFFER_STEERING] = offers[1];
    equipment[OFFER_WHEEL] = offers[2];
    write_qword(equipment + OFFER_SLOT, driver.index + 1);
    write_qword(equipment + OFFER_FRAME, driver.frame);
    write_qword(equipment + OFFER_IDENTITY, driver.identity);
    memcpy(equipment + RPM_FLOOR, &unit->rpm_floor, sizeof(unit->rpm_floor));
    MemoryBarrier();
    write_qword(equipment + OFFER_WORLD, (uintptr_t)world);
    if (unit->mechanics.mode != CRANE_DRIVING && unit->rpm_floor > 0)
        write_qword(equipment + RPM_DRIVER, (uintptr_t)driver.record);

    if (readings != NULL) {
        readings->world_frame = driver.frame;
        readings->vehicle_slot = (uint32_t)driver.index;
        readings->mode = unit->mechanics.mode + CRANE_PANEL_DRIVE;
        readings->valid_fields = CRANE_PANEL_MODE | unit->applied_fields;
        if (unit->mechanics.mode == CRANE_BOOM && unit->right_stick.camera_look)
            readings->valid_fields |= CRANE_PANEL_RIGHT_STICK_CAMERA;
        const unsigned char *bytes = world;
        if (owns_rope(bytes, driver.index)) {
            uint32_t attached;
            memcpy(&attached, bytes + ROPE_ATTACHED_TAG, sizeof(attached));
            readings->valid_fields |= CRANE_PANEL_ROPE_DEPLOYED;
            if (attached == 1)
                readings->valid_fields |= CRANE_PANEL_LOAD_ATTACHED;
        }
        readings->boom_angle_deg = unit->mechanics.luff_rad * 57.2957795131f;
        readings->boom_length_m = unit->pose.boom_length_m;
        readings->working_radius_m = unit->pose.working_radius_m;
    }
    ReleaseSRWLockExclusive(&controls_lock);
}

__declspec(dllexport) float GroundworkCraneReadLuff(const void *world, const void *record)
{
    CraneDriver driver;
    if (!find_record(world, record, &driver))
        return -1.0f;
    AcquireSRWLockExclusive(&controls_lock);
    observe_world(world);
    CraneUnit *unit = get_unit(&driver, 0);
    const float angle = unit == NULL ? 0.0f : unit->mechanics.luff_rad;
    if (unit != NULL)
        unit->applied_fields |= CRANE_PANEL_BOOM_ANGLE;
    ReleaseSRWLockExclusive(&controls_lock);
    return angle;
}

__declspec(dllexport) int GroundworkCraneReadPose(const void *world, const void *record,
                                                CranePose *pose)
{
    CraneDriver driver;
    if (pose == NULL || !find_record(world, record, &driver))
        return 0;
    AcquireSRWLockExclusive(&controls_lock);
    observe_world(world);
    CraneUnit *unit = get_unit(&driver, 0);
    if (unit != NULL) {
        *pose = unit->pose;
        unit->applied_fields |= CRANE_PANEL_BOOM_ANGLE | CRANE_PANEL_BOOM_LENGTH | CRANE_PANEL_RADIUS;
    }
    ReleaseSRWLockExclusive(&controls_lock);
    return unit != NULL;
}
