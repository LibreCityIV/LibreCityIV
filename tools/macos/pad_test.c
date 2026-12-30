/* Exercise Mac Visual startup, lazy pad access and hotplug with no device. */
#define SDL_Init mock_init
#define SDL_InitSubSystem mock_subsystem
#define SDL_NumJoysticks mock_count
#define SDL_IsGameController mock_probe
#define SDL_GameControllerOpen mock_open
#define SDL_GameControllerRumble mock_rumble
#include "../../runtime/input/sdl_rp6_input.c"
#include <assert.h>

static Uint32 requested;
static int enumerated, opened;

int gta4_rumble_push(uint16_t lo, uint16_t hi, uint32_t ms) {
    (void)lo; (void)hi; (void)ms;
    return 1;
}

int mock_init(Uint32 flags) { requested = flags; return 0; }
int mock_subsystem(Uint32 flags) { (void)flags; abort(); }
int mock_count(void) { ++enumerated; return 1; }
SDL_bool mock_probe(int index) { (void)index; return SDL_TRUE; }
SDL_GameController *mock_open(int index) { (void)index; ++opened; return NULL; }
int mock_rumble(SDL_GameController *pad, Uint16 lo, Uint16 hi, Uint32 ms) {
    (void)pad; (void)lo; (void)hi; (void)ms;
    abort();
}

static void check(const char *mode, int physical) {
    if (mode) assert(!setenv("GTA4_MAC_NO_PAD", mode, 1));
    else assert(!unsetenv("GTA4_MAC_NO_PAD"));
    enumerated = opened = 0;
    gta4_mac_init_main_thread_sdl(1);
    assert(!!(requested & SDL_INIT_GAMECONTROLLER) == physical);
    assert(enumerated == physical && opened == physical);
    ensure_sdl_pads_thread0_cb(NULL);
    SDL_Event event = {.type = SDL_CONTROLLERDEVICEADDED};
    handle_sdl_event_thread0(&event);
    assert(opened == physical * 2);
    assert(!gta4_sdl_get_gamepad_count());
    gta4_input_inject_pad_axis(0, 0, 1.0f);
    gta4_input_inject_pad_button(0, 0, 1);
    assert(gta4_sdl_get_gamepad_count() == 1 && gta4_sdl_is_gamepad_connected(0));
    gta4_xinput_state_t state;
    assert(gta4_sdl_get_xinput_state(0, &state));
    assert(state.thumb_lx == 32767 && state.buttons == GTA4_XINPUT_A);
    gta4_sdl_set_gamepad_rumble(0, 100, 100, 100);
    gta4_input_set_pad_connected(0, 0);
    gta4_input_clear_injected();
}

int main(void) {
    check(NULL, 1);
    check("0", 1);
    check("1", 0);
    check("10", 1);
    return 0;
}
