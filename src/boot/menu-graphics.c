/* SPDX-License-Identifier: LGPL-2.1-or-later */

#include "graphics.h"
#include "menu-font.h"
#include "menu-graphics.h"
#include "menu-yaru-rasters.h"
#include "proto/graphics-output.h"
#include "util.h"

typedef EFI_GRAPHICS_OUTPUT_BLT_PIXEL Pixel;

#define RGB(r, g, b) ((Pixel) { .Red = (r), .Green = (g), .Blue = (b) })
#define GRAY(v) RGB(v, v, v)

enum {
        PANEL_MAX_WIDTH = 1056,
        PANEL_MIN_WIDTH = 452,
        PANEL_HEIGHT = 384,
        STATUS_Y = 297,
        KEYCAP_Y = 341,
        KEYCAP_HEIGHT = 28,
        TILE_WIDTH = 170,
        TILE_HEIGHT = 150,
        TILE_GAP = 18,
        TILE_Y = 110,
        TILE_LABEL_WIDTH = TILE_WIDTH - 24,
        SIDE_MARGIN = 46,
};

/* True black outside the dialog; accent color belongs to artwork and focus outlines only. */
static const Pixel color_canvas = GRAY(0);
static const Pixel color_dialog = GRAY(35);
static const Pixel color_dialog_edge = GRAY(59);
static const Pixel color_tile = GRAY(47);
static const Pixel color_selected = GRAY(65);
/* Libadwaita dark standalone blue, used on the neutral tile rather than as a fill. */
static const Pixel color_focus = RGB(129, 208, 255);
static const Pixel color_keycap = GRAY(54);
static const Pixel color_keycap_edge = GRAY(92);
static const Pixel color_dim = GRAY(186);
static const Pixel color_text = GRAY(244);

struct MenuGraphics {
        EFI_GRAPHICS_OUTPUT_PROTOCOL *gop;
        Pixel *pixels;
        size_t screen_width, screen_height;
        size_t width, stride, tiles, scale;
        size_t dialog_width; /* Set after the initial full draw. */
};

static EFI_GRAPHICS_OUTPUT_PROTOCOL* find_gop(void) {
        EFI_GRAPHICS_OUTPUT_PROTOCOL *gop;
        _cleanup_free_ EFI_HANDLE *handles = NULL;
        size_t n_handles;

        /* Don't guess which monitor to use on a firmware with multiple independently exposed GOPs. */
        if (BS->HandleProtocol(ST->ConsoleOutHandle, MAKE_GUID_PTR(EFI_GRAPHICS_OUTPUT_PROTOCOL), (void **) &gop) == EFI_SUCCESS)
                return gop;

        if (BS->LocateHandleBuffer(ByProtocol, MAKE_GUID_PTR(EFI_GRAPHICS_OUTPUT_PROTOCOL),
                                    NULL, &n_handles, &handles) != EFI_SUCCESS || n_handles != 1)
                return NULL;

        if (BS->HandleProtocol(handles[0], MAKE_GUID_PTR(EFI_GRAPHICS_OUTPUT_PROTOCOL), (void **) &gop) != EFI_SUCCESS)
                return NULL;

        return gop;
}

