/* SPDX-License-Identifier: LGPL-2.1-or-later */
/* Host test for the actual firmware renderer, with only GOP/Boot Services mocked. */
#include <assert.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "efi.h"
#include "menu-graphics.h"
#include "proto/graphics-output.h"

typedef EFI_GRAPHICS_OUTPUT_BLT_PIXEL Pixel;

static EFI_GRAPHICS_OUTPUT_PROTOCOL gop;
static typeof(*gop.Mode) mode;
static EFI_GRAPHICS_OUTPUT_MODE_INFORMATION info;
static EFI_SYSTEM_TABLE system_table;
static EFI_BOOT_SERVICES boot_services;
EFI_SYSTEM_TABLE *ST = &system_table;
EFI_BOOT_SERVICES *BS = &boot_services;

static Pixel *screen;
static void *live_pool;
static size_t allocations, releases;

void __real_free(void *p);

void __wrap_free(void *p) {
        if (p && p == live_pool) {
                live_pool = NULL;
                releases++;
        }
        __real_free(p);
}
static size_t screen_width, screen_height;
static size_t fills, requests, writes, pixels_transferred, last_width, last_height, last_y;
static size_t mode_changes;
static bool no_gop, deny_pool, deny_mode, change_mode, deny_fill, deny_dirty, deny_draw, graphics_on;
static bool alt_handle;
static size_t n_gops;

_Noreturn void efi_assert(const char *expr, const char *file, unsigned line, const char *function) {
        fprintf(stderr, "%s:%u: %s: %s\n", file, line, function, expr);
        abort();
}

void log_assert_failed(const char *expr, const char *file, int line, const char *function) {
        efi_assert(expr, file, (unsigned) line, function);
}

EFI_STATUS graphics_mode(bool on) {
        mode_changes++;
        if (on && deny_mode)
                return EFI_DEVICE_ERROR;
        if (on && change_mode)
                info.HorizontalResolution++;
        graphics_on = on;
        return EFI_SUCCESS;
}

int strncmp16(const char16_t *a, const char16_t *b, size_t n) {
        for (size_t i = 0; i < n; i++) {
                if (a[i] != b[i])
                        return (int) a[i] - (int) b[i];
                if (!a[i])
                        return 0;
        }
        return 0;
}

size_t strnlen16(const char16_t *s, size_t l) {
        size_t n = 0;
        while (n < l && s[n])
                n++;
        return n;
}

/* The renderer's only formatted string is the unchanged entry-index footer.
 * Its actual wide-string formatting is exercised in the VM suite. */
char16_t *xasprintf_status(EFI_STATUS status, const char *format, ...) {
        assert(status == EFI_SUCCESS && strcmp(format, "%zu of %zu%ls") == 0);
        va_list ap;
        va_start(ap, format);
        size_t i = va_arg(ap, size_t);
        size_t n = va_arg(ap, size_t);
        const char16_t *suffix = va_arg(ap, const char16_t *);
        va_end(ap);
        char ascii[128];
        int len = snprintf(ascii, sizeof(ascii), "%zu of %zu", i, n);
        assert(len > 0 && (size_t) len < sizeof(ascii));
        size_t extra = strnlen16(suffix, 32);
        char16_t *out = calloc((size_t) len + extra + 1, sizeof(*out));
        assert(out);
        for (int j = 0; j < len; j++)
                out[j] = (unsigned char) ascii[j];
        memcpy(out + len, suffix, extra * sizeof(*out));
        return out;
}

static EFI_STATUS EFIAPI handle_protocol(EFI_HANDLE h, EFI_GUID *protocol, void **interface) {
        assert(protocol);
        if (no_gop || (alt_handle && h == ST->ConsoleOutHandle))
                return EFI_NOT_FOUND;
        *interface = &gop;
        return EFI_SUCCESS;
}

static EFI_STATUS EFIAPI locate_handles(
                EFI_LOCATE_SEARCH_TYPE search, EFI_GUID *protocol, void *key, size_t *n, EFI_HANDLE **v) {
        assert(search == ByProtocol && protocol && !key);
        if (no_gop || n_gops == 0)
                return EFI_NOT_FOUND;
        *n = n_gops;
        *v = calloc(n_gops, sizeof(**v));
        assert(*v);
        for (size_t i = 0; i < n_gops; i++)
                (*v)[i] = (char *) &gop + i;
        return EFI_SUCCESS;
}

static EFI_STATUS EFIAPI allocate_pool(EFI_MEMORY_TYPE memory, size_t size, void **ptr) {
        assert(memory == EfiLoaderData);
        if (deny_pool)
                return EFI_OUT_OF_RESOURCES;
        assert(!live_pool);
        *ptr = live_pool = malloc(size);
        if (!live_pool)
                return EFI_OUT_OF_RESOURCES;
        allocations++;
        return EFI_SUCCESS;
}

