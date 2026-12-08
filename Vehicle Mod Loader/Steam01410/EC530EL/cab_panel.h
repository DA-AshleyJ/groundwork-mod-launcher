#pragma once
#include <windows.h>
enum PanelCommand { PANEL_SET_GRADE=1, PANEL_SAVE_ANGLE=2, PANEL_SWITCH_GRADE=4, PANEL_RECALL=8 };
void ec530_panel_toggle(HWND game_window,volatile LONG *snapshot,int ec950);
LONG ec530_panel_take_command(void);
BOOL ec530_panel_visible(void);
void ec530_panel_hide(void);
void ec530_panel_watch_keys(HWND game_window);
BOOL ec530_panel_take_hotkey(void);