MenuGraphics* menu_graphics_open(size_t n_entries) {
        assert(n_entries > 0);

        EFI_GRAPHICS_OUTPUT_PROTOCOL *gop = find_gop();
        if (!gop || !gop->Blt || !gop->Mode || !gop->Mode->Info)
                return NULL;

        size_t sw = gop->Mode->Info->HorizontalResolution;
        size_t sh = gop->Mode->Info->VerticalResolution;
        size_t scale = sw >= 1800 && sh >= 880 ? 2 : 1;
        if (sw / scale < PANEL_MIN_WIDTH || sh / scale < PANEL_HEIGHT + 24)
                return NULL;

        size_t width = MIN((size_t) PANEL_MAX_WIDTH, sw / scale);
        size_t slots = (width - 2 * SIDE_MARGIN + TILE_GAP) / (TILE_WIDTH + TILE_GAP);
        size_t tiles = MIN(MIN(n_entries, (size_t) MENU_GRAPHICS_MAX_TILES), slots);

        /* Cap dimensions before multiplying and gracefully fall back if firmware is low on memory. */
        _cleanup_free_ MenuGraphics *menu = NULL;
        size_t stride = width * scale;
        size_t count = stride * PANEL_HEIGHT * scale;
        if (BS->AllocatePool(EfiLoaderData, sizeof(*menu) + count * sizeof(Pixel), (void **) &menu) != EFI_SUCCESS)
                return NULL;

        *menu = (MenuGraphics) {
                .gop = gop,
                .pixels = (Pixel *) (menu + 1),
                .screen_width = sw,
                .screen_height = sh,
                .width = width,
                .stride = stride,
                .tiles = tiles,
                .scale = scale,
        };

        if (graphics_mode(true) != EFI_SUCCESS) {
                (void) graphics_mode(false);
                return NULL;
        }

        /* Certain proprietary ConsoleControl implementations also change resolution. */
        if (!gop->Mode || !gop->Mode->Info ||
            gop->Mode->Info->HorizontalResolution != sw ||
            gop->Mode->Info->VerticalResolution != sh) {
                (void) graphics_mode(false);
                return NULL;
        }

        Pixel fill = color_canvas;
        if (gop->Blt(gop, &fill, EfiBltVideoFill, 0, 0, 0, 0, sw, sh, 0) != EFI_SUCCESS) {
                (void) graphics_mode(false);
                return NULL;
        }

        return TAKE_PTR(menu);
}

MenuGraphics* menu_graphics_close(MenuGraphics *menu) {
        if (menu) {
                (void) graphics_mode(false);
                free(menu);
        }
        return NULL;
}

size_t menu_graphics_tiles(const MenuGraphics *menu) {
        assert(menu);
        return menu->tiles;
}

static void rect(MenuGraphics *menu, size_t x, size_t y, size_t w, size_t h, Pixel color) {
        if (x >= menu->width || y >= PANEL_HEIGHT)
                return;
        w = MIN(w, menu->width - x);
        h = MIN(h, PANEL_HEIGHT - y);
        size_t scale = menu->scale;
        for (size_t j = 0; j < h * scale; j++) {
                Pixel *line = menu->pixels + (y * scale + j) * menu->stride + x * scale;
                for (size_t i = 0; i < w * scale; i++)
                        line[i] = color;
        }
}

static void round_rect(MenuGraphics *menu, size_t x, size_t y, size_t w, size_t h, size_t radius, Pixel color) {
        assert(w > 2 * radius && h > 2 * radius);
        rect(menu, x, y + radius, w, h - 2 * radius, color);
        for (size_t i = 0; i < radius; i++) {
                size_t dy = radius - 1 - i, dx = 0;
                while ((dx + 1) * (dx + 1) + dy * dy < radius * radius)
                        dx++;
                size_t inset = radius - 1 - dx;
                rect(menu, x + inset, y + i, w - 2 * inset, 1, color);
                rect(menu, x + inset, y + h - i - 1, w - 2 * inset, 1, color);
        }
}

static uint8_t blend_component(uint8_t bg, uint8_t fg, uint8_t alpha4) {
        return (uint8_t) (((15 - alpha4) * bg + alpha4 * fg + 7) / 15);
}

static void mask_pixel(MenuGraphics *menu, size_t x, size_t y, uint8_t alpha4, Pixel bg, Pixel fg) {
        if (alpha4 > 0)
                rect(menu, x, y, 1, 1, RGB(blend_component(bg.Red, fg.Red, alpha4),
                                          blend_component(bg.Green, fg.Green, alpha4),
                                          blend_component(bg.Blue, fg.Blue, alpha4)));
}

static bool text_supported(const char16_t *s) {
        if (!s)
                return true;
        for (; *s; s++)
                if (*s < ' ' || *s > '~')
                        return false;
        return true;
}

static size_t text_width_n(const char16_t *s, size_t n) {
        size_t width = 0;
        for (size_t i = 0; i < n; i++)
                width += font_advance[s[i] - ' '];
        return width;
}

static size_t text_width(const char16_t *s) {
        return text_width_n(s, strlen16(s));
}

