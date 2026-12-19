/* SPDX-License-Identifier: LGPL-2.1-or-later */
/* Disposable x86-64 QEMU EFI test app; never installed into the host boot path. */
#include <stddef.h>
#include <stdint.h>
#include <uchar.h>

typedef uint64_t Status;
typedef struct { uint32_t hi; uint16_t mid, lo; uint8_t tail[8]; } Guid;
typedef Status (__attribute__((ms_abi)) *GetVar)(const char16_t*, const Guid*, uint32_t*, size_t*, void*);
typedef Status (__attribute__((ms_abi)) *SetVar)(const char16_t*, const Guid*, uint32_t, size_t, const void*);

typedef struct Runtime {
        uint8_t header_and_earlier[72];
        GetVar get_variable;
        void *get_next_variable_name;
        SetVar set_variable;
} Runtime;

typedef struct System {
        uint8_t header_and_console[88];
        Runtime *runtime;
} System;

static const Guid loader = { 0x4a67b082, 0x0a4c, 0x41cf, {0xb6, 0xc7, 0x44, 0x0b, 0x29, 0xbb, 0x8c, 0x4f} };
static const Guid global = { 0x8be4df61, 0x93ca, 0x11d2, {0xaa, 0x0d, 0x00, 0xe0, 0x98, 0x03, 0x2b, 0x8c} };
static int anchor;
static int *volatile relocation = &anchor;

static void print(const char *s) {
        for (; *s; s++)
                __asm__ volatile ("outb %0, $0xe9" : : "a" (*s));
}

static void print16(const char16_t *s) {
        for (; *s; s++) {
                unsigned char c = *s < 128 ? (unsigned char) *s : '?';
                __asm__ volatile ("outb %0, $0xe9" : : "a" (c));
        }
}

static void var(Runtime *runtime, const char *label, const char16_t *key) {
        char16_t value[160] = {0};
        size_t size = sizeof(value) - sizeof(char16_t);
        print(label);
        if (runtime->get_variable(key, &loader, NULL, &size, value) == 0)
                print16(value);
        else
                print("<absent>");
        print("\n");
}

__attribute__((ms_abi)) Status entry(void *image, System *st) {
        (void) image;
        *relocation = 1;
        print("FIXTURE:" PAYLOAD "\n");
        var(st->runtime, "SELECTED:", u"LoaderEntrySelected");
        var(st->runtime, "ONESHOT:", u"LoaderEntryOneShot");
        var(st->runtime, "BOOTCOUNT:", u"LoaderBootCountPath");
        var(st->runtime, "MENUTIME:", u"LoaderTimeMenuUSec");
        uint8_t secure = 0;
        size_t size = sizeof(secure);
        if (st->runtime->get_variable(u"SecureBoot", &global, NULL, &size, &secure) == 0 &&
            size == sizeof(secure))
                print(secure == 1 ? "SECUREBOOT:1\n" : "SECUREBOOT:0\n");
        else
                print("SECUREBOOT:<absent>\n");
#ifdef SEED
        /* Standard loader interface, under a disposable QEMU variable store only. */
        static const char16_t next[] = u"trial.conf";
        if (st->runtime->set_variable(u"LoaderEntryOneShot", &loader, 7, sizeof next, next) != 0)
                print("SEED:ERROR\n");
        else
                print("SEED:OK\n");
#endif
        __asm__ volatile ("outl %0, %w1" : : "a" (16), "Nd" ((uint16_t) 0xf4));
        return 0;
}
