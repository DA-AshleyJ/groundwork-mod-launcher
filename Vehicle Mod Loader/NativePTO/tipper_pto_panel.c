#define WIN32_LEAN_AND_MEAN
#include "tipper_pto_panel.h"
#include "tipper_capacity.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <wchar.h>

enum { WIDTH = 356, HEIGHT = 197, GAUGE_HEIGHT = 56, PAYLOAD_HEIGHT = 38,
       LOADING_WIDTH = 294, LOADING_HEIGHT = 83, HOOKLIFT_ROWS_TOP = 119, HOOKLIFT_LINE_HEIGHT = 20 };

static wchar_t hooklift_prompt[160];
static wchar_t hooklift_title[64] = L"Hooklift PTO";
static wchar_t hooklift_arm[128] = HOOKLIFT_ARM_CONTROLS;
static wchar_t hooklift_idle[128] = L"Equipment: PTO ON to control the arm";
static wchar_t hooklift_connect_key[32] = L"G", hooklift_cargo_key[32] = L"U";
static wchar_t hooklift_tailgate_key[64] = L"Y / R3";
static wchar_t hooklift_drawbar_keys[64] = L"G / Equipment";
static wchar_t hooklift_connect_label[64] = L"Connect body";
static wchar_t hooklift_release_label[64] = L"Release body";
static wchar_t hooklift_cargo_label[64] = L"Secure / release cargo";

void pto_panel_hooklift_actions(const wchar_t *connect, const wchar_t *release, const wchar_t *cargo) {
    wcscpy_s(hooklift_connect_label, _countof(hooklift_connect_label), connect);
    wcscpy_s(hooklift_release_label, _countof(hooklift_release_label), release);
    wcscpy_s(hooklift_cargo_label, _countof(hooklift_cargo_label), cargo);
}

void pto_panel_hooklift_keys(const wchar_t *connect, const wchar_t *cargo, const wchar_t *tailgate) {
    wcscpy_s(hooklift_connect_key, _countof(hooklift_connect_key), connect);
    wcscpy_s(hooklift_cargo_key, _countof(hooklift_cargo_key), cargo);
    wcscpy_s(hooklift_tailgate_key, _countof(hooklift_tailgate_key), tailgate);
    swprintf_s(hooklift_drawbar_keys, _countof(hooklift_drawbar_keys), L"%ls%ls",
               connect, wcscmp(connect, L"Equipment") ? L" / Equipment" : L"");
}

void pto_panel_hooklift_controls(const wchar_t *title, const wchar_t *arm, const wchar_t *idle) {
    wcscpy_s(hooklift_title, _countof(hooklift_title), title);
    wcscpy_s(hooklift_arm, _countof(hooklift_arm), arm);
    wcscpy_s(hooklift_idle, _countof(hooklift_idle), idle);
}

void pto_panel_hooklift_prompt(const wchar_t *prompt) {
    wcsncpy_s(hooklift_prompt, _countof(hooklift_prompt), prompt, _TRUNCATE);
}

static const wchar_t panel_class[] = L"GroundworkTipperPtoPanel";
static const COLORREF transparent = RGB(255, 0, 255);
static const COLORREF ink = RGB(246, 242, 226);
static const COLORREF muted = RGB(176, 181, 170);
static const COLORREF yellow = RGB(245, 187, 80);
static const COLORREF green = RGB(145, 207, 166);
static const COLORREF panel_colour = RGB(23, 28, 26);
static const COLORREF border = RGB(72, 80, 68);
static const COLORREF well = RGB(33, 39, 34);
static const COLORREF track = RGB(50, 58, 50);

static struct {
    HWND window, owner;
    PtoReading reading;
    BOOL visible, hooklift;
    PtoPanelSettings settings;
    PtoBindings bindings;
} panel;

struct HookliftRow { const wchar_t *binding, *action; };

