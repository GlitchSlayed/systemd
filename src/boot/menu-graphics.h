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
        MENU_ICON_DEBIAN,
        MENU_ICON_ARCH,
        MENU_ICON_SUSE,
        MENU_ICON_LEAP,
        MENU_ICON_TUMBLEWEED,
        MENU_ICON_MINT,
        MENU_ICON_POP,
        MENU_ICON_MANJARO,
        MENU_ICON_ENDEAVOUR,
        MENU_ICON_NIX,
        MENU_ICON_RHEL,
        MENU_ICON_CENTOS,
        MENU_ICON_ROCKY,
        MENU_ICON_ALMA,
        MENU_ICON_GENTOO,
        MENU_ICON_VOID,
        MENU_ICON_ALPINE,
        MENU_ICON_KALI,
        MENU_ICON_STEAMOS,
        MENU_ICON_BAZZITE,
        MENU_ICON_CACHY,
        MENU_ICON_NOBARA,
        MENU_ICON_ELEMENTARY,
        MENU_ICON_ZORIN,
        MENU_ICON_AMAZON,
        MENU_ICON_DEEPIN,
        MENU_ICON_FREEBSD,
        MENU_ICON_KDE,
        MENU_ICON_LIBERNT,
        MENU_ICON_ORACLE,
        MENU_ICON_GNOME,
        _MENU_ICON_MAX,
} MenuIcon;

typedef struct MenuGraphicsTile {
        const char16_t *title;
        MenuIcon icon;
        bool selected;
        bool default_entry;
} MenuGraphicsTile;

typedef struct MenuGraphics MenuGraphics;

MenuIcon menu_graphics_icon_for_id(const char16_t *id);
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
EFI_STATUS menu_graphics_update_status(MenuGraphics *menu, const char16_t *status);