static EFI_STATUS EFIAPI blt(
                EFI_GRAPHICS_OUTPUT_PROTOCOL *g, Pixel *src, EFI_GRAPHICS_OUTPUT_BLT_OPERATION op,
                size_t sx, size_t sy, size_t x, size_t y, size_t w, size_t h, size_t delta) {

        assert(g == &gop && src && graphics_on);
        assert(w > 0 && h > 0 && x < screen_width && y < screen_height);
        assert(w <= screen_width - x && h <= screen_height - y);
        assert(sx == 0 && sy == 0);

        if (op == EfiBltVideoFill) {
                if (deny_fill)
                        return EFI_DEVICE_ERROR;
                assert(delta == 0 && x == 0 && y == 0 && w == screen_width && h == screen_height);
                assert(src->Red == 0 && src->Green == 0 && src->Blue == 0);
                fills++;
                for (size_t i = 0; i < w * h; i++)
                        screen[i] = *src;
                return EFI_SUCCESS;
        }

        assert(op == EfiBltBufferToVideo && delta == w * sizeof(Pixel));
        requests++;
        if (deny_draw || (deny_dirty && h <= 40))
                return EFI_UNSUPPORTED;
        writes++;
        pixels_transferred += w * h;
        last_width = w;
        last_height = h;
        last_y = y;
        for (size_t j = 0; j < h; j++)
                memcpy(screen + (y + j) * screen_width + x, src + j * w, delta);
        return EFI_SUCCESS;
}

static void reset(size_t w, size_t h, EFI_GRAPHICS_PIXEL_FORMAT pixel_format) {
        assert(!graphics_on && !live_pool);
        free(screen);
        screen = malloc(w * h * sizeof(*screen));
        assert(screen);
        memset(screen, 0xA5, w * h * sizeof(*screen));
        screen_width = w;
        screen_height = h;
        info = (EFI_GRAPHICS_OUTPUT_MODE_INFORMATION) {
                .HorizontalResolution = w,
                .VerticalResolution = h,
                .PixelFormat = pixel_format,
                .PixelsPerScanLine = w + 16,
        };
        mode = (typeof(mode)) { .Info = &info };
        gop = (EFI_GRAPHICS_OUTPUT_PROTOCOL) { .Mode = &mode, .Blt = blt };
        boot_services = (EFI_BOOT_SERVICES) {
                .HandleProtocol = handle_protocol,
                .LocateHandleBuffer = locate_handles,
                .AllocatePool = allocate_pool,
        };
        system_table.ConsoleOutHandle = &system_table;
        fills = requests = writes = pixels_transferred = last_width = last_height = last_y = mode_changes = 0;
        no_gop = deny_pool = deny_mode = change_mode = deny_fill = deny_dirty = deny_draw = alt_handle = false;
        n_gops = 1;
}

static void verify_partial(
                MenuGraphics *menu, MenuGraphicsTile *tiles, size_t n, size_t first, size_t total,
                const char16_t *status, Pixel *expected, size_t scale) {

        size_t before_writes = writes;
        size_t before_pixels = pixels_transferred;
        size_t bytes = screen_width * screen_height * sizeof(*screen);
        memcpy(expected, screen, bytes);
        assert(menu_graphics_update_status(menu, status) == EFI_SUCCESS);
        assert(writes == before_writes + 1 && last_height == 20 * scale);
        assert(pixels_transferred - before_pixels == last_width * last_height);
        assert(last_y == (screen_height - 384 * scale) / 2 + 297 * scale);
        assert(memcmp(expected, screen, last_y * screen_width * sizeof(*screen)) == 0);
        size_t tail = (last_y + last_height) * screen_width;
        assert(memcmp(expected + tail, screen + tail, bytes - tail * sizeof(*screen)) == 0);
        memcpy(expected, screen, bytes);
        assert(menu_graphics_draw(menu, tiles, n, first, total, status) == EFI_SUCCESS);
        assert(last_height == 384 * scale && fills == 1);
        assert(memcmp(expected, screen, bytes) == 0);
}