static void text_run(MenuGraphics *menu, size_t x, size_t y, const char16_t *s, size_t n, Pixel bg, Pixel fg) {
        for (size_t k = 0; k < n; k++) {
                size_t index = s[k] - ' ';
                for (size_t j = 0; j < FONT_HEIGHT; j++)
                        for (size_t i = 0; i < font_advance[index]; i++) {
                                unsigned shift = (i % 2 == 0) ? 4 : 0;
                                uint8_t alpha = (font_pixels[index][j][i / 2] >> shift) & 15;
                                mask_pixel(menu, x + i, y + j, alpha, bg, fg);
                        }
                x += font_advance[index];
        }
}

static void centered_text(MenuGraphics *menu, size_t center, size_t y, const char16_t *s, Pixel bg, Pixel fg) {
        size_t width = text_width(s);
        text_run(menu, center - width / 2, y, s, strlen16(s), bg, fg);
}

static void tile_title(MenuGraphics *menu, size_t center, size_t y, const char16_t *title, Pixel bg, Pixel fg) {
        size_t line = 0, line_width = 0, gap = 0;

        while (title[line]) {
                size_t advance = font_advance[title[line] - ' '];
                if (line_width + advance > TILE_LABEL_WIDTH)
                        break;
                if (title[line] == ' ')
                        gap = line;
                line_width += advance;
                line++;
        }
        if (!title[line]) {
                centered_text(menu, center, y + 7, title, bg, fg);
                return;
        }

        /* Scope the abbreviation to the tile; the selected title is always shown in full below. */
        line = gap > 0 ? gap : line;
        text_run(menu, center - text_width_n(title, line) / 2, y, title, line, bg, fg);
        title += line;
        while (*title == ' ')
                title++;
        if (text_width(title) <= TILE_LABEL_WIDTH) {
                centered_text(menu, center, y + 20, title, bg, fg);
                return;
        }

        line = line_width = 0;
        size_t ellipsis = text_width(u"...");
        while (title[line]) {
                size_t advance = font_advance[title[line] - ' '];
                if (line_width + advance + ellipsis > TILE_LABEL_WIDTH)
                        break;
                line_width += advance;
                line++;
        }
        size_t x = center - (line_width + ellipsis) / 2;
        text_run(menu, x, y + 20, title, line, bg, fg);
        text_run(menu, x + line_width, y + 20, u"...", 3, bg, fg);
}

static void heading_draw(MenuGraphics *menu) {
        size_t x = (menu->width - HEADING_WIDTH) / 2;
        for (size_t j = 0; j < HEADING_HEIGHT; j++)
                for (size_t i = 0; i < HEADING_WIDTH; i++) {
                        unsigned shift = (i % 2 == 0) ? 4 : 0;
                        uint8_t alpha = (heading_pixels[j][i / 2] >> shift) & 15;
                        mask_pixel(menu, x + i, 25 + j, alpha, color_dialog, color_text);
                }
}

static void chevron(MenuGraphics *menu, size_t x, size_t y, bool right, uint8_t light) {
        for (size_t i = 0; i < 8; i++) {
                size_t xx = right ? i : 7 - i;
                rect(menu, x + xx, y + i, 2, 2, GRAY(light));
                rect(menu, x + xx, y + 14 - i, 2, 2, GRAY(light));
        }
}

static void keycap(MenuGraphics *menu, size_t x, size_t w, const char16_t *text, int arrow) {
        round_rect(menu, x, KEYCAP_Y, w, KEYCAP_HEIGHT, 7, color_keycap_edge);
        round_rect(menu, x + 1, KEYCAP_Y + 1, w - 2, KEYCAP_HEIGHT - 3, 6, color_keycap);
        if (text)
                centered_text(menu, x + w / 2, KEYCAP_Y + 4, text, color_keycap, color_text);
        else
                chevron(menu, x + (w - 9) / 2, KEYCAP_Y + 6, arrow > 0, 245);
}

