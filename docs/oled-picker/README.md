# OLED-black graphical picker for systemd-boot

The picker is intended for GOFR. It was first tested against upstream v263
and is now applied to [systemd 264~devel](https://github.com/systemd/systemd/tree/c6c5f6a6e928cc7d1e58efe0b45861cd3b495d61),
the original tip of this fork. The UEFI renderer draws a
rounded neutral-charcoal dialog over an exact `#000000` backdrop, horizontal
OS tiles, a warm orange keyboard focus outline, and four separate keycaps for Left, Right,
Enter and F4. It does not run or link GTK or libadwaita in firmware.

The single orange focus accent is inspired by [Canonical’s Ubuntu colors](https://design.ubuntu.com/brand/colour-palette).
Dialog, tile, selection and shortcut backgrounds are untinted neutral grays. Only the OS artwork and focus outline carry color. The layout follows the GNOME HIG on [typography](https://developer.gnome.org/hig/guidelines/typography.html),
[keyboard navigation](https://developer.gnome.org/hig/guidelines/keyboard.html)
and [thumbnail grids](https://developer.gnome.org/hig/patterns/containers/grid-views.html).
The help row follows the distinction between keycaps and labels in
[Adw.ShortcutLabel](https://gnome.pages.gitlab.gnome.org/libadwaita/doc/1.10/class.ShortcutLabel.html).
The small embedded raster tables are based on [GNOME Adwaita Sans 49.0](https://github.com/GNOME/adwaita-fonts/tree/49.0)
and distributed under OFL-1.1. The Fedora letter tile, Ubuntu orbit, Windows-style window pane, Linux penguin,
neutral disk and utility pictograms are original firmware primitives. They do
not copy official OS artwork or imply any endorsement.

Icons are presentation hints, **not identity or trust indicators**. A Type #2
image uses the embedded os-release `ID=` where present. A Type #1 entry can
use an exact `sort-key fedora` or `sort-key ubuntu`. Windows uses systemd-boot’s
autodetected entry class or the conventional Microsoft Boot Manager path.
The renderer does not infer an OS from the visible title. Unrecognized Linux
entries get a penguin, unknown EFI entries a neutral disk, and utility entries
keep their own pictogram. Entry names, ordering, and boot behavior remain
controlled by the unmodified selection policy.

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
All 16 checks passed with QEMU 10.0.13 (TCG) and OVMF 2025.02. Framebuffer pixel checks prove the actual captured backdrop is RGB (0, 0, 0)
and panel/tile/keycap fills are grayscale at 1280×800 and 640×480. This is not
a physical display or power measurement. The named Fedora and Windows
entries are fixtures, not running operating systems. Physical firmware,
Secure Boot, and boot times were not tested.
