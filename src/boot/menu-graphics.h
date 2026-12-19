/* SPDX-License-Identifier: LGPL-2.1-or-later */
#pragma once

#include "efi.h"

enum { MENU_GRAPHICS_MAX_TILES = 5 };

typedef enum MenuIcon {
        MENU_ICON_FEDORA,
        MENU_ICON_UBUNTU,
        MENU_ICON_WINDOWS,
        MENU_ICON_LINUX,
        MENU_ICON_DISK,
        MENU_ICON_TOOL,
} MenuIcon;

typedef struct MenuGraphicsTile {
        const char16_t *title;
        MenuIcon icon;
        bool selected;
        bool default_entry;
} MenuGraphicsTile;

typedef struct MenuGraphics MenuGraphics;

MenuGraphics* menu_graphics_open(size_t n_entries);
MenuGraphics* menu_graphics_close(MenuGraphics *menu);
size_t menu_graphics_tiles(const MenuGraphics *menu);
EFI_STATUS menu_graphics_draw(
                MenuGraphics *menu,
                const MenuGraphicsTile *tiles,
                size_t n_tiles,
                size_t first,
                size_t total,
                const char16_t *status);