static bool shortcut_legend(MenuGraphics *menu, size_t dialog_width) {
        const char16_t *const enter_key = u"Enter", *const text_key = u"F4";
        const char16_t *const select_label = u"Select", *const boot_label = u"Boot", *const text_label = u"Text menu";
        size_t arrow_w = 29, arrow_gap = 4, label_gap = 9, group_gap = dialog_width < 510 ? 16 : 24;
        size_t enter_w = text_width(enter_key) + 16, text_w = text_width(text_key) + 16;
        size_t width = 2 * arrow_w + arrow_gap + enter_w + text_w + 3 * label_gap + 2 * group_gap
                + text_width(select_label) + text_width(boot_label) + text_width(text_label);
        if (width > dialog_width - 20)
                return false;

        size_t x = (menu->width - width) / 2;
        size_t y = KEYCAP_Y + 4;
        keycap(menu, x, arrow_w, NULL, -1);
        x += arrow_w + arrow_gap;
        keycap(menu, x, arrow_w, NULL, 1);
        x += arrow_w + label_gap;
        text_run(menu, x, y, select_label, strlen16(select_label), color_dialog, color_text);
        x += text_width(select_label) + group_gap;

        keycap(menu, x, enter_w, enter_key, 0);
        x += enter_w + label_gap;
        text_run(menu, x, y, boot_label, strlen16(boot_label), color_dialog, color_text);
        x += text_width(boot_label) + group_gap;

        keycap(menu, x, text_w, text_key, 0);
        x += text_w + label_gap;
        text_run(menu, x, y, text_label, strlen16(text_label), color_dialog, color_text);
        return true;
}

MenuIcon menu_graphics_icon_for_id(const char16_t *id) {
        static const struct {
                const char16_t *id;
                MenuIcon icon;
        } ids[] = {
                { u"fedora", MENU_ICON_FEDORA },
                { u"fedora-asahi-remix", MENU_ICON_FEDORA },
                { u"ubuntu", MENU_ICON_UBUNTU },
                { u"debian", MENU_ICON_DEBIAN },
                { u"arch", MENU_ICON_ARCH },
                { u"archlinux", MENU_ICON_ARCH },
                { u"opensuse", MENU_ICON_SUSE },
                { u"opensuse-microos", MENU_ICON_SUSE },
                { u"opensuse-aeon", MENU_ICON_SUSE },
                { u"opensuse-kalpa", MENU_ICON_SUSE },
                { u"sles", MENU_ICON_SUSE },
                { u"sled", MENU_ICON_SUSE },
                { u"opensuse-leap", MENU_ICON_LEAP },
                { u"opensuse-tumbleweed", MENU_ICON_TUMBLEWEED },
                { u"linuxmint", MENU_ICON_MINT },
                { u"mint", MENU_ICON_MINT },
                { u"lmde", MENU_ICON_MINT },
                { u"pop", MENU_ICON_POP },
                { u"pop-os", MENU_ICON_POP },
                { u"manjaro", MENU_ICON_MANJARO },
                { u"manjaro-arm", MENU_ICON_MANJARO },
                { u"endeavouros", MENU_ICON_ENDEAVOUR },
                { u"endeavour", MENU_ICON_ENDEAVOUR },
                { u"nixos", MENU_ICON_NIX },
                { u"rhel", MENU_ICON_RHEL },
                { u"redhat", MENU_ICON_RHEL },
                { u"centos", MENU_ICON_CENTOS },
                { u"centos-stream", MENU_ICON_CENTOS },
                { u"rocky", MENU_ICON_ROCKY },
                { u"rockylinux", MENU_ICON_ROCKY },
                { u"almalinux", MENU_ICON_ALMA },
                { u"alma", MENU_ICON_ALMA },
                { u"gentoo", MENU_ICON_GENTOO },
                { u"void", MENU_ICON_VOID },
                { u"voidlinux", MENU_ICON_VOID },
                { u"alpine", MENU_ICON_ALPINE },
                { u"kali", MENU_ICON_KALI },
                { u"kali-linux", MENU_ICON_KALI },
                { u"steamos", MENU_ICON_STEAMOS },
                { u"steamdeck", MENU_ICON_STEAMOS },
                { u"bazzite", MENU_ICON_BAZZITE },
                { u"cachyos", MENU_ICON_CACHY },
                { u"nobara", MENU_ICON_NOBARA },
                { u"elementary", MENU_ICON_ELEMENTARY },
                { u"elementaryos", MENU_ICON_ELEMENTARY },
                { u"zorin", MENU_ICON_ZORIN },
                { u"zorinos", MENU_ICON_ZORIN },
                { u"amzn", MENU_ICON_AMAZON },
                { u"deepin", MENU_ICON_DEEPIN },
                { u"freebsd", MENU_ICON_FREEBSD },
                { u"kde-linux", MENU_ICON_KDE },
                { u"libernt", MENU_ICON_LIBERNT },
                { u"ol", MENU_ICON_ORACLE },
                { u"org.gnome.os", MENU_ICON_GNOME },
        };

        if (id && *id)
                for (size_t i = 0; i < ELEMENTSOF(ids); i++)
                        if (streq16(id, ids[i].id))
                                return ids[i].icon;

        return _MENU_ICON_MAX;
}