static int hooklift_rows(const PtoReading *reading, struct HookliftRow rows[9]) {
    const unsigned actions = reading->hooklift_actions;
    const BOOL radial = (actions & PTO_DRAWBAR_RADIAL) != 0;
    const BOOL trailer = reading->control_target == PTO_TRAILER;
    int count = 0;
    if (reading->tipper_pto || reading->drawbar_pto) {
        rows[count++] = (struct HookliftRow){L"I / stick right",
            reading->drawbar_pto ? L"Load the flatbed" : L"Raise the tipper"};
        rows[count++] = (struct HookliftRow){L"K / stick left",
            reading->drawbar_pto ? L"Lower the flatbed" : L"Lower the tipper"};
        rows[count++] = (struct HookliftRow){L"Equipment", L"Stop PTO to return to driving"};
        return count;
    }
    if (trailer) {
        rows[count++] = (struct HookliftRow){L"I / stick right", L"Load flatbed"};
        rows[count++] = (struct HookliftRow){L"K / stick left", L"Lower arm or flatbed"};
        if (actions & PTO_BODY_CONNECT)
            rows[count++] = (struct HookliftRow){radial ? L"F6 / Equipment" : L"F6", L"Connect / release flatbed"};
        if (actions & PTO_TRAILER_STEERING)
            rows[count++] = (struct HookliftRow){L"Equipment", L"Lock / unlock trailer steering"};
    } else {
        rows[count++] = (struct HookliftRow){NULL, reading->pto ? hooklift_arm : hooklift_idle};
        if (actions & PTO_BODY_CONNECT)
            rows[count++] = (struct HookliftRow){hooklift_connect_key, hooklift_connect_label};
        if (actions & PTO_BODY_RELEASE)
            rows[count++] = (struct HookliftRow){hooklift_connect_key, hooklift_release_label};
        if (actions & PTO_BODY_TIP)
            rows[count++] = (struct HookliftRow){L"Equipment", L"Select Bulk Tipper"};
        if (actions & PTO_BODY_TAILGATE)
            rows[count++] = (struct HookliftRow){hooklift_tailgate_key, L"Toggle tailgate"};
        if (actions & PTO_DRAWBAR_HITCH)
            rows[count++] = (struct HookliftRow){
                radial ? hooklift_drawbar_keys : hooklift_connect_key,
                reading->control_target == PTO_TRUCK_WITH_TRAILER
                    ? L"Unhitch drawbar with PTO off" : L"Hitch drawbar with PTO off"};
    }
    if (actions & PTO_BODY_SECURE)
        rows[count++] = (struct HookliftRow){hooklift_cargo_key, hooklift_cargo_label};
    if (reading->pto)
        rows[count++] = (struct HookliftRow){L"Equipment", L"PTO off to return to driving"};
    if (hooklift_prompt[0])
        rows[count++] = (struct HookliftRow){NULL, hooklift_prompt};
    return count;
}

static int panel_height(void) {
    if (panel.hooklift) {
        struct HookliftRow rows[9];
        return HOOKLIFT_ROWS_TOP + HOOKLIFT_LINE_HEIGHT * hooklift_rows(&panel.reading, rows) + 11;
    }
    if (panel.reading.cargo_only) return LOADING_HEIGHT;
    return HEIGHT - (panel.settings.compact ? GAUGE_HEIGHT : 0) +
        (panel.reading.payload_unit != PTO_PAYLOAD_UNAVAILABLE ? PAYLOAD_HEIGHT : 0);
}

static int panel_width(void) {
    if (panel.hooklift) return 320;
    return panel.reading.cargo_only ? LOADING_WIDTH : WIDTH;
}

