#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Convert original vector icons to a tiny compiled palette/span atlas, no on-EFI image parser."""
import argparse
import concurrent.futures
import hashlib
import itertools
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile

from PIL import Image

HERE = Path(__file__).resolve().parent
ART = runpy.run_path(str(HERE/"yaru-art.py"))["ART"]
SIDE = 72
PLATE = "M22 4h28c10 0 17 7 17 17v29c0 10-7 16-17 16H22C12 66 5 60 5 50V21C5 11 12 4 22 4Z"

def build_svg(data):
    hi,low,ink,accent,mark=data
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="72" height="72" viewBox="0 0 72 72">
<metadata>SPDX-License-Identifier: LGPL-2.1-or-later; original OLED picker artwork</metadata>
<defs>
 <linearGradient id="plate" x2="0" y2="1" gradientUnits="objectBoundingBox"><stop stop-color="#{hi}"/><stop offset="1" stop-color="#{low}"/></linearGradient>
 <linearGradient id="ink" x2="0" y2="1" gradientUnits="objectBoundingBox"><stop stop-color="#fffdfb"/><stop offset="1" stop-color="#{ink}"/></linearGradient>
 <linearGradient id="accent" x2="1" y2="1" gradientUnits="objectBoundingBox"><stop stop-color="#{accent}"/><stop offset="1" stop-color="#{ink}"/></linearGradient>
 <linearGradient id="shade" x2="0" y2="1" gradientUnits="objectBoundingBox"><stop stop-color="#151922" stop-opacity=".38"/><stop offset="1" stop-color="#08121c" stop-opacity=".50"/></linearGradient>
</defs>
<path d="{PLATE}" fill="#0a0c11" opacity=".28" transform="translate(0 3)"/>
<path d="{PLATE}" fill="#{low}" transform="translate(0 1.5)"/>
<path d="{PLATE}" fill="url(#plate)" stroke="#ffffff" stroke-opacity=".21" stroke-width=".75"/>
<path d="M22 5.4h28c8.1 0 14.2 5.5 15.5 13.2M6.5 18.6C7.8 10.9 13.9 5.4 22 5.4Z" fill="none" stroke="#fff" stroke-opacity=".13" stroke-width="1"/>
<path d="M9 56c2.8 5.8 8.7 8.1 14 8.1h26c5.4 0 11.2-2.3 14-8.1" fill="none" stroke="#12151c" stroke-opacity=".23" stroke-width="1.2"/>
{mark}
</svg>
'''

def words(c):
    return f"UINT32_C(0x{c[3]:02x}{c[0]:02x}{c[1]:02x}{c[2]:02x})"

def render(task):
    name,data,tmp=task
    nick=name.lower()
    src,dst=tmp/f"{nick}.svg",tmp/f"{nick}.png"
    src.write_text(build_svg(data))
    profile=tmp/f"{nick}-inkscape"
    profile.mkdir()
    subprocess.run(["inkscape",str(src),"--export-area-page",f"--export-width={SIDE}",
                    f"--export-filename={dst}"],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                   env={**os.environ,"INKSCAPE_PROFILE_DIR":str(profile)})
    with Image.open(dst) as src_im:
        assert src_im.size == (SIDE,SIDE)
        rgba=src_im.convert("RGBA")
        assert rgba.getchannel("A").getbbox() == (4,3,68,69)
        quant=rgba.quantize(colors=128,method=Image.Quantize.FASTOCTREE,dither=Image.Dither.NONE)
        colors=list(quant.convert("RGBA").get_flattened_data())
    # Use one transparent palette entry; its RGB is irrelevant.
    colors=[c if c[3] else (0,0,0,0) for c in colors]
    entries=list(dict.fromkeys(colors))
    assert len(entries) <= 128
    palette={c:i for i,c in enumerate(entries)}
    runs=[]
    for y in range(SIDE):
        for color,group in itertools.groupby(colors[y*SIDE:(y+1)*SIDE]):
            n=sum(1 for _ in group)
            assert 1 <= n <= SIDE
            runs.append((n << 8) | palette[color])

    def composite(bg):
        vals=bytearray()
        for r,g,b,a in colors:
            vals.extend(((r*a+bg*(255-a)+127)//255,
                         (g*a+bg*(255-a)+127)//255,
                         (b*a+bg*(255-a)+127)//255))
        return hashlib.sha256(vals).hexdigest()

    data=f"static const uint32_t palette_{nick}[] = {{\n"
    for i in range(0,len(entries),6):
        data+="        "+", ".join(words(c) for c in entries[i:i+6])+",\n"
    data+=f"}};\nstatic const uint16_t spans_{nick}[] = {{\n"
    for i in range(0,len(runs),14):
        data+="        "+", ".join(f"0x{r:04x}" for r in runs[i:i+14])+",\n"
    data+="};\n"
    return name,data,{"idle":composite(47),"focused":composite(65),"palette":len(entries),"spans":len(runs)}

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--svg-out", type=Path, help="Also export editable standalone SVGs to this directory")
opts = parser.parse_args()
if opts.svg_out:
    opts.svg_out.mkdir(parents=True,exist_ok=True)
    for name,data in ART.items():
        (opts.svg_out/f"{name.lower()}.svg").write_text(build_svg(data))

with tempfile.TemporaryDirectory(prefix="sd-boot-yaru-art-") as td:
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        outputs=list(pool.map(render,((name,data,Path(td)) for name,data in ART.items())))

h="""/* SPDX-License-Identifier: LGPL-2.1-or-later */
/* Generated from our original docs/oled-picker/yaru-art.py vectors. */
#pragma once

typedef struct {
        const uint32_t *palette;
        const uint16_t *spans;
        size_t n_spans;
} YaruRaster;

"""
h+="\n".join(data for _,data,_ in outputs)
h+="\nstatic const YaruRaster yaru_rasters[_MENU_ICON_MAX] = {\n"
h+="".join(f"        [MENU_ICON_{name}] = {{ palette_{name.lower()}, spans_{name.lower()}, ELEMENTSOF(spans_{name.lower()}) }},\n" for name,_,_ in outputs)
h+="};\n"
(HERE/"../../src/boot/menu-yaru-rasters.h").write_text(h)
(HERE/"yaru-pixel-receipts.json").write_text(json.dumps({name:receipt for name,_,receipt in outputs},indent=2)+"\n")