static uint8_t icon_blend(uint8_t bg, uint8_t fg, uint8_t alpha) {
        return (uint8_t) (((255 - alpha) * bg + alpha * fg + 127) / 255);
}

static void icon_draw(MenuGraphics *menu, size_t x, size_t y, MenuIcon icon, bool selected) {
        enum { BADGE_SIZE = 72 };
        assert(_MENU_ICON_MAX == ELEMENTSOF(yaru_rasters));

        if ((unsigned) icon >= _MENU_ICON_MAX)
                icon = MENU_ICON_DISK;
        const YaruRaster *art = &yaru_rasters[icon];
        Pixel bg = selected ? color_selected : color_tile;
        size_t col = 0, row = 0;

        /* These generated spans cover exactly one logical row at a time. There is no
         * external icon lookup, decompressor, file parser or allocation here. */
        for (size_t i = 0; i < art->n_spans; i++) {
                uint16_t span = art->spans[i];
                size_t count = span >> 8;
                uint32_t rgba = art->palette[(uint8_t) span];
                uint8_t alpha = (uint8_t) (rgba >> 24);
                assert(count > 0 && count <= BADGE_SIZE - col && row < BADGE_SIZE);

                if (alpha > 0)
                        rect(menu, x + col, y + row, count, 1,
                             RGB(icon_blend(bg.Red, (uint8_t) (rgba >> 16), alpha),
                                 icon_blend(bg.Green, (uint8_t) (rgba >> 8), alpha),
                                 icon_blend(bg.Blue, (uint8_t) rgba, alpha)));
                col += count;
                if (col == BADGE_SIZE) {
                        row++;
                        col = 0;
                }
        }
        assert(row == BADGE_SIZE && col == 0);
}

static EFI_STATUS present_rows(MenuGraphics *menu, size_t y, size_t rows) {
        assert(y < PANEL_HEIGHT);
        assert(rows > 0 && rows <= PANEL_HEIGHT - y);

        /* A firmware-initiated mode change invalidates the saved viewport. */
        if (!menu->gop->Mode || !menu->gop->Mode->Info ||
            menu->gop->Mode->Info->HorizontalResolution != menu->screen_width ||
            menu->gop->Mode->Info->VerticalResolution != menu->screen_height)
                return EFI_UNSUPPORTED;

        size_t offset = y * menu->scale;
        size_t w = menu->stride, h = PANEL_HEIGHT * menu->scale;
        return menu->gop->Blt(
                        menu->gop, menu->pixels + offset * w, EfiBltBufferToVideo, 0, 0,
                        (menu->screen_width - w) / 2, (menu->screen_height - h) / 2 + offset,
                        w, rows * menu->scale, w * sizeof(Pixel));
}

EFI_STATUS menu_graphics_update_status(MenuGraphics *menu, const char16_t *status) {
        assert(menu);
        assert(status);

        size_t dialog_width = menu->dialog_width;
        if (dialog_width == 0 || !text_supported(status) || text_width(status) > dialog_width - 42)
                return EFI_UNSUPPORTED;

        /* On a countdown tick no tile or other UI state changes. Erase just the old text
         * before drawing the new text: the number can change width as we count down. */
        size_t x = (menu->width - dialog_width) / 2;
        rect(menu, x + 1, STATUS_Y, dialog_width - 2, FONT_HEIGHT, color_dialog);
        centered_text(menu, menu->width / 2, STATUS_Y, status, color_dialog, color_dim);

        EFI_STATUS err = present_rows(menu, STATUS_Y, FONT_HEIGHT);
        if (err == EFI_SUCCESS)
                return err;

        /* A firmware that rejects the smaller transfer can still display the cached panel. */
        return present_rows(menu, 0, PANEL_HEIGHT);
}