static void rounded(HDC dc, int x, int y, int w, int h, int radius,
                    COLORREF fill, COLORREF edge) {
    HBRUSH brush = CreateSolidBrush(fill);
    HPEN pen = CreatePen(PS_SOLID, 1, edge);
    HGDIOBJ old_brush = SelectObject(dc, brush);
    HGDIOBJ old_pen = SelectObject(dc, pen);
    RoundRect(dc, x, y, x+w, y+h, radius, radius);
    SelectObject(dc, old_pen);
    SelectObject(dc, old_brush);
    DeleteObject(pen);
    DeleteObject(brush);
}

static void label(HDC dc, const wchar_t *value, RECT at, HFONT font,
                  COLORREF colour, UINT alignment) {
    HGDIOBJ old_font = SelectObject(dc, font);
    SetTextColor(dc, colour);
    DrawTextW(dc, value, -1, &at, alignment | DT_SINGLELINE | DT_VCENTER | DT_NOPREFIX);
    SelectObject(dc, old_font);
}

static double fill_ratio(double value) {
    return fmin(fmax(value, 0), 1);
}

static void meter(HDC dc, int x, int y, int width, int height, double ratio, COLORREF accent) {
    rounded(dc, x, y, width, height, 3, track, track);
    const int filled = (int)lround(fill_ratio(ratio)*width);
    if (filled > 0)
        rounded(dc, x, y, filled, height, 3, accent, accent);
}

static void metric(HDC dc, int x, const wchar_t *name, const wchar_t *value,
                   double ratio, COLORREF accent, HFONT small, HFONT value_font) {
    rounded(dc, x, 91, 105, 50, 8, well, well);
    label(dc, name, (RECT){x+9, 95, x+96, 111}, small, muted, DT_LEFT);
    label(dc, value, (RECT){x+9, 110, x+96, 131}, value_font, ink, DT_LEFT);
    meter(dc, x+9, 132, 87, 3, ratio, accent);
}

static void paint_loading(HDC dc, HFONT small, HFONT number) {
    const double ratio = fill_ratio((double)panel.reading.payload/TIPPER_CAPACITY_M3);
    wchar_t amount[32], capacity[28], percent[8];
    swprintf_s(amount, _countof(amount), L"%.2f m\x00b3", (double)panel.reading.payload);
    swprintf_s(capacity, _countof(capacity), L"of %.1f m\x00b3", (double)TIPPER_CAPACITY_M3);
    swprintf_s(percent, _countof(percent), L"%u%%", (unsigned)lround(ratio*100));
    label(dc, L"TRAILER FILL", (RECT){14, 9, 152, 26}, small, muted, DT_LEFT);
    label(dc, percent, (RECT){214, 9, 280, 26}, small, yellow, DT_RIGHT);
    label(dc, amount, (RECT){14, 25, 184, 63}, number, ink, DT_LEFT);
    label(dc, capacity, (RECT){190, 38, 280, 62}, small, muted, DT_RIGHT);
    meter(dc, 14, 68, 266, 6, ratio, yellow);
}

static void paint_bindings(HDC dc, int top, HFONT small, HFONT key_font) {
    static const wchar_t *const actions[ACTION_COUNT] = {
        L"Toggle PTO", L"Raise bed", L"Hold bed", L"Lower bed", L"Panel"
    };
    for (int i=0;i<ACTION_COUNT;i++) {
        const int x = 14 + 66*i;
        rounded(dc, x, top, 62, 23, 6, well, border);
        const wchar_t *binding = panel.bindings.key[i];
        if (panel.reading.stick_control) {
            if (i == TOGGLE_PTO) binding = L"EQUIP";
            else if (i == START_RAISE) binding = L"R-STICK !91";
            else if (i == SELECT_HOLD) binding = L"RELEASE";
            else if (i == START_LOWER) binding = L"R-STICK !93";
        }
        label(dc, binding, (RECT){x+3, top, x+59, top+23}, key_font,
              i == TOGGLE_PANEL ? yellow : ink, DT_CENTER | DT_END_ELLIPSIS);
        const wchar_t *action = actions[i];
        if (panel.reading.stick_control) {
            if (i == TOGGLE_PTO) action = L"PTO ON/OFF";
            else if (i == START_RAISE) action = L"Raise bed";
            else if (i == SELECT_HOLD) action = L"Hold bed";
            else if (i == START_LOWER) action = L"Lower bed";
        }
        label(dc, action, (RECT){x, top+25, x+62, top+43}, small,
              muted, DT_CENTER);
    }
}

