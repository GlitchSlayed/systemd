#!/bin/sh
# SPDX-License-Identifier: LGPL-2.1-or-later
# Compile the same C renderer as a host object; run it against a mock EFI GOP.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
root=$(CDPATH= cd -- "$here/../.." && pwd)
build=${1:-"$root/build"}
test -f "$build/src/boot/efi-config.h"
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT HUP INT TERM

python3 - "$here/distro-fixtures.json" > "$out/distro-map-test.h" <<'PYTEST'
import json
import re
import sys
from pathlib import Path
data = json.loads(Path(sys.argv[1]).read_text())
seen = set()
for row in data:
    icon = row["icon"]
    assert re.fullmatch("[A-Z]+", icon)
    for identity in row["ids"]:
        assert re.fullmatch("[a-z0-9._-]+", identity)
        assert identity not in seen
        seen.add(identity)
        print(f'{{ u"{identity}", MENU_ICON_{icon} }},')
PYTEST

common="-std=gnu17 -O1 -g -fno-omit-frame-pointer -fsanitize=address,undefined -fno-sanitize-recover=all"
# Use both hosted (test) and freestanding, short-wchar (renderer) translation units.
${CC:-cc} $common -DSD_BOOT=1 -ffreestanding -fshort-wchar \
    -I"$build" -I"$root/src/boot" -I"$root/src/fundamental" \
    -include "$build/src/boot/efi-config.h" -c "$root/src/boot/menu-graphics.c" -o "$out/renderer.o"
${CC:-cc} $common -DSD_BOOT=0 -I"$out" -I"$build" -I"$root/src/boot" -I"$root/src/fundamental" \
    -include "$build/config.h" "$here/test-gop.c" "$out/renderer.o" -Wl,--wrap=free -o "$out/test-gop"
ASAN_OPTIONS=${ASAN_OPTIONS:-detect_leaks=1} "$out/test-gop"
