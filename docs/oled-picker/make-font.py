#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Rasterize the pinned OFL-licensed Adwaita Sans into compact EFI masks."""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

font_source, license_source = map(Path, sys.argv[1:])
base = ImageFont.truetype(str(font_source), 16)
heading = ImageFont.truetype(str(font_source), 28)
if any(a.get("name") == b"Weight" for a in heading.get_variation_axes()):
    axes = heading.get_variation_axes()
    heading.set_variation_by_axes([660 if a["name"] == b"Weight" else a["default"] for a in axes])

def rows(image):
    width, height = image.size
    for y in range(height):
        values = [(image.getpixel((x, y))*15+127)//255 for x in range(width)]
        if len(values) % 2:
            values.append(0)
        values = [values[i]*16+values[i+1] for i in range(0,len(values),2)]
        while values and values[-1] == 0:
            values.pop()
        if values:
            yield f"        [{y:2}] = {{ "+", ".join(f"0x{v:02x}" for v in values)+" },"

print("/* SPDX-License-Identifier: OFL-1.1 */")
print("/* Picker Sans: raster subset generated from GNOME Adwaita Sans 49.0.\n *")
for line in license_source.read_text().splitlines():
    print(" *" + (" " + line.rstrip() if line.strip() else ""))
print(" */\n#pragma once\n")
print("enum { FONT_HEIGHT = 20, FONT_STRIDE = 9 };")
advances, masks = [], []
for ch in range(32,127):
    char = chr(ch)
    mask = Image.new("L",(18,20))
    ImageDraw.Draw(mask).text((0,16),char,255,font=base,anchor="ls")
    advances.append(max(4,min(18,int(base.getlength(char)+.5))))
    masks.append(mask)

print("static const uint8_t font_advance[] = {")
for off in range(0,95,16):
    print("        " + ", ".join(map(str,advances[off:off+16])) + ",")
print("};\n\nstatic const uint8_t font_pixels[][FONT_HEIGHT][FONT_STRIDE] = {")
for ch,mask in enumerate(masks,32):
    print(f"        [{ch} - ' '] = {{")
    for row in rows(mask):
        print("        "+row)
    print("        },")
print("};")

title = "Choose a startup disk"
w = round(heading.getlength(title)) + 1
mask = Image.new("L",(w,36))
ImageDraw.Draw(mask).text((0,29),title,255,font=heading,anchor="ls")
print(f"\nenum {{ HEADING_WIDTH = {w}, HEADING_HEIGHT = 36, HEADING_STRIDE = {(w+1)//2} }};")
print("static const uint8_t heading_pixels[HEADING_HEIGHT][HEADING_STRIDE] = {")
for row in rows(mask):
    print(row)
print("};")
