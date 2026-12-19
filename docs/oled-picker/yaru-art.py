# SPDX-License-Identifier: LGPL-2.1-or-later
"""Original compact glyphs for the boot picker's common rounded-square app-icon grid.
Use familiar distro colors and concepts, not official logomarks or copied paths."""

def path(d, fill="url(#ink)", opacity=1):
    return f'<path d="{d}" fill="{fill}" opacity="{opacity}"/>'

def line(d, color="url(#ink)", width=4, opacity=1):
    return (f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}" opacity="{opacity}" '
            'stroke-linecap="round" stroke-linejoin="round"/>')

def disc(x,y,r,fill="url(#ink)",opacity=1):
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill}" opacity="{opacity}"/>'

def box(x,y,w,h,r,fill="url(#ink)",opacity=1):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" opacity="{opacity}"/>'

def turn(a,geom): return f'<g transform="rotate({a} 36 34)">{geom}</g>'

INK, ACCENT, SHADE = "url(#ink)", "url(#accent)", "url(#shade)"

# Each entry specifies top and bottom material, readable principal ink and a secondary hue.
ART = {
    "FEDORA": ("4485d4","24549b","d9efff","81c7ff",
        path("M27 53c-4 0-7-2-8-5 4 2 8 2 10-2l4-14H23l2-4h9l2-7c2-7 7-10 12-8 4 1 6 4 6 7l-5 2c0-3-2-4-4-3-2 1-3 4-4 9h10l-1 4H40l-4 14c-1 4-4 7-9 7Z",SHADE)
        +path("M27 51c-4 0-7-2-8-5 4 2 8 2 10-2l4-14H23l2-4h9l2-7c2-7 7-10 12-8 4 1 6 4 6 7l-5 2c0-3-2-4-4-3-2 1-3 4-4 9h10l-1 4H40l-4 14c-1 4-4 7-9 7Z")
        +disc(49,43,4,ACCENT)+disc(50,41,1.2,"#f2fbff",.75)),
    "UBUNTU": ("ec782d","bc3a23","fff4e4","ffd596",
        line("M19 40a19 19 0 0 0 30 9m5-13a19 19 0 0 0-13-19m-10 0a19 19 0 0 0-13 13",SHADE,5.5)
        +line("M19 38a19 19 0 0 0 30 9m5-13a19 19 0 0 0-13-19m-10 0a19 19 0 0 0-13 13",INK,4.5)
        +disc(36,33,9,ACCENT)+disc(49,17,4,INK)+disc(21,46,3.5,INK)+disc(55,42,2.5,ACCENT)),
    "WINDOWS": ("6cb1ef","2865b4","e3f4ff","b5e2ff",
        ''.join(box(x,y+1,w,h,2.4,SHADE)+box(x,y,w,h,2.4,c)
                for x,y,w,h,c in [(18,17,17,17,INK),(38,16,16,16,ACCENT),
                                   (18,37,17,17,ACCENT),(38,35,16,17,INK)])),
    "LINUX": ("535d66","30363e","f3f6fa","f7b457",
        path("M16 45c3-5 6-8 9-9V28c0-9 4-15 11-15s11 6 11 15v8c4 1 7 4 9 9l-7 3c-3 8-22 8-26 0Z","#222832")
        +path("M36 33c8 0 12 6 12 11 0 6-5 8-12 8s-12-2-12-8c0-5 4-11 12-11Z")
        +disc(31,26,3,"#edf1fa")+disc(41,26,3,"#edf1fa")+disc(32,26,1.2,"#27313c")
        +disc(40,26,1.2,"#27313c")+path("M31 31h10l-5 5Z",ACCENT)
        +box(21,49,10,5,2.5,ACCENT)+box(41,49,10,5,2.5,ACCENT)),
    "DISK": ("626871","383d45","edf0f5","aab5c2",
        box(16,23,41,29,5,"#212832",.48)+path("M24 17h24l8 9H16Z",ACCENT)
        +box(16,25,40,24,5,INK)+box(20,30,32,13,3,"#484f5a")
        +disc(25,36,2,ACCENT)+line("M38 37h9",ACCENT,1.8)+line("M22 27h28","#ffffff",1,.35)),
    "TOOL": ("647181","394652","edf2fb","b8d1e8",
        line("M18 20h37M18 34h37M18 48h37",SHADE,4)
        +line("M18 19h37M18 33h37M18 47h37",ACCENT,2.8)
        +box(24,14,9,10,3,INK)+box(41,28,9,10,3,INK)+box(29,42,9,10,3,INK)),
    "DEBIAN": ("c75c82","8b2353","fff0f7","ffb8d7",
        path("M20 44c-5-14 3-26 17-27 10-1 18 5 19 14 1 10-7 17-16 17-8 0-13-4-13-10 0-5 4-8 9-8 4 0 7 3 7 6-2-2-5-2-7-1-2 1-1 4 2 5 6 2 12-3 11-9-1-5-6-8-12-7-10 1-14 12-9 21 4 7 12 10 22 8-12 6-25 1-30-9Z",SHADE)
        +path("M20 42c-5-14 3-26 17-27 10-1 18 5 19 14 1 10-7 17-16 17-8 0-13-4-13-10 0-5 4-8 9-8 4 0 7 3 7 6-2-2-5-2-7-1-2 1-1 4 2 5 6 2 12-3 11-9-1-5-6-8-12-7-10 1-14 12-9 21 4 7 12 10 22 8-12 6-25 1-30-9Z")
        +line("M21 27c3-5 7-8 12-9",ACCENT,1.6)),
    "ARCH": ("47bbe1","176691","ecfbff","a2e7fb",
        path("M16 51 35 14 57 51 45 47 36 34 29 48Z",SHADE)
        +path("M15 49 35 12 37 33 28 46Z")
        +path("M35 12 57 49 45 45 37 33Z",ACCENT)
        +path("m35 37 7 10-14 3Z","#d4f0fb",.64)+line("M24 34 35 13","#ffffff",1.4,.45)),
    "SUSE": ("72b65b","326941","f0ffe0","bce886",
        path("M18 40c0-10 7-18 21-19l11-4 7 7-5 14-15 3c-5 8-17 11-24 7-4-3-4-8 0-11 5-3 11 2 8 6-2 2-5 1-5-1 0 3 5 4 8 0Z",SHADE)
        +path("M18 38c0-10 7-18 21-19l11-4 7 7-5 14-15 3c-5 8-17 11-24 7-4-3-4-8 0-11 5-3 11 2 8 6-2 2-5 1-5-1 0 3 5 4 8 0Z")
        +disc(46,25,5,ACCENT)+disc(47,25,2.3,"#355740")+line("M23 34c3-6 9-9 14-10",ACCENT,2)),
    "LEAP": ("8bb65f","476e3e","f9ffeb","e4f4a9",
        path("M16 49h14v-9h10V29h13v23H16Z",SHADE)
        +path("M15 46h15v-9h10V26h14v23H15Z",INK)
        +path("M30 37h10V26h14v6H45v11H34v6h-4Z",ACCENT)
        +line("M20 33 40 16m-8 0h8v8",ACCENT,3)),
    "TUMBLEWEED": ("65c28e","2e7250","f0ffee","c8fa9b",
        line("M21 24a18 18 0 1 1-3 15m3-20v7h8",SHADE,6)
        +line("M21 22a18 18 0 1 1-3 15m3-20v7h8",INK,4.5)
        +path("M24 38q9-13 25-11-4 16-20 15l-6 7-2-2 8-10Z",ACCENT)
        +line("M29 38q9-3 16-9","#54825a",1.5)),
    "MINT": ("8bbf9a","367961","f5fff1","9eebae",
        path("M19 45c0-13 8-23 24-25l7-7c3 6 6 15 3 25-2 12-9 16-20 15l-8 3-5-3Z",SHADE)
        +path("M21 48c2-10 6-15 13-19L52 17c3 14-1 27-9 31-8 5-16 3-22 0Z")
        +path("M18 44c-4-9-2-15 0-21 10 3 18 8 20 18-6 4-13 6-20 3Z",ACCENT)
        +line("M18 53q15-15 27-23m-14 9-9-5","#3a895f",2.3)),
    "POP": ("56beca","176c86","e7fbff","ffe594",
        path("M26 43l-5 4 1-10 6-4c0-11 7-17 8-19 4 2 11 8 11 19l5 4 1 10-6-4-7 5h-6Z",SHADE)
        +path("M26 41l-5 4 1-10 6-4c0-11 7-17 8-19 4 2 11 8 11 19l5 4 1 10-6-4-7 5h-6Z")
        +path("M35 45h5l-3 9-4-9Z",ACCENT)+disc(37,28,5,"#367e94")
        +disc(36,27,2,ACCENT)+disc(50,19,2,ACCENT)+disc(20,22,2,ACCENT)),
    "MANJARO": ("55b89e","227662","eafff4","a4efc9",
        path("M16 31 25 26l6 3v22H16ZM30 22l10-6 6 4v31H30Zm15 9 7-4 5 3v21H45Z",SHADE)
        +path("M16 29 25 24l5 3v22H16Zm15-9 9-6 5 4v31H31Zm15 9 6-4 5 3v21H46Z")
        +path("M25 24l5 3v22h-5Zm15-10 5 4v31h-5Zm12 11 5 3v21h-5Z",ACCENT)
        +line("M19 39h3m12-9h3m-3 7h3m12 2h2","#438a71",1.8)),
    "ENDEAVOUR": ("8972cf","4b3185","fcf1ff","efabd8",
        path("M16 46c9 2 17 0 22-7 4-6 7-14 18-22-6 11-5 21-7 28-2 7-13 10-29 9Z",SHADE)
        +path("M16 44c10 2 18 0 22-7 4-6 7-14 18-22-6 11-5 21-7 28-3 8-14 9-29 9Z")
        +path("M16 44c10 2 18 0 22-7-4 9-11 12-18 15Z",ACCENT)
        +path("M27 15l2.3 5.6L35 23l-5.7 2.3L27 31l-2.3-5.7L19 23l5.7-2.4Z",ACCENT)
        +disc(17,34,1.8,INK)),
    "NIX": ("628cce","315587","f0faff","a7e2ff",
        ''.join(turn(60*i,line("M36 34v-18m0 7-4-3m4 3 4-3",SHADE,4.7)) for i in range(6))
        +''.join(turn(60*i,line("M36 33V15m0 7-4-3m4 3 4-3",INK if i%2 else ACCENT,3)) for i in range(6))
        +path("M36 28l5 3v5l-5 3-5-3v-5Z","#e5f7ff")),
    "RHEL": ("cb5865","852938","fff0f0","ffa4a0",
        box(17,18,38,35,7,SHADE)+box(17,16,38,35,7,INK)
        +box(21,21,30,10,3,"#8f3945")+box(21,36,30,10,3,"#8f3945")
        +disc(45,26,2,ACCENT)+disc(45,41,2,ACCENT)
        +line("M25 25h11m-11 3h7m-7 12h11m-11 3h7","#ffe0de",1.4)),
    "CENTOS": ("9d7da9","584060","fff3ff","e7b3f1",
        path("M36 13 55 33 36 54 17 33Z",SHADE)
        +path("M36 11 55 31 36 52 17 31Z","#ecd2f9")
        +path("M36 14l8 9-8 8-8-8Z","#b5ddaa")
        +path("M52 31l-8 9-8-9 8-8Z","#f3bd8c")
        +path("M36 48l-8-9 8-8 8 9Z","#8dc9e8")
        +path("M20 31l8-8 8 8-8 8Z","#c991d9")
        +path("M36 25l6 6-6 6-6-6Z",INK)),
    "ROCKY": ("65bda5","257864","f2fff5","e1efa5",
        disc(45,22,7,ACCENT)+path("M15 49l14-19 7 7 10-6 12 18Z",SHADE)
        +path("M15 47l14-19 7 7 10-6 12 18Z")
        +path("M29 28l7 7-5 4-3 8H15Z","#a5dbcf")
        +path("M46 29l12 18H34Z","#d3f7e8")+line("M22 52h28",ACCENT,2)),
    "ALMA": ("65aeca","297287","fff2db","ffc27e",
        path("M21 40q-7-13 12-20l-2 8q-3 7-10 12Z","#a8e3ee")
        +path("M30 48q-8-8 2-16 4 8 4 13-1 5-6 3Z")
        +path("M37 38q0-14 17-17-3 13-14 20Z",ACCENT)
        +path("M39 45q10-9 16-8-4 11-16 13Z","#a5dfbb")
        +path("M17 46q10 6 19 7 7 0 14-4-3 7-15 8-13-1-18-11Z",SHADE)),
    "GENTOO": ("a586d0","64468d","fff2ff","dec7ff",
        path("M43 15c-12-5-23 4-24 15-1 7 2 16 10 20 8 4 19 0 23-7l3-11H37v6h10c-3 6-9 7-14 5-6-3-8-9-6-14 2-6 8-8 15-5l3 2 4-6Z",SHADE)
        +path("M43 13c-12-5-23 4-24 15-1 7 2 16 10 20 8 4 19 0 23-7l3-11H37v6h10c-3 6-9 7-14 5-6-3-8-9-6-14 2-6 8-8 15-5l3 2 4-6Z")
        +disc(47,20,2,ACCENT)+line("M22 25q3-8 11-10","#ffffff",1.3,.45)),
    "VOID": ("62a88e","305c4e","e8fff1","9cdbb6",
        line("M22 22a17 17 0 1 0 28 16m-2-14a14 14 0 0 0-15-6",SHADE,6)
        +line("M22 20a17 17 0 1 0 28 16m-2-14a14 14 0 0 0-15-6",INK,5)
        +line("M29 35h14",ACCENT,3)+disc(34,15,2,ACCENT)),
    "ALPINE": ("739cbf","345b81","f5fcff","b7e9ff",
        path("M15 48l14-29 9 12 7-10 12 28Z",SHADE)+path("M15 46l14-29 9 12 7-10 12 28Z")
        +path("M29 17l9 12-9 17h-7l4-10-6 2Z",ACCENT)
        +path("M45 19l12 28H33l9-10-6 2Z","#d4efff")
        +line("M20 51h33",ACCENT,2)),
    "KALI": ("518bd2","245289","f0f8ff","99ddff",
        path("M18 48c2-10 10-15 19-18l-3-5 10 1 10-10-2 9 6 3-10 5 6 7-7-2-6 7-2-5c-10 1-16 7-18 11Z",SHADE)
        +path("M18 46c2-10 10-15 19-18l-3-5 10 1 10-10-2 9 6 3-10 5 6 7-7-2-6 7-2-5c-10 1-16 7-18 11Z")
        +disc(48,28,2.1,"#236a9e")+path("M16 31q8-13 17-12l2-6-9 5q-8 3-10 13Z",ACCENT)),
    "STEAMOS": ("658eb6","304763","ecf9ff","99e3f5",
        disc(36,35,21,SHADE)+disc(36,33,20,"#2b405b")+line("M22 18a20 20 0 0 1 31 11",ACCENT,3)
        +line("M19 37a19 19 0 0 0 31 10",INK,2.8)
        +line("M25 34h13m-6-6v12",INK,3)+disc(44,28,3,ACCENT)+disc(49,36,2.5,INK)),
    "BAZZITE": ("8e7ee0","4b3f94","f7f2ff","debaff",
        path("M17 41l5-12c2-4 6-5 9-3l6 3 5-3c4-2 8 0 9 3l5 12c2 7-3 10-7 7l-8-6h-9l-7 6c-5 4-10 0-8-7Z",SHADE)
        +path("M17 39l5-12c2-4 6-5 9-3l6 3 5-3c4-2 8 0 9 3l5 12c2 7-3 10-7 7l-8-6h-9l-7 6c-5 4-10 0-8-7Z")
        +line("M25 33h8m-4-4v8","#6851a8",2.8)+disc(44,31,2.4,"#8e66c6")+disc(47,37,2,"#8e66c6")
        +path("M49 14l2 3 4 1-4 2-2 4-1-4-4-2 4-1Z",ACCENT)),
    "CACHY": ("61bbdf","23659d","ecfaff","a7e5ff",
        path("M16 23h23l-3 5H15Zm-2 11h22l-3 5H12Zm6 11h20l-3 5H18Z",ACCENT)
        +path("M39 18h10l12 16-14 16H36l14-16Z",SHADE)
        +path("M39 16h10l12 16-14 16H36l14-16Z")),
    "NOBARA": ("a88b6e","6f503d","fff7e9","ffe293",
        path("M36 15l6 12 14 2-10 10 3 14-13-7-13 7 3-14-10-10 14-2Z",SHADE)
        +path("M36 13l6 12 14 2-10 10 3 14-13-7-13 7 3-14-10-10 14-2Z",ACCENT)
        +path("M36 13v19l13 19-13-7-13 7 13-19-20-5 14-2Z",INK)
        +disc(54,19,2,INK)+disc(19,46,1.8,ACCENT)),
    "ELEMENTARY": ("80b5dd","447aa9","f3fbff","bdeaff",
        path("M18 43c2-15 16-22 28-16 8 4 10 12 10 17Z",SHADE)
        +path("M19 41c3-14 16-21 27-15 7 4 9 11 9 15Z")
        +path("M21 40q10-10 21-9 7 1 13 10Z",ACCENT)
        +line("M16 45h42m-36 6h30",INK,2.5)
        +path("M36 14l2 4 4 2-4 2-2 4-2-4-4-2 4-2Z",ACCENT)),
    "ZORIN": ("5f9de7","2a57a0","f4fbff","a4e3ff",
        path("M18 19h35l-7 9H31l-9 8h-8l16-15H18Zm17 22h22l-4 10H17l6-8h9Z",SHADE)
        +path("M18 17h35l-7 9H31l-9 8h-8l16-15H18Zm17 22h22l-4 10H17l6-8h9Z")
        +path("M47 26 34 38h-9l12-12Z",ACCENT)
        +line("M19 18h29","#ffffff",1.5,.4)),
    "AMAZON": ("628195","28394b","f7f8ef","ffd076",
        path("M20 39a9 9 0 0 1 6-9 10 10 0 0 1 19-3 8 8 0 0 1 7 14H23Z",SHADE)
        +path("M20 37a9 9 0 0 1 6-9 10 10 0 0 1 19-3 8 8 0 0 1 7 14H23Z")
        +box(20,42,32,9,3,SHADE)+box(22,43,28,5,2,ACCENT)
        +disc(27,45.5,1.1,"#354658")+line("M34 45.5h11","#354658",1.7,.8)),
    "DEEPIN": ("63cfed","2869bb","f0fcff","91eeff",
        path("M20 21h14c13 0 23 8 23 18S47 55 36 55H20V44h14c6 0 10-2 10-6s-4-7-11-7H20Z",SHADE)
        +path("M20 18h14c13 0 23 8 23 18S47 52 36 52H20V41h14c6 0 10-2 10-6s-4-7-11-7H20Z")
        +path("M20 18h14c10 0 20 5 22 13-7-5-14-8-23-8H20Z",ACCENT)
        +line("M17 34h12m-12 4h7",ACCENT,2.5)+disc(52,15,2.4,INK)),
    "FREEBSD": ("db623f","8f2e32","fff1df","ffd18d",
        path("M19 17q9 0 13 9h9q4-9 13-9l-4 15q5 5 5 11 0 13-19 15-19-2-19-15 0-7 6-12Z",SHADE)
        +path("M19 15q9 0 13 9h9q4-9 13-9l-4 15q5 5 5 11 0 13-19 15-19-2-19-15 0-7 6-12Z")
        +path("M25 32q11-6 22 0v13q-11 9-22 0Z","#a33b3a")
        +path("M36 34q7 7 4 11-4 6-8 0-2-4 4-11Z",ACCENT)
        +line("M24 26q12-6 23 0","#ffffff",1.4,.63)),
    "KDE": ("5773db","293e89","f6f8ff","aeeaff",
        line("M36 15v5 M36 48v5 M17 34h5 M50 34h5 M22 20l4 4 M46 44l4 4 M22 48l4-4 M46 24l4-4",ACCENT,3.8)
        +disc(36,36,15,SHADE)+disc(36,34,15,"#3a58a7")
        +line("M30 25v18m0-7 11-11m-8 9 10 9",INK,3.6)
        +disc(49,21,2.2,INK)),
    "LIBERNT": ("947fc7","494065","f7f3ff","dec0ff",
        path("M15 24l16-9 20 11v21l-15 10-21-11Z",SHADE)
        +path("M16 22l15-9 20 11-15 9Z",ACCENT)
        +path("M16 22l20 11v21L16 43Zm8 8v10l6 4V34Z",INK)
        +path("M39 34l16-9v19l-16 10v-9l9-6v-5l-9 5Z","#b5a0e8")
        +line("M22 22l9-5 11 6","#ffffff",1.6,.65)),
    "ORACLE": ("da665d","963b40","fff3e9","ffc1aa",
        path("M18 24a18 7 0 0 1 36 0v24a18 7 0 0 1-36 0Z",SHADE)
        +path("M18 22a18 7 0 0 1 36 0v24a18 7 0 0 1-36 0Z")
        +path("M21 22a15 4.5 0 0 1 30 0 15 4.5 0 0 1-30 0Z",ACCENT)
        +line("M20 30c5 6 27 6 32 0m-32 8c5 6 27 6 32 0","#b0484b",2.8)
        +line("M24 46c5 2 11 3 17 2",ACCENT,2.1)),
    "GNOME": ("527daa","263e63","f4faff","b9e4ff",
        path("M21 42c0-9 12-8 15-15 2-5 7-7 11-4 6 5 0 11-3 16-3 7-6 15-14 15-5 0-9-5-9-12Z",SHADE)
        +path("M21 40c0-9 12-8 15-15 2-5 7-7 11-4 6 5 0 11-3 16-3 7-6 15-14 15-5 0-9-5-9-12Z")
        +line("M26 42c0-5 8-5 12-11",ACCENT,2.8)
        +disc(22,24,3.7,ACCENT)+disc(30,17,3.4,INK)+disc(41,14,2.5,ACCENT)+disc(51,17,1.9,ACCENT)),
}
