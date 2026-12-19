# OLED-black graphical picker for systemd-boot

The picker is intended for GOFR. It was first tested against upstream v263
and is now applied to [systemd 264~devel](https://github.com/systemd/systemd/tree/c6c5f6a6e928cc7d1e58efe0b45861cd3b495d61),
the original tip of this fork. The UEFI renderer draws a
rounded neutral-charcoal dialog over an exact `#000000` backdrop, horizontal
OS tiles, an Adwaita Blue keyboard focus outline, and four separate keycaps for Left, Right,
Enter and F4. It does not run or link GTK or libadwaita in firmware.

The outline uses [libadwaita’s dark standalone blue](https://gnome.pages.gitlab.gnome.org/libadwaita/doc/main/css-variables.html) (`#81d0ff`), rather than the blue intended for background fills.
Dialog, tile, selection and shortcut backgrounds are untinted neutral grays. Only the OS artwork and focus outline carry color. The layout follows the GNOME HIG on [typography](https://developer.gnome.org/hig/guidelines/typography.html),
[keyboard navigation](https://developer.gnome.org/hig/guidelines/keyboard.html)
and [thumbnail grids](https://developer.gnome.org/hig/patterns/containers/grid-views.html).
The help row follows the distinction between keycaps and labels in
[Adw.ShortcutLabel](https://gnome.pages.gitlab.gnome.org/libadwaita/doc/1.10/class.ShortcutLabel.html).
The small embedded raster tables are based on [GNOME Adwaita Sans 49.0](https://github.com/GNOME/adwaita-fonts/tree/49.0)
and distributed under OFL-1.1. The 33 OS badges and four system/neutral
badges are original designs with a common rounded-square app-icon plate,
layered silhouettes, gentle highlights and a shaded lower edge. The
[Yaru icon guidelines](https://github.com/ubuntu/yaru/wiki/%234-Help-for-creating-yaru-icons)
and [GNOME app-icon HIG](https://developer.gnome.org/hig/guidelines/app-icons.html)
informed the visual style; no Yaru or distro logo files, vector paths, or
brand assets were imported. The icons do not imply association or endorsement.
See [the editable originals](yaru-art.py) and [how to reproduce the atlas](#artwork).
There is no runtime download, image parsing, icon allocation or per-distro dependency.

Icons are presentation hints, **not identity or trust indicators**. A Type #2
UKI uses only the exact embedded [os-release `ID=`](https://www.freedesktop.org/software/systemd/man/latest/os-release.html),
even if its `IMAGE_ID=`, `ID_LIKE=`, or display title suggests another system.
For [Type #1](https://uapi-group.org/specifications/specs/boot_loader_specification/),
an exact, case-sensitive `sort-key` from the table below is a presentation hint.
Windows keeps systemd-boot’s autodetected entry class or the conventional
Microsoft Boot Manager path, ahead of the sort-key hint. Unrecognized Linux
entries get a penguin, unknown EFI entries a neutral disk, and utility entries
keep their own pictogram. Unsupported title glyphs continue to fall back to
text. Entry names, ordering, and boot behavior keep the normal selection policy;
a Type #1 sort key continues to affect ordering as specified by BLS.

### Recognized OS keys

The first key in each row is the primary spelling used by the fixtures.
Other spellings are exact aliases or related releases, not inferred family
matches. All 33 recognized OS identities have a distinct original
pictogram in this build. Unknown entries still use a neutral badge.

| Badge | Exact IDs or Type #1 sort keys |
| --- | --- |
| Fedora | `fedora`, `fedora-asahi-remix` |
| Ubuntu | `ubuntu` |
| Debian | `debian` |
| Arch Linux | `arch`, `archlinux` |
| openSUSE / SUSE | `opensuse`, `opensuse-microos`, `opensuse-aeon`, `opensuse-kalpa`, `sles`, `sled` |
| openSUSE Leap | `opensuse-leap` |
| openSUSE Tumbleweed | `opensuse-tumbleweed` |
| Linux Mint | `linuxmint`, `mint`, `lmde` |
| Pop!_OS | `pop`, `pop-os` |
| Manjaro | `manjaro`, `manjaro-arm` |
| EndeavourOS | `endeavouros`, `endeavour` |
| NixOS | `nixos` |
| Red Hat Enterprise Linux | `rhel`, `redhat` |
| CentOS Stream | `centos`, `centos-stream` |
| Rocky Linux | `rocky`, `rockylinux` |
| AlmaLinux | `almalinux`, `alma` |
| Gentoo | `gentoo` |
| Void Linux | `void`, `voidlinux` |
| Alpine Linux | `alpine` |
| Kali Linux | `kali`, `kali-linux` |
| SteamOS | `steamos`, `steamdeck` |
| Bazzite | `bazzite` |
| CachyOS | `cachyos` |
| Nobara | `nobara` |
| elementary OS | `elementary`, `elementaryos` |
| Zorin OS | `zorin`, `zorinos` |
| Amazon Linux | [`amzn`](https://docs.aws.amazon.com/linux/al2023/ug/ident-os-release.html) |
| Deepin | `deepin` (from [Deepin 25 base-files 25-6deepin6](https://ftp.acc.umu.se/mirror/linuxdeepin/packages/beige/pool/main/b/base-files/base-files_25-6deepin6_amd64.deb)) |
| FreeBSD | [`freebsd`](https://github.com/freebsd/freebsd-src/blob/main/libexec/rc/rc.d/os-release), Type #1 only |
| KDE Linux | [`kde-linux`](https://github.com/KDE/kde-linux/blob/master/mkosi.postinst.chroot) |
| LiberNT | [`libernt`](https://github.com/LiberNT/LiberNT), Type #1 only |
| Oracle Linux | [`ol`](https://blogs.oracle.com/linux/kvm-nested-virtualization-in-oci) |
| GNOME OS | [`org.gnome.os`](https://github.com/GNOME/gnome-build-meta/blob/master/files/os-release/os-release.sysupdate.in) |

FreeBSD and LiberNT are explicit decorations for already bootable Type #1
EFI entries. Add the listed `sort-key` to an existing entry to opt in. This
does not discover, install, chainload differently, or establish boot support for
either OS. A Linux UKI that supplies one of those two keys still uses the
generic Linux badge.

## Use in a disposable EFI VM

On the **test ESP**, enable the option in `loader/loader.conf`:

```ini
graphical-menu yes
timeout 0
```

An unattended boot follows the original timeout-zero path without
discovering GOP or allocating a graphical surface for the picker.
Hold **Space** to show the picker, use **Left/Right** to highlight an
entry, then press **Enter** to boot it. **F4** returns to the stock text
menu and retains the current selection. For a VM demo that always
shows the menu, use `timeout menu-force`.

The carousel scrolls when all entries don't fit. The focused entry's
complete label appears below the tiles. Unsupported title glyphs,
insufficient screen space, or GOP errors revert to the text menu
instead of obscuring an entry. The built-in command-line editor and
console controls still use the stock text UI. The four keycaps remain
visible during a timed countdown.

## Build and reproduce

Build this branch from a fresh checkout. The implementation remains
GPL/LGPL as applicable to the upstream
components. The embedded Adwaita Sans raster data is under OFL-1.1.
Only the systemd-boot target is needed for the VM tests:

```sh
meson setup build -Dmode=release -Dbootloader=enabled -Dauto_features=disabled -Dtests=false
ninja -C build src/boot/systemd-bootx64.efi
```

Use the normal upstream systemd build dependencies, including GCC or Clang,
binutils, Meson, Ninja, gperf, Jinja2, and pyelftools. No extra runtime
dependencies are introduced. Regenerating the optional font tables
requires Pillow and the [pinned Adwaita Sans font](https://raw.githubusercontent.com/GNOME/adwaita-fonts/49.0/sans/AdwaitaSans-Regular.ttf)
(SHA-256 `8381c33b9a44f066f2b99dba3d416a2342891e28c956a35dfd8d16ee2987e6d4`):

```sh
python3 docs/oled-picker/make-font.py AdwaitaSans-Regular.ttf docs/oled-picker/Adwaita-Sans-OFL.txt \
  > src/boot/menu-font.h
```

## Artwork

The editable vector source is `yaru-art.py`. It uses only self-contained
paths, shapes, and gradients; the per-distribution hues and motifs are
visual cues, not copied wordmarks or official icon shapes. Build-time
Inkscape and Pillow rasterize the source into a 72 logical pixel palette
and row-span atlas. The runtime blits trusted compiled spans into the
existing panel; it never opens files or interprets an external icon format.

To regenerate with Inkscape 1.4 and Pillow 12:

```sh
python3 docs/oled-picker/make-yaru-icons.py
# Optional: also write editable standalone vectors:
python3 docs/oled-picker/make-yaru-icons.py --svg-out exported-icons
```

The vectors and the compiled atlas are supplied with the source patch.
The generated receipt is used for byte-for-byte focused/unfocused
framebuffer comparisons at 1× and 2×. The unattended path still does
not touch GOP, open the graphical menu, or process any icon spans.

## Verified firmware tests

This branch ships source only. Build the EFI above and run it only in
a disposable VM unless you have separately validated a deployment for
your firmware and signing policy.

```sh
python3 docs/oled-picker/run-ovmf.py --efi build/src/boot/systemd-bootx64.efi \
  --ovmf-code /usr/share/OVMF/OVMF_CODE_4M.fd \
  --ovmf-vars /usr/share/OVMF/OVMF_VARS_4M.fd --out ovmf-evidence
```

The tests require QEMU, matching OVMF CODE/VARS files, GCC, GNU binutils,
dosfstools, mtools, and Pillow. They use temporary FAT disks, private OVMF
variable stores, and mock EFI fixtures. It writes captures and fixture debug
output to the requested output directory. See the [verified test result list](test-summary.txt).
Framebuffer checks use QEMU 10.0.13 (TCG) and OVMF 2025.02.
They check the exact `#000000` backdrop, untinted panels and tiles, and the
navigation outline changing from neutral gray to `#81d0ff` only on the
selected tile. Labels and boot payloads in the tests are isolated EFI fixtures,
not running operating systems. Secure Boot tests use disposable guest keys;
physical firmware, production trust, OLED power and boot times are not measured.

### Rendering stress and fallback checks

A normal countdown tick redraws only the 20-row (logical pixel) status strip,
rather than the 384-row panel. If the partial GOP transfer fails, the picker
retries the full buffered panel. If presentation is still unavailable or the
firmware changes geometry while the picker is open, the existing text
fallback applies. These optimizations are only for the visible picker.

For ASan/UBSan coverage of the actual renderer with mock EFI Boot Services
and GOP, run the following after configuring a build with bootloader support:

```sh
sh docs/oled-picker/test-gop.sh build
```

This uses GCC or Clang with the address and undefined-behavior sanitizer
runtimes and a linker supporting `--wrap`. A traced environment may not allow
LeakSanitizer; use `ASAN_OPTIONS=detect_leaks=0` there. The mock separately
asserts each successful EFI pool allocation is released.

Run the VM command above again with `--stress-only` and a different output
directory to test multiple real OVMF video modes, sustained keyboard input,
countdown redraws and text-mode recovery. Use the same suite on an earlier graphical build to compare common behavior or pixel regions.

Use `--icons-only` with the same VM command to check the distro badge
catalogue: both compact and normal Type #1 carousels, the 2x layout,
embedded Type #2 identity precedence, false titles, a Windows-path
override, long fields and held input. Captures and extracted badge tiles are written
to the test output directory. Original icon pixels are compared against the generated asset receipt,
not just checked for presence. The optional host test also checks exact
ID lookups and confirms every icon stays within its badge at both scales.

The optional `--secure-only` suite uses an **OVMF Secure Boot CODE image**
(e.g. `OVMF_CODE_4M.secboot.fd`), a matching blank VARS template, OpenSSL,
`virt-fw-vars`, `sbsign`, and `sbverify`. It generates short-lived test
keys inside its private temporary directory and enrolls them only into
copies of the guest VARS file. The output directory does not receive
any keys. This exercises the signed loader and signed EFI fixture with
firmware Secure Boot enabled, not an operating system or a production
signing chain. Never point a firmware test command at a host device.