static void paint_controls(HDC dc, HFONT title, HFONT small, HFONT value_font, HFONT number) {
    const COLORREF status = panel.reading.pto ? green : muted;
    label(dc, panel.reading.stick_control ? L"UK TIPPER PTO" : L"TIPPER PTO",
          (RECT){14, 7, 190, 31}, title, ink, DT_LEFT);
    rounded(dc, 257, 15, 8, 8, 8, status, status);
    label(dc, panel.reading.pto ? L"ENGAGED" : L"OFF",
          (RECT){274, 7, 342, 31}, small, status, DT_LEFT);

    rounded(dc, 14, 37, 328, 47, 8, well, well);
    label(dc, L"BED ANGLE", (RECT){24, 39, 117, 55}, small, muted, DT_LEFT);
    wchar_t angle[24];
    swprintf_s(angle, _countof(angle), L"%u.%u\x00b0",
               panel.reading.angle_tenths/10, panel.reading.angle_tenths%10);
    label(dc, angle, (RECT){24, 53, 117, 80}, number, ink, DT_LEFT);
    const wchar_t *directions[] = {L"RAISE", L"HOLD", L"LOWER"};
    const int active = 1-panel.reading.direction;
    for (int i=0;i<3;i++) {
        const int x = 127 + i*69;
        if (active == i)
            rounded(dc, x, 52, 65, 22, 5, yellow, yellow);
        label(dc, directions[i], (RECT){x, 52, x+65, 74}, small,
              active == i ? panel_colour : muted, DT_CENTER);
    }

    if (!panel.settings.compact) {
        wchar_t air[20], oil[20], temperature[20];
        swprintf_s(air, _countof(air), L"%u.%u bar", panel.reading.air_tenths/10, panel.reading.air_tenths%10);
        swprintf_s(oil, _countof(oil), L"%u bar", panel.reading.oil_bar);
        swprintf_s(temperature, _countof(temperature), L"%u\x00b0" L"C", panel.reading.oil_celsius);
        metric(dc, 14, L"AIR", air, panel.reading.air_tenths/120.0, green, small, value_font);
        metric(dc, 125, L"HYDRAULIC OIL", oil, panel.reading.oil_bar/220.0, yellow, small, value_font);
        metric(dc, 237, L"OIL TEMP", temperature, panel.reading.oil_celsius/100.0,
               RGB(127, 181, 206), small, value_font);
    }

    int footer = 147 - (panel.settings.compact ? GAUGE_HEIGHT : 0);
    if (panel.reading.payload_unit != PTO_PAYLOAD_UNAVAILABLE) {
        wchar_t payload[48];
        if (panel.reading.payload_unit == PTO_PAYLOAD_KG)
            swprintf_s(payload, _countof(payload), L"%.2f t", (double)panel.reading.payload/1000.0);
        else
            swprintf_s(payload, _countof(payload), L"%.3f / %.1f m\x00b3",
                       (double)panel.reading.payload, (double)TIPPER_CAPACITY_M3);
        rounded(dc, 14, footer, 328, 35, 8, well, well);
        label(dc, L"PAYLOAD", (RECT){24, footer+2, 110, footer+24}, small, muted, DT_LEFT);
        label(dc, payload, (RECT){114, footer+2, 332, footer+24}, value_font, ink, DT_RIGHT | DT_END_ELLIPSIS);
        if (panel.reading.payload_unit == PTO_PAYLOAD_CUBIC_METRES)
            meter(dc, 24, footer+26, 308, 4, (double)panel.reading.payload/TIPPER_CAPACITY_M3, yellow);
        footer += PAYLOAD_HEIGHT;
    }
    paint_bindings(dc, footer, small, value_font);
}

