#ifndef TIPPER_PTO_PANEL_H
#define TIPPER_PTO_PANEL_H

#include <windows.h>

enum PtoPayloadUnit { PTO_PAYLOAD_UNAVAILABLE, PTO_PAYLOAD_KG, PTO_PAYLOAD_CUBIC_METRES };
enum PtoBodyAction {
    PTO_BODY_TIP = 1u, PTO_BODY_TAILGATE = 2u, PTO_BODY_SECURE = 4u,
    PTO_BODY_CONNECT = 8u, PTO_BODY_RELEASE = 16u
};

typedef struct {
    unsigned angle_tenths, air_tenths, oil_bar, oil_celsius;
    int direction;
    BOOL pto;
    enum PtoPayloadUnit payload_unit;
    float payload;
    BOOL cargo_only;
    unsigned hooklift_actions;
} PtoReading;

enum PtoCorner { TOP_LEFT, TOP_RIGHT, BOTTOM_LEFT, BOTTOM_RIGHT };
typedef struct {
    enum PtoCorner corner;
    int scale, offset_x, offset_y;
    BOOL compact;
} PtoPanelSettings;
enum PtoAction { TOGGLE_PTO, START_RAISE, SELECT_HOLD, START_LOWER, TOGGLE_PANEL, ACTION_COUNT };
typedef struct { wchar_t key[ACTION_COUNT][24]; } PtoBindings;

BOOL pto_panel_attachment_is_current(void);
BOOL pto_panel_loading_is_current(void);
#ifdef GROUNDWORK_UNIFIED_PTO
BOOL pto_hooklift_is_current(void);
BOOL pto_gameplay_is_current(void);
#else
static inline BOOL pto_gameplay_is_current(void) { return TRUE; }
#endif

void pto_panel_update(HWND owner, const PtoReading *reading, BOOL visible,
                      const PtoPanelSettings *settings, const PtoBindings *bindings);
void pto_panel_update_hooklift(HWND owner, const PtoReading *reading, BOOL visible);
void pto_panel_hooklift_prompt(const wchar_t *prompt);
void pto_panel_hooklift_controls(const wchar_t *title, const wchar_t *arm, const wchar_t *idle);
void pto_panel_hooklift_keys(const wchar_t *connect, const wchar_t *cargo);
void pto_panel_hooklift_actions(const wchar_t *connect, const wchar_t *release, const wchar_t *cargo);

#endif