EFI_STATUS menu_graphics_draw(
                MenuGraphics *menu,
                const MenuGraphicsTile *tiles,
                size_t n_tiles,
                size_t first,
                size_t total,
                const char16_t *status) {

        assert(menu);
        assert(n_tiles > 0 && n_tiles <= menu->tiles && first + n_tiles <= total);

        size_t width = menu->width;
        size_t row_width = n_tiles * TILE_WIDTH + (n_tiles - 1) * TILE_GAP;
        size_t x0 = (width - row_width) / 2;
        size_t dialog_width = MIN(width - 28, MAX((size_t) 414, row_width + 92));
        size_t dialog_x = (width - dialog_width) / 2;
        const char16_t *selected_title = NULL;
        size_t selected_index = 0;
        bool saved = false;

        for (size_t i = 0; i < n_tiles; i++) {
                if (!tiles[i].title || !text_supported(tiles[i].title))
                        return EFI_UNSUPPORTED;
                if (tiles[i].selected) {
                        selected_title = tiles[i].title;
                        selected_index = first + i;
                        saved = tiles[i].default_entry;
                }
        }
        assert(selected_title);
        if (text_width(selected_title) > dialog_width - 42 ||
            (status && (!text_supported(status) || text_width(status) > dialog_width - 42)))
                return EFI_UNSUPPORTED;

        rect(menu, 0, 0, width, PANEL_HEIGHT, color_canvas);
        round_rect(menu, dialog_x, 2, dialog_width, PANEL_HEIGHT - 4, 25, color_dialog_edge);
        round_rect(menu, dialog_x + 1, 3, dialog_width - 2, PANEL_HEIGHT - 6, 24, color_dialog);
        heading_draw(menu);
        centered_text(menu, width / 2, 68, u"Select an operating system to start", color_dialog, color_dim);

        for (size_t i = 0; i < n_tiles; i++) {
                size_t x = x0 + i * (TILE_WIDTH + TILE_GAP);
                bool selected = tiles[i].selected;
                Pixel bg = selected ? color_selected : color_tile;
                size_t inset = selected ? 2 : 1;
                round_rect(menu, x, TILE_Y, TILE_WIDTH, TILE_HEIGHT, 18, selected ? color_focus : GRAY(68));
                round_rect(menu, x + inset, TILE_Y + inset, TILE_WIDTH - 2 * inset, TILE_HEIGHT - 2 * inset,
                           18 - inset, bg);
                icon_draw(menu, x + (TILE_WIDTH - 72) / 2, TILE_Y + 14, tiles[i].icon, selected);
                tile_title(menu, x + TILE_WIDTH / 2, TILE_Y + 94, tiles[i].title, bg, selected ? GRAY(251) : color_text);
        }

        if (first > 0)
                chevron(menu, x0 - 21, TILE_Y + TILE_HEIGHT / 2 - 8, false, 178);
        if (first + n_tiles < total)
                chevron(menu, width - x0 + 12, TILE_Y + TILE_HEIGHT / 2 - 8, true, 178);

        centered_text(menu, width / 2, 272, selected_title, color_dialog, color_text);
        _cleanup_free_ char16_t *index = NULL;
        if (!status)
                index = xasprintf("%zu of %zu%ls", selected_index + 1, total, saved ? u"   Saved default" : u"");
        centered_text(menu, width / 2, STATUS_Y, status ?: index, color_dialog, color_dim);
        rect(menu, dialog_x + 22, 326, dialog_width - 44, 1, GRAY(64));
        if (!shortcut_legend(menu, dialog_width))
                return EFI_UNSUPPORTED;

        EFI_STATUS err = present_rows(menu, 0, PANEL_HEIGHT);
        if (err == EFI_SUCCESS)
                menu->dialog_width = dialog_width;
        return err;
}