static void paint_hooklift(HDC dc, HFONT title, HFONT small, HFONT value_font) {
    const PtoReading *reading = &panel.reading;
    const COLORREF pto_status = reading->pto ? green : muted;
    const BOOL trailer = reading->control_target == PTO_TRAILER;
    const BOOL hitched = reading->control_target != PTO_TRUCK;
    const COLORREF selected = trailer ? yellow : green;
    label(dc, reading->drawbar_pto ? L"Drawbar PTO" : reading->tipper_pto ? L"MAN Tipper PTO" : hooklift_title,
          (RECT){14, 8, 231, 32}, title, ink, DT_LEFT | DT_END_ELLIPSIS);
    rounded(dc, 242, 16, 7, 7, 7, pto_status, pto_status);
    label(dc, reading->pto ? L"PTO ON" : L"PTO OFF", (RECT){253, 8, 306, 32}, small, pto_status, DT_RIGHT);

    rounded(dc, 14, 38, 292, 31, 6, well, border);
    rounded(dc, trailer ? 114 : 18, 42, 96, 23, 5, selected, selected);
    label(dc, L"Truck", (RECT){18, 42, 114, 65}, value_font, trailer ? muted : panel_colour, DT_CENTER);
    if (hitched) {
        label(dc, reading->drawbar_pto ? L"Drawbar" : L"Trailer", (RECT){114, 42, 210, 65},
              value_font, trailer ? panel_colour : muted, DT_CENTER);
        if (!reading->drawbar_pto)
            label(dc, L"F7 to switch", (RECT){217, 42, 296, 65}, small, muted, DT_RIGHT);
    }
    wchar_t travel[40];
    swprintf_s(travel, _countof(travel), L"%ls     %u%%",
               reading->drawbar_pto ? L"FLATBED TRAVEL" : reading->tipper_pto ? L"TIPPER TRAVEL" : L"ARM TRAVEL",
               reading->angle_tenths / 10);
    label(dc, travel, (RECT){14, 79, 228, 100}, small, muted, DT_LEFT);
    const wchar_t *direction = reading->direction > 0 ? L"LOWER" :
        reading->direction < 0 ? (reading->tipper_pto ? L"RAISE" : L"LOAD") : L"HOLD";
    label(dc, direction,
          (RECT){226, 79, 306, 100}, small, yellow, DT_RIGHT);
    meter(dc, 14, 106, 292, 5, panel.reading.angle_tenths / 1000.0, yellow);
    struct HookliftRow rows[9];
    int top = HOOKLIFT_ROWS_TOP;
    const int count = hooklift_rows(reading, rows);
    for (int i = 0; i < count; ++i, top += HOOKLIFT_LINE_HEIGHT) {
        const int bottom = top + HOOKLIFT_LINE_HEIGHT;
        const BOOL has_binding = rows[i].binding && rows[i].binding[0];
        if (has_binding)
            label(dc, rows[i].binding, (RECT){14, top, 117, bottom}, small, selected, DT_LEFT | DT_END_ELLIPSIS);
        label(dc, rows[i].action, (RECT){has_binding ? 123 : 14, top, 306, bottom}, small,
              rows[i].action == hooklift_prompt ? yellow : ink, DT_LEFT | DT_END_ELLIPSIS);
    }
}