static size_t mode_matrix(void) {
        static const size_t resolutions[][2] = {
                {452, 408}, {453, 409}, {640, 480}, {800, 600}, {1024, 768}, {1280, 800},
                {1366, 768}, {1799, 900}, {1800, 879}, {1800, 880}, {1920, 1080}, {2560, 1440}, {3840, 2160},
        };
        static const char16_t *const counts[] = { u"Boot in 999s.", u"Boot in 100s.", u"Boot in 99s.",
                u"Boot in 10s.", u"Boot in 9s.", u"Boot in 2s.", u"Boot in 1s." };
        size_t cases = 0;
        for (size_t i = 0; i < sizeof(resolutions) / sizeof(resolutions[0]); i++) {
                size_t w = resolutions[i][0], h = resolutions[i][1];
                size_t scale = w >= 1800 && h >= 880 ? 2 : 1;
                for (size_t total = 1; total <= 17; total = total * 2 + 1) {
                        reset(w, h, i % PixelFormatMax);
                        MenuGraphics *menu = menu_graphics_open(total);
                        assert(menu && fills == 1 && graphics_on);
                        assert(menu_graphics_update_status(menu, counts[0]) == EFI_UNSUPPORTED);
                        size_t n = menu_graphics_tiles(menu);
                        assert(n > 0 && n <= MENU_GRAPHICS_MAX_TILES && n <= total);
                        MenuGraphicsTile tiles[MENU_GRAPHICS_MAX_TILES] = {};
                        Pixel *expected = malloc(w * h * sizeof(*expected));
                        assert(expected);

                        for (size_t selected = 0; selected < n; selected++) {
                                size_t first = selected % 2 == 0 ? 0 : total - n;
                                for (size_t j = 0; j < n; j++)
                                        tiles[j] = (MenuGraphicsTile) {
                                                .title = j == 1 ? u"Fedora workstation test" : u"Test entry [123]",
                                                .icon = (i + selected + j) % _MENU_ICON_MAX,
                                                .selected = j == selected,
                                                .default_entry = j == 1,
                                        };
                                assert(menu_graphics_draw(menu, tiles, n, first, total, NULL) == EFI_SUCCESS);
                                for (size_t j = 0; j < sizeof(counts) / sizeof(counts[0]); j++) {
                                        verify_partial(menu, tiles, n, first, total, counts[j], expected, scale);
                                        cases++;
                                }
                        }
                        assert(!menu_graphics_close(menu) && !graphics_on);
                        free(expected);
                }
        }
        return cases;
}

static void failure_matrix(void) {
        reset(451, 408, PixelBltOnly);
        assert(!menu_graphics_open(1) && mode_changes == 0);
        reset(452, 407, PixelBltOnly);
        assert(!menu_graphics_open(1) && mode_changes == 0);
        reset(640, 480, PixelBltOnly);
        no_gop = true;
        assert(!menu_graphics_open(1) && mode_changes == 0);
        reset(640, 480, PixelBltOnly);
        alt_handle = true;
        n_gops = 2;
        assert(!menu_graphics_open(1) && mode_changes == 0);
        reset(640, 480, PixelBltOnly);
        deny_pool = true;
        assert(!menu_graphics_open(1) && mode_changes == 0);
        reset(640, 480, PixelBltOnly);
        deny_mode = true;
        assert(!menu_graphics_open(1) && mode_changes == 2 && !graphics_on);
        reset(640, 480, PixelBltOnly);
        change_mode = true;
        assert(!menu_graphics_open(1) && mode_changes == 2 && !graphics_on);
        reset(640, 480, PixelBltOnly);
        deny_fill = true;
        assert(!menu_graphics_open(1) && mode_changes == 2 && !graphics_on);

        reset(640, 480, PixelBltOnly);
        alt_handle = true;
        MenuGraphics *menu = menu_graphics_open(1);
        assert(menu && mode_changes == 1);
        MenuGraphicsTile tile = { .title = u"Test entry", .selected = true, .icon = MENU_ICON_DISK };
        assert(menu_graphics_draw(menu, &tile, 1, 0, 1, u"Boot in 10s.") == EFI_SUCCESS);
        deny_dirty = true;
        assert(menu_graphics_update_status(menu, u"Boot in 9s.") == EFI_SUCCESS);
        assert(requests == 3 && writes == 2 && last_height == 384);
        deny_draw = true;
        assert(menu_graphics_update_status(menu, u"Boot in 8s.") == EFI_UNSUPPORTED);
        assert(requests == 5 && writes == 2);
        deny_draw = false;
        info.HorizontalResolution++;
        assert(menu_graphics_update_status(menu, u"Boot in 7s.") == EFI_UNSUPPORTED);
        assert(menu_graphics_draw(menu, &tile, 1, 0, 1, u"Boot in 7s.") == EFI_UNSUPPORTED);
        assert(requests == 5 && writes == 2);
        info.HorizontalResolution--;
        assert(menu_graphics_update_status(menu, u"Unsupported title \u263a") == EFI_UNSUPPORTED);
        tile.title = u"Unsupported title \u263a";
        assert(menu_graphics_draw(menu, &tile, 1, 0, 1, NULL) == EFI_UNSUPPORTED);
        assert(requests == 5 && writes == 2);
        assert(!menu_graphics_close(menu) && !graphics_on && mode_changes == 2);
}

