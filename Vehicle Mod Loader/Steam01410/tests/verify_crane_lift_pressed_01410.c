#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <xinput.h>

#include <assert.h>

static int foreground = 1, key_g, key_home, modifier;
static WORD buttons;

static HWND WINAPI mock_foreground(void)
{
    return foreground ? (HWND)(uintptr_t)1 : NULL;
}

static DWORD WINAPI mock_window_process(HWND window, DWORD *process)
{
    (void)window;
    *process = GetCurrentProcessId();
    return 1;
}

static SHORT WINAPI mock_keys(int key)
{
    const int down = (key == 'G' && key_g) || (key == VK_HOME && key_home) ||
                     (key == VK_CONTROL && modifier);
    return down ? -32768 : 0;
}

static DWORD WINAPI mock_gamepad(DWORD slot, XINPUT_STATE *state)
{
    if (slot != 0)
        return ERROR_DEVICE_NOT_CONNECTED;
    *state = (XINPUT_STATE){0};
    state->Gamepad.wButtons = buttons;
    return ERROR_SUCCESS;
}

#define GetForegroundWindow mock_foreground
#define GetWindowThreadProcessId mock_window_process
#define GetAsyncKeyState mock_keys
#define XInputGetState mock_gamepad
#include "../crane_controls_01410.c"

static unsigned char world[0x4000], fleet[2 * RECORD_BYTES], equipment[0x130];
static const char crane_name[] = "runtime-spawn-17-liebherr-ltm1050";
static const char stock_name[] = "runtime-spawn-22-dr64";

static void tick(void)
{
    write_qword(world + WORLD_FRAME, read_qword(world + WORLD_FRAME) + 1);
    crane_controls_tick(world, equipment, NULL, .016f);
}

static int trigger(void)
{
    return GroundworkCraneLiftPressed(world, ACTION_LIFT_DEPLOY);
}

static int after_deploy(void)
{
    return GroundworkCraneLiftPressed(world, ACTION_LIFT_ATTACH);
}

static void select_mode(uint8_t request)
{
    write_qword(equipment + REQUEST_SLOT, read_qword(equipment + OFFER_SLOT));
    write_qword(equipment + REQUEST_IDENTITY, read_qword(equipment + OFFER_IDENTITY));
    write_qword(equipment + REQUEST_FRAME, read_qword(equipment + OFFER_FRAME));
    equipment[REQUEST_ACTION] = request;
    tick();
}

static void deploy_own_rope(void)
{
    world[ROPE_DEPLOYED] = 1;
    world[ROPE_OWNER_KIND] = DR64_KIND;
    write_qword(world + ROPE_OWNER_PRESENT, 1);
    write_qword(world + ROPE_OWNER, 0);
}

int main(void)
{
    write_qword(world + FLEET, (uintptr_t)fleet);
    write_qword(world + FLEET_COUNT, 2);
    write_qword(fleet + RECORD_ID, (uintptr_t)crane_name);
    write_qword(fleet + RECORD_ID_LENGTH, sizeof(crane_name) - 1);
    fleet[RECORD_KIND] = DR64_KIND;
    write_qword(fleet + RECORD_BYTES + RECORD_ID, (uintptr_t)stock_name);
    write_qword(fleet + RECORD_BYTES + RECORD_ID_LENGTH, sizeof(stock_name) - 1);
    fleet[RECORD_BYTES + RECORD_KIND] = DR64_KIND;
    tick();
    assert(trigger() == 0);
    key_g = 1;
    assert(trigger() == 0);
    select_mode(CRANE_SELECT_BOOM);
    assert(trigger() == 0); /* Holding G during mode entry must not deploy. */

    key_g = 0;
    key_home = 1;
    buttons = XINPUT_GAMEPAD_DPAD_LEFT;
    assert(trigger() == 0); /* The former deploy controls have no action. */
    foreground = 0;
    tick();
    foreground = 1;
    tick(); /* Native input may omit neutral packets after focus returns. */
    key_g = 1;
    assert(trigger() == 1 && trigger() == 0);
    deploy_own_rope();
    assert(after_deploy() == 1 && after_deploy() == 0);
    assert(trigger() == 0); /* G is still held. */
    key_g = 0;
    tick();
    buttons = XINPUT_GAMEPAD_A;
    assert(trigger() == 2 && trigger() == 0 && after_deploy() == 0);

    buttons = 0;
    assert(trigger() == 0);
    write_qword(world + ROPE_OWNER, 1);
    buttons = XINPUT_GAMEPAD_A;
    assert(trigger() == 0);
    deploy_own_rope();
    assert(trigger() == 0); /* No attach when a held button becomes eligible. */

    buttons = 0;
    assert(trigger() == 0);
    foreground = 0;
    tick();
    buttons = XINPUT_GAMEPAD_A;
    foreground = 1;
    assert(trigger() == 0);
    buttons = 0;
    assert(trigger() == 0);
    write_qword(equipment + MENU_POINTER, 1);
    tick();
    key_g = 1;
    assert(trigger() == 0);
    write_qword(equipment + MENU_POINTER, 0);
    assert(trigger() == 0);

    key_g = 0;
    assert(trigger() == 0);
    modifier = 1;
    key_g = 1;
    assert(trigger() == 0);
    modifier = 0;
    assert(trigger() == 0); /* Releasing Ctrl with G held is no press edge. */

    key_g = 0;
    assert(trigger() == 0);
    world[ROPE_DEPLOYED] = 0;
    buttons = XINPUT_GAMEPAD_A;
    assert(trigger() == 1);
    tick();
    deploy_own_rope();
    assert(after_deploy() == 0); /* Same-frame pending cannot survive a tick. */

    write_qword(world + SELECTED, 1);
    tick();
    assert(trigger() == 0 && after_deploy() == 0);
    write_qword(world + SELECTED, 0);
    tick();
    assert(trigger() == 0);
    select_mode(CRANE_SELECT_HOIST);
    assert(trigger() == 0);
    buttons = 0;
    assert(trigger() == 0);
    key_g = 1;
    assert(trigger() == 2); /* Hoist uses the same operation control. */
    assert(GroundworkCraneLiftPressed(world, 0x1234) == 0);
    return 0;
}