static void paint_panel(HWND window) {
    RECT rect;
    GetClientRect(window, &rect);
    const int width = rect.right, height = rect.bottom;
    HDC dc = CreateCompatibleDC(NULL);
    BITMAPINFO info = {0};
    info.bmiHeader.biSize = sizeof(info.bmiHeader);
    info.bmiHeader.biWidth = width;
    info.bmiHeader.biHeight = -height;
    info.bmiHeader.biPlanes = 1;
    info.bmiHeader.biBitCount = 32;
    void *pixels;
    HBITMAP bitmap = CreateDIBSection(dc, &info, DIB_RGB_COLORS, &pixels, NULL, 0);
    if (!dc || !bitmap) {
        if (dc) DeleteDC(dc);
        if (bitmap) DeleteObject(bitmap);
        return;
    }
    HGDIOBJ old_bitmap = SelectObject(dc, bitmap);
    HBRUSH key = CreateSolidBrush(transparent);
    FillRect(dc, &rect, key);
    DeleteObject(key);
    SetMapMode(dc, MM_ANISOTROPIC);
    SetWindowExtEx(dc, panel_width(), panel_height(), NULL);
    SetViewportExtEx(dc, width, height, NULL);
    SetBkMode(dc, TRANSPARENT);
    HFONT strong = CreateFontW(-17, 0, 0, 0, FW_SEMIBOLD, FALSE, FALSE, FALSE, DEFAULT_CHARSET,
                               0, 0, ANTIALIASED_QUALITY, 0, L"Segoe UI");
    HFONT small = CreateFontW(-11, 0, 0, 0, FW_MEDIUM, FALSE, FALSE, FALSE, DEFAULT_CHARSET,
                              0, 0, ANTIALIASED_QUALITY, 0, L"Segoe UI");
    HFONT number = CreateFontW(-14, 0, 0, 0, FW_SEMIBOLD, FALSE, FALSE, FALSE, DEFAULT_CHARSET,
                               0, 0, ANTIALIASED_QUALITY, 0, L"Segoe UI");

    HFONT large = CreateFontW(-27, 0, 0, 0, FW_SEMIBOLD, FALSE, FALSE, FALSE, DEFAULT_CHARSET,
                              0, 0, ANTIALIASED_QUALITY, 0, L"Segoe UI");
    rounded(dc, 1, 1, panel_width()-2, panel_height()-2, 13, panel_colour, border);
    if (panel.hooklift)
        paint_hooklift(dc, strong, small, number);
    else if (panel.reading.cargo_only)
        paint_loading(dc, small, large);
    else
        paint_controls(dc, strong, small, number, large);

    SetMapMode(dc, MM_TEXT);
    SIZE size = {width, height};
    POINT start = {0, 0};
    UpdateLayeredWindow(window, NULL, NULL, &size, dc, &start, transparent, NULL, ULW_COLORKEY);
    SelectObject(dc, old_bitmap);
    DeleteObject(strong);
    DeleteObject(small);
    DeleteObject(number);
    DeleteObject(large);
    DeleteObject(bitmap);
    DeleteDC(dc);
}

static void close_panel(void) {
    if (!panel.window) return;
    const HWND window = panel.window;
    panel.window = NULL;
    panel.visible = FALSE;
    DestroyWindow(window);
}