static void distro_matrix(void) {
        static const struct {
                const char16_t *id;
                MenuIcon icon;
        } cases[] = {
#include "distro-map-test.h"
        };
        for (size_t i = 0; i < sizeof(cases) / sizeof(cases[0]); i++)
                assert(menu_graphics_icon_for_id(cases[i].id) == cases[i].icon);

        static const char16_t *const unknown[] = { NULL, u"", u"FEDORA", u"Ubuntu", u"arch-candidate",
                u"bazzite-fedora", u"fedoraé", u"Fedora Linux", u"generic", u"fedora_42", u"debian/unstable", u"Deepin", u"LibreNT", u"kde", u"gnome" };
        for (size_t i = 0; i < sizeof(unknown) / sizeof(unknown[0]); i++)
                assert(menu_graphics_icon_for_id(unknown[i]) == _MENU_ICON_MAX);
        char16_t long_id[8193];
        for (size_t i = 0; i < sizeof(long_id) / sizeof(long_id[0]) - 1; i++)
                long_id[i] = 'x';
        memcpy(long_id, u"fedora", 6 * sizeof(char16_t));
        long_id[sizeof(long_id) / sizeof(long_id[0]) - 1] = 0;
        assert(menu_graphics_icon_for_id(long_id) == _MENU_ICON_MAX);
        printf("PASS: %zu exact distro IDs/aliases and %zu unknown/malformed/long IDs\n",
               sizeof(cases) / sizeof(cases[0]), sizeof(unknown) / sizeof(unknown[0]) + 1);

        for (size_t scale = 1; scale <= 2; scale++) {
                size_t w = scale == 1 ? 640 : 1920;
                size_t h = scale == 1 ? 480 : 1080;
                reset(w, h, PixelBltOnly);
                MenuGraphics *menu = menu_graphics_open(1);
                assert(menu);
                MenuGraphicsTile tile = { .title = u"Distro fixture", .selected = true };
                size_t x = (w - 72 * scale) / 2;
                size_t y = (h - 384 * scale) / 2 + 124 * scale;
                uint32_t fingerprints[_MENU_ICON_MAX];
                size_t bytes = w * h * sizeof(*screen);
                Pixel *reference = malloc(bytes);
                assert(reference);
                for (int icon = 0; icon < _MENU_ICON_MAX; icon++) {
                        tile.icon = icon;
                        assert(menu_graphics_draw(menu, &tile, 1, 0, 1, NULL) == EFI_SUCCESS);
                        if (icon == 0)
                                memcpy(reference, screen, bytes);
                        uint32_t sum = 2166136261U;
                        for (size_t row = 0; row < h; row++)
                                for (size_t col = 0; col < w; col++) {
                                        size_t off = row * w + col;
                                        const Pixel *pixel = screen + off;
                                        if (row < y || row >= y + 72 * scale || col < x || col >= x + 72 * scale)
                                                assert(memcmp(pixel, reference + off, sizeof(*pixel)) == 0);
                                        else {
                                                sum = (sum ^ pixel->Red) * 16777619U;
                                                sum = (sum ^ pixel->Green) * 16777619U;
                                                sum = (sum ^ pixel->Blue) * 16777619U;
                                        }
                                }
                        for (int i = 0; i < icon; i++)
                                assert(fingerprints[i] != sum);
                        fingerprints[icon] = sum;
                }
                tile.icon = MENU_ICON_DISK;
                assert(menu_graphics_draw(menu, &tile, 1, 0, 1, NULL) == EFI_SUCCESS);
                memcpy(reference, screen, bytes);
                tile.icon = _MENU_ICON_MAX;
                assert(menu_graphics_draw(menu, &tile, 1, 0, 1, NULL) == EFI_SUCCESS);
                assert(memcmp(reference, screen, bytes) == 0);
                assert(!menu_graphics_close(menu));
                free(reference);
        }
        printf("PASS: %u badge/size renders stayed inside 72 logical pixels; all original icons distinct and invalid enums neutral\n",
               2U * _MENU_ICON_MAX);
}

int main(void) {
        failure_matrix();
        distro_matrix();
        printf("PASS: 12 GOP failure/recovery/geometry cases (allocation, console switching, presentation, unsupported glyphs)\n");
        printf("PASS: %zu byte-identical full-vs-dirty screen comparisons over 13 resolutions, 1x/2x, and all 4 GOP pixel formats\n",
               mode_matrix());
        free(screen);
        assert(!live_pool && allocations == releases);
        printf("PASS: %zu matched EFI pool allocations and releases\n", allocations);
        return 0;
}