static void position_panel(void) {
    const BOOL current = panel.reading.cargo_only ? pto_panel_loading_is_current()
#ifdef GROUNDWORK_UNIFIED_PTO
                         : panel.hooklift ? pto_hooklift_is_current()
#endif
                                                 : pto_panel_attachment_is_current();
    if (!panel.visible || !current || !pto_gameplay_is_current()) {
        close_panel();
        return;
    }
    if (GetForegroundWindow() != panel.owner || IsIconic(panel.owner)) {
        if (IsWindowVisible(panel.window)) ShowWindow(panel.window, SW_HIDE);
        return;
    }
    RECT client, rect;
    POINT origin = {0, 0};
    GetClientRect(panel.owner, &client);
    ClientToScreen(panel.owner, &origin);
    const UINT dpi = GetDpiForWindow(panel.owner);
    const int logical_width = panel_width();
    const int wanted = MulDiv(MulDiv(logical_width, panel.settings.scale, 100), (int)dpi, 96);
    const int width = min(wanted, min(client.right, (int)(client.bottom * logical_width / panel_height())));
    const int height = MulDiv(width, panel_height(), logical_width);
    if (width < 140) {
        ShowWindow(panel.window, SW_HIDE);
        return;
    }
    const int gap_x = min(client.right-width, MulDiv(panel.settings.offset_x, (int)dpi, 96));
    const int gap_y = min(client.bottom-height, MulDiv(panel.settings.offset_y, (int)dpi, 96));
    const enum PtoCorner corner = panel.settings.corner;
    const int x = origin.x + (corner == TOP_RIGHT || corner == BOTTOM_RIGHT ?
                  client.right-width-gap_x : gap_x);
    const int y = origin.y + (corner == BOTTOM_LEFT || corner == BOTTOM_RIGHT ?
                  client.bottom-height-gap_y : gap_y);
    GetWindowRect(panel.window, &rect);
    if (!IsWindowVisible(panel.window) || rect.left != x || rect.top != y ||
        rect.right-rect.left != width || rect.bottom-rect.top != height)
        SetWindowPos(panel.window, HWND_TOP, x, y, width, height, SWP_NOACTIVATE | SWP_SHOWWINDOW);
}

static LRESULT CALLBACK panel_message(HWND window, UINT message, WPARAM wparam, LPARAM lparam) {
    switch (message) {
        case WM_PAINT: ValidateRect(window, NULL); return 0;
        case WM_ERASEBKGND: return 1;
        case WM_NCHITTEST: return HTTRANSPARENT;
        case WM_MOUSEACTIVATE: return MA_NOACTIVATE;
        case WM_TIMER: position_panel(); return 0;
        case WM_NCDESTROY:
            if (panel.window == window) panel.window = NULL;
            break;
    }
    return DefWindowProcW(window, message, wparam, lparam);
}

static void update_panel(HWND owner, const PtoReading *reading, BOOL visible,
                         const PtoPanelSettings *settings, const PtoBindings *bindings, BOOL hooklift) {
    if (!visible || !pto_gameplay_is_current()) {
        close_panel();
        return;
    }
    if (!panel.window) {
        HINSTANCE module = GetModuleHandleW(NULL);
        WNDCLASSW description = {0};
        description.lpfnWndProc = panel_message;
        description.hInstance = module;
        description.lpszClassName = panel_class;
        RegisterClassW(&description);
        panel.window = CreateWindowExW(WS_EX_LAYERED | WS_EX_NOACTIVATE | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW,
                        panel_class, L"Tipper hydraulic controls", WS_POPUP,
                        0, 0, WIDTH, HEIGHT, owner, NULL, module, NULL);
        if (!panel.window) return;
        SetTimer(panel.window, 1, 120, NULL);
    }
    panel.owner = owner;
    panel.reading = *reading;
    panel.visible = visible;
    panel.hooklift = hooklift;
    panel.settings = *settings;
    panel.bindings = *bindings;
    position_panel();
    if (IsWindowVisible(panel.window)) paint_panel(panel.window);
}

void pto_panel_update(HWND owner, const PtoReading *reading, BOOL visible,
                      const PtoPanelSettings *settings, const PtoBindings *bindings) {
#ifdef GROUNDWORK_UNIFIED_PTO
    if (pto_hooklift_is_current() || (!visible && panel.hooklift)) return;
#endif
    update_panel(owner, reading, visible, settings, bindings, FALSE);
}

void pto_panel_update_hooklift(HWND owner, const PtoReading *reading, BOOL visible) {
#ifdef GROUNDWORK_UNIFIED_PTO
    if ((visible && !pto_hooklift_is_current()) || (!visible && !panel.hooklift)) return;
#endif
    const PtoPanelSettings settings = {TOP_LEFT, 100, 16, 52, TRUE};
    const PtoBindings bindings = {0};
    update_panel(owner, reading, visible, &settings, &bindings, TRUE);
}
