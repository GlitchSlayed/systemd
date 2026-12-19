#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Disposable EFI smoke tests. Requires QEMU, matching OVMF flash files, GCC, GNU binutils,
mtools, mkfs.fat and Python Pillow. Does not install a bootloader or access a host ESP."""
import argparse
import hashlib
from contextlib import suppress
import json
from pathlib import Path
import random
import shutil
import select
import subprocess
import tempfile
import time
import uuid

from PIL import Image, ImageChops

P = argparse.ArgumentParser(description=__doc__)
P.add_argument("--efi", required=True, type=Path)
P.add_argument("--ovmf-code", required=True, type=Path)
P.add_argument("--ovmf-vars", required=True, type=Path)
P.add_argument("--out", type=Path, default=Path("ovmf-evidence"))
P.add_argument("--qemu", default="qemu-system-x86_64")
P.add_argument("--qemu-data", type=Path)
suite = P.add_mutually_exclusive_group()
suite.add_argument("--uki-only", action="store_true", help="Run only the Type #2 identity metadata fixture")
suite.add_argument("--stress-only", action="store_true", help="Run the extended mode/input/countdown stress matrix")
suite.add_argument("--icons-only", action="store_true", help="Test distro badges and metadata precedence in real OVMF")
suite.add_argument("--secure-only", action="store_true",
                   help="Run only the UEFI Secure Boot suite using temporary guest-only keys")
opts = P.parse_args()
OUT = opts.out.resolve()
OUT.mkdir(exist_ok=True, parents=True)
for src in (opts.efi, opts.ovmf_code, opts.ovmf_vars):
    assert src.is_file(), src
FIXTURE = Path(__file__).with_name("efi-fixture.c")
PANEL = (65, 65, 65)
OUTLINE = (129, 208, 255)  # Libadwaita dark standalone blue

def run(cmd, **kwargs):
    return subprocess.run([str(x) for x in cmd], check=True, **kwargs)

def fixture(directory, name, seed=False):
    obj = directory / (name + ".o")
    efi = directory / (name + ".efi")
    run(["gcc", "-Os", "-fno-stack-protector", "-fno-pic", "-fno-pie", "-fno-ident",
         "-mno-red-zone", "-fcf-protection=none", "-fno-asynchronous-unwind-tables",
         "-ffreestanding", "-fno-builtin", f'-DPAYLOAD="{name}"',
         *(["-DSEED"] if seed else []), "-c", FIXTURE, "-o", obj])
    run(["ld", "-mi386pep", "--subsystem", "10", "--entry", "entry", "--enable-reloc-section",
         "--image-base", "0x100000", "-o", efi, obj])
    return efi

class VM:
    def __init__(self, tmp, name, fat, vars_fd, resolution=None):
        self.debug = tmp / f"{name}-debug.txt"
        self.stderr = tmp / f"{name}-qemu.txt"
        self.tmp = tmp
        self.name = name
        machine = "q35,accel=tcg,smm=on" if opts.secure_only else "q35,accel=tcg"
        cmd = [opts.qemu, "-machine", machine, "-m", "256", "-display", "none", "-nic", "none",
               "-serial", "none", "-monitor", "none", "-qmp", "stdio",
               "-drive", f"if=pflash,format=raw,unit=0,readonly=on,file={opts.ovmf_code.resolve()}",
               "-drive", f"if=pflash,format=raw,unit=1,file={vars_fd}",
               "-drive", f"if=virtio,format=raw,file={fat}",
               "-device", "isa-debug-exit,iobase=0xf4,iosize=4",
               "-debugcon", f"file:{self.debug}"]
        if opts.secure_only:
            cmd += ["-global", "driver=cfi.pflash01,property=secure,value=on"]
        if resolution == (0,0):
            cmd += ["-vga", "none"]
        elif resolution:
            w,h = resolution
            cmd += ["-vga", "none", "-device", f"VGA,xres={w},yres={h},xmax={w},ymax={h}",
                    "-fw_cfg", f"name=opt/org.tianocore/VideoResolution,string={w}x{h}"]
        else:
            cmd += ["-vga", "std"]
        if opts.qemu_data:
            cmd += ["-L", str(opts.qemu_data)]
        self.errfp = self.stderr.open("w")
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.errfp)
        if not select.select([self.proc.stdout], [], [], 10)[0]:
            self.proc.terminate()
            self.proc.wait(timeout=4)
            raise RuntimeError(f"QEMU failed to start QMP: {self.stderr.read_text()}")
        hello = self.proc.stdout.readline()
        if not hello:
            self.proc.wait(timeout=4)
            raise RuntimeError(f"QEMU exited before QMP: {self.stderr.read_text()}")
        assert "QMP" in json.loads(hello)
        self.qmp("qmp_capabilities")

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        if self.proc.poll() is None:
            self.proc.terminate()
            self.proc.wait(timeout=4)
        with suppress(BrokenPipeError):
            self.proc.stdin.close()
        self.proc.stdout.close()
        self.errfp.close()
        if self.debug.exists():
            shutil.copyfile(self.debug, OUT / self.debug.name)
        if self.stderr.stat().st_size:
            shutil.copyfile(self.stderr, OUT / self.stderr.name)

    def qmp(self, command, args=None):
        if args is None:
            args = {}
        self.proc.stdin.write((json.dumps({"execute":command, "arguments":args})+"\n").encode())
        self.proc.stdin.flush()
        while True:
            line = self.proc.stdout.readline()
            if not line:
                raise RuntimeError(f"{self.name}: QEMU closed QMP during {command}: {self.stderr.read_text()}")
            msg = json.loads(line)
            if "error" in msg:
                raise RuntimeError(msg)
            if "return" in msg:
                return msg["return"]

    def key(self, key, hold=100, settle=.16):
        self.qmp("human-monitor-command", {"command-line":f"sendkey {key} {hold}"})
        time.sleep(settle)

    def shot(self):
        ppm = self.tmp / "capture.ppm"
        self.qmp("screendump", {"filename":str(ppm)})
        with Image.open(ppm) as image:
            return image.convert("RGB")

    def wait_screen(self, predicate, name, trigger=None):
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                raise AssertionError(f"{name} exited too soon: {self.debug.read_text()}")
            if trigger:
                trigger()
            img = self.shot()
            if predicate(img):
                img.save(OUT / f"{name}.png")
                return img
            time.sleep(.12)
        img.save(OUT / f"FAILED-{name}.png")
        raise AssertionError(f"timed out on screenshot: {name}")

    def expect_payload(self, name, expected_id=None):
        code = self.proc.wait(timeout=20)
        s = self.debug.read_text()
        assert code == 33 and f"FIXTURE:{name}" in s, (name, code, s)
        if expected_id is not None:
            assert f"SELECTED:{expected_id}\n" in s, s
        return s

def n_pixels(img, rgb):
    return next((count for count, color in img.getcolors(img.width*img.height) if rgb == color), 0)

def is_graph(img):
    return n_pixels(img, PANEL) > 10000 and n_pixels(img, OUTLINE) > 250

def visible_tiles(img):
    scale = 2 if img.width >= 1800 and img.height >= 880 else 1
    y = (img.height - 384*scale)//2 + (110+139)*scale
    candidates = {PANEL, (47,47,47)}
    count = streak = 0
    for x in range(img.width):
        if img.getpixel((x,y)) in candidates:
            streak += 1
        else:
            if streak >= 120*scale:
                count += 1
            streak = 0
    return count

def shortcut_keycaps(img):
    scale = 2 if img.width >= 1800 and img.height >= 880 else 1
    y = (img.height - 384*scale)//2 + (341+23)*scale
    streak, segments = 0, []
    for x in range(img.width):
        if img.getpixel((x,y)) == (54,54,54):
            streak += 1
        else:
            if streak >= 18*scale:
                segments.append((x-streak,x-1))
            streak = 0
    assert len(segments) == 4, (img.size, segments)
    assert segments[0][0] > img.width//10 and segments[-1][1] < 9*img.width//10, segments

def oled_surfaces(img, tile_count=3, focused=0):
    """Verify exact framebuffer colors, not display/monitor calibration."""
    w,h = img.size
    scale = 2 if w >= 1800 and h >= 880 else 1
    viewport = min(w//scale, 1056)
    row_width = (tile_count*170 + (tile_count-1)*18)
    dialog = min(viewport-28,max(414,row_width+92))
    dialog_x = (w-viewport*scale)//2 + (viewport-dialog)//2*scale
    dialog_y = (h-384*scale)//2 + 2*scale
    dialog_r = dialog_x + dialog*scale
    dialog_b = dialog_y + 380*scale
    # Every pixel outside the dialog rectangle must be exact #000000.
    for box in [(0,0,w,dialog_y),(0,dialog_b,w,h),(0,dialog_y,dialog_x,dialog_b),
                (dialog_r,dialog_y,w,dialog_b)]:
        assert img.crop(box).getbbox() is None, (img.size, box)
    assert img.getpixel((dialog_x+12*scale,dialog_y+76*scale)) == (35,35,35)
    origin_y = (h-384*scale)//2
    first_tile_x = (w-viewport*scale)//2 + (viewport-row_width)//2*scale
    for index in range(tile_count):
        x = first_tile_x + index*188*scale
        selected = index == focused
        assert img.getpixel((x+85*scale,origin_y+110*scale)) == (OUTLINE if selected else (68,68,68)), (img.size, index)
        assert img.getpixel((x+12*scale,origin_y+202*scale)) == (PANEL if selected else (47,47,47)), (img.size, index)
    # All color outside icon artwork is the exact focus-outline tone.
    for y in range(h):
        if origin_y+124*scale <= y < origin_y+196*scale:
            continue
        for _,c in img.crop((0,y,w,y+1)).getcolors(w):
            assert c[0] == c[1] == c[2] or c == OUTLINE, (img.size,y,c)

def is_sdboot_text_menu(img):
    if is_graph(img):
        return False
    # The upstream selected line is an inverted bar, unlike OVMF startup messages.
    for y in range(img.height//6, 5*img.height//6):
        run_len = 0
        for x in range(img.width//10, 9*img.width//10):
            r,g,b = img.getpixel((x,y))
            if r == g == b and 120 <= r <= 210:
                run_len += 1
                if run_len >= 84:
                    return True
            else:
                run_len = 0
    return False

def esp(directory, name, timeout, graph, entries, extra="", counted=False, mock_windows=False, sort_keys=None,
        linux_entries=(), bootloader=None):
    fat = directory / f"{name}.img"
    with fat.open("wb") as f:
        f.truncate(32*1024*1024)
    run(["mkfs.fat", "-F", "16", fat], stdout=subprocess.DEVNULL)
    for folder in ("::/EFI", "::/EFI/BOOT", "::/EFI/Test", "::/loader", "::/loader/entries"):
        run(["mmd", "-i", fat, folder])
    run(["mcopy", "-i", fat, bootloader or opts.efi, "::/EFI/BOOT/BOOTX64.EFI"])
    if mock_windows:
        for folder in ("::/EFI/Microsoft", "::/EFI/Microsoft/Boot"):
            run(["mmd", "-i", fat, folder])
        run(["mcopy","-i",fat,directory/"third.efi","::/EFI/Microsoft/Boot/bootmgfw.efi"])
    conf = directory / "loader.conf"
    conf.write_text(f"timeout {timeout}\ndefault stable.conf\nconsole-mode keep\nauto-entries {'yes' if mock_windows else 'no'}\n"
                    f"auto-firmware no\nreboot-on-error no\n{extra}"
                    + (f"graphical-menu {graph}\n" if graph is not None else ""))
    run(["mcopy", "-i", fat, conf, "::/loader/loader.conf"])
    staged = set()
    for i,(entry_id,title,payload) in enumerate(entries):
        if payload not in staged:
            run(["mcopy", "-i", fat, directory/f"{payload}.efi", f"::/EFI/Test/{payload}.efi"])
            staged.add(payload)
        f = directory / entry_id
        directive = "linux" if (counted and payload == "trial") or entry_id in linux_entries else "efi"
        sortkey = (sort_keys or {}).get(entry_id, f"case-{i:02d}")
        sort_line = f"sort-key {sortkey}\n" if sortkey is not None else ""
        f.write_text(f"title {title}\n{sort_line}{directive} /EFI/Test/{payload}.efi\n")
        run(["mcopy", "-i", fat, f, f"::/loader/entries/{entry_id}"])
    return fat

def fresh_vars(tmp, name):
    dest = tmp / f"{name}.fd"
    shutil.copyfile(opts.ovmf_vars, dest)
    return dest

passed = []
def passed_check(label):
    passed.append(label)
    (OUT/"test-summary.txt").write_text("\n".join(passed) + "\n")
    print("PASS", label, flush=True)

def type2_icon_check(tmp):
    fixture(tmp, "stable")
    fixture(tmp, "third")
    fat = esp(tmp,"type2","menu-force","yes",[("stable.conf","Generic EFI","stable")],
              extra="default workstation.efi\n")
    osrel = tmp/"fixture.osrel"
    osrel.write_text("ID=debian\nIMAGE_ID=unrelated-appliance\nVERSION_ID=45\nPRETTY_NAME=Workstation test image\n")
    payload = tmp/"fixture.linux"
    payload.write_bytes(b"test fixture; never executed as a kernel")
    uki = tmp/"workstation.efi"
    run(["objcopy", "--add-section", f".osrel={osrel}", "--set-section-flags",
         ".osrel=alloc,load,readonly,data,contents", "--change-section-vma", ".osrel=0x120000",
         "--add-section", f".linux={payload}", "--set-section-flags", ".linux=alloc,load,readonly,data,contents",
         "--change-section-vma", ".linux=0x121000", tmp/"third.efi", uki])
    run(["mmd","-i",fat,"::/EFI/Linux"])
    run(["mcopy","-i",fat,uki,"::/EFI/Linux/workstation.efi"])
    with VM(tmp,"type2",fat,fresh_vars(tmp,"type2")) as vm:
        a = vm.wait_screen(is_graph,"type2-os-id")
        assert visible_tiles(a) == 2
        icon_expect(a,1,2,"Debian Type #2","DEBIAN")
        vm.key("ret")
        vm.expect_payload("third","workstation.efi")
    passed_check("Type #2 mock uses embedded ID even when IMAGE_ID and the display name differ")

def stress_check(tmp):
    for payload in ("stable", "trial", "third"):
        fixture(tmp, payload)
    entries = [("stable.conf", "Fedora Linux stable", "stable"),
               ("trial.conf", "Ubuntu test", "trial"),
               ("third.conf", "Windows-style fixture", "third")]
    brand = {"stable.conf": "fedora", "trial.conf": "ubuntu", "third.conf": "zz-third"}
    picker = esp(tmp, "mode-matrix", "menu-force", "yes", entries, sort_keys=brand)
    resolutions = ((640,480), (800,600), (1024,768), (1280,800), (1920,1080), (2560,1440))
    for w,h in resolutions:
        tag = f"mode-{w}x{h}"
        with VM(tmp,tag,picker,fresh_vars(tmp,tag),resolution=(w,h)) as vm:
            start = vm.wait_screen(is_graph, tag)
            assert start.size == (w,h), (start.size, (w,h))
            shortcut_keycaps(start)
            oled_surfaces(start)
            vm.key("right")
            vm.key("ret")
            vm.expect_payload("trial", "trial.conf")
        passed_check(f"{w}x{h}: exact black, all keycaps, correct selected payload")

    packed = [("stable.conf", "Fixture stable", "stable")] + [
        (f"case-{i:02d}.conf", f"Fixture {i:02d} test profile", ("trial","third")[i % 2])
        for i in range(1,65)]
    many = esp(tmp,"long-list","menu-force","yes",packed)
    for w,h in ((640,480), (1280,800)):
        tag = f"navigation-{w}x{h}"
        with VM(tmp,tag,many,fresh_vars(tmp,tag),resolution=(w,h)) as vm:
            a = vm.wait_screen(is_graph,tag)
            page = visible_tiles(a)
            assert page == (3 if w == 640 else 5), page
            rng = random.Random(w + h)
            commands = ["home", "left", "end", "right", "home", "pgdn", "pgup"] + [
                rng.choice(("home","end","pgup","pgdn","left","right","up","down")) for _ in range(100)]
            selected = 0
            for key in commands:
                if key == "home":
                    selected = 0
                elif key == "end":
                    selected = len(packed) - 1
                else:
                    distance = {"pgup": -page, "pgdn": page, "left": -1, "up": -1, "right": 1, "down": 1}[key]
                    selected = max(0, min(len(packed) - 1, selected + distance))
                vm.key(key, hold=30, settle=.09)
            vm.wait_screen(is_graph, tag+"-final")
            wanted_id,_,wanted_payload = packed[selected]
            vm.key("ret")
            vm.expect_payload(wanted_payload, wanted_id)
        passed_check(f"{w}x{h}: {len(commands)} deterministic inputs across 65 entries reached {wanted_id}")

    timed = esp(tmp,"timed-stress","12","yes",entries,sort_keys=brand)
    for w,h in ((640,480), (1280,800), (1920,1080)):
        tag = f"countdown-stress-{w}x{h}"
        with VM(tmp,tag,timed,fresh_vars(tmp,tag),resolution=(w,h)) as vm:
            a = vm.wait_screen(is_graph, tag+"-00")
            scale = 2 if w >= 1800 and h >= 880 else 1
            y = (h - 384*scale)//2 + 297*scale
            frames = 1
            deadline = time.monotonic() + 8
            while frames < 6 and time.monotonic() < deadline:
                time.sleep(.13)
                b = vm.shot()
                box = ImageChops.difference(a,b).getbbox()
                if not box:
                    continue
                assert box[1] >= y and box[3] <= y + 20*scale, (box,y)
                b.save(OUT/f"{tag}-{frames:02d}.png")
                frames += 1
                a = b
            assert frames == 6, (tag,frames)
            vm.expect_payload("stable","stable.conf")
        passed_check(f"{w}x{h}: six countdown states changed only the text strip and auto-booted")

    cancel = esp(tmp,"cancel","4","yes",entries,sort_keys=brand)
    with VM(tmp,"countdown-cancel",cancel,fresh_vars(tmp,"countdown-cancel"),resolution=(800,600)) as vm:
        a = vm.wait_screen(is_graph,"countdown-cancel")
        vm.key("right")
        b = vm.wait_screen(lambda i: is_graph(i) and ImageChops.difference(a,i).getbbox() is not None,
                           "countdown-cancel-moved")
        time.sleep(4.2)
        assert vm.proc.poll() is None and ImageChops.difference(b,vm.shot()).getbbox() is None
        vm.key("ret")
        vm.expect_payload("trial","trial.conf")
    passed_check("input cancels countdown without losing selected entry or unexpectedly booting")

    ftimed = esp(tmp,"timed-f4","8","yes",entries,sort_keys=brand)
    with VM(tmp,"timed-f4",ftimed,fresh_vars(tmp,"timed-f4"),resolution=(640,480)) as vm:
        vm.wait_screen(is_graph,"timed-f4")
        vm.key("right")
        vm.key("f4")
        vm.wait_screen(is_sdboot_text_menu,"timed-f4-recovered")
        vm.key("ret")
        vm.expect_payload("trial","trial.conf")
    passed_check("F4 after countdown interruption preserves the selected payload in text mode")

def secure_check(tmp):
    # A new trust store for this VM only; never access the host ESP or NVRAM.
    owner = str(uuid.uuid4())
    certs = {}
    for name in ("PK", "KEK", "db"):
        key, cert = tmp/f"{name}.key", tmp/f"{name}.pem"
        run(["openssl","req","-x509","-newkey","rsa:2048","-sha256","-days","2","-nodes",
             "-subj",f"/CN=OLED picker disposable OVMF test {name}/", "-keyout",key,"-out",cert],
            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        certs[name] = key,cert
    trusted = tmp/"test-enrolled-vars.fd"
    run(["virt-fw-vars","--input",opts.ovmf_vars,"--output",trusted,
         "--set-pk",owner,certs["PK"][1],"--add-kek",owner,certs["KEK"][1],
         "--add-db",owner,certs["db"][1],"--secure-boot"])

    key,cert = certs["db"]
    def sign(src,dest):
        run(["sbsign","--key",key,"--cert",cert,"--output",dest,src])
        run(["sbverify","--cert",cert,dest])
    boot = tmp/"signed-boot.efi"
    sign(opts.efi,boot)
    for name in ("stable","trial"):
        unsigned = fixture(tmp,name)
        signed = tmp/f"{name}.signed.efi"
        sign(unsigned,signed)
        signed.replace(unsigned)
    fixture(tmp,"unsigned")
    entries = [("stable.conf","Signed default","stable"),("trial.conf","Signed trial","trial"),
               ("unsigned.conf","Unsigned fixture (must not start)","unsigned")]

    for name,timeout in (("secure-default","0"),("secure-picker","menu-force")):
        fat = esp(tmp,name,timeout,"yes",entries,bootloader=boot)
        variables = tmp/f"{name}.fd"
        shutil.copyfile(trusted,variables)
        with VM(tmp,name,fat,variables) as vm:
            if timeout == "menu-force":
                vm.wait_screen(is_graph,name)
                vm.key("right")
                vm.key("ret")
                debug = vm.expect_payload("trial","trial.conf")
            else:
                debug = vm.expect_payload("stable","stable.conf")
                assert "MENUTIME:<absent>" in debug
            assert "SECUREBOOT:1" in debug,debug
        passed_check(f"{name}: signed loader and selected signed EFI ran with firmware Secure Boot enabled")

    fat = esp(tmp,"secure-untrusted","menu-force","yes",entries,bootloader=boot)
    variables = tmp/"secure-untrusted.fd"
    shutil.copyfile(trusted,variables)
    with VM(tmp,"secure-untrusted",fat,variables) as vm:
        a = vm.wait_screen(is_graph,"secure-untrusted")
        vm.key("end")
        last = vm.wait_screen(lambda i: is_graph(i) and ImageChops.difference(a,i).getbbox() is not None,
                              "secure-untrusted-selected")
        assert n_pixels(last.crop((last.width//2, 0, last.width, last.height)), OUTLINE) > 250
        vm.key("ret")
        time.sleep(3)
        assert vm.proc.poll() is None, vm.debug.read_text()
        assert "FIXTURE:" not in vm.debug.read_text()
        vm.shot().save(OUT/"secure-untrusted-after.png")

    # A positive A/B control: same final entry, same source PE, with the ordinary signature.
    control = tmp/"control.efi"
    sign(tmp/"unsigned.efi",control)
    control.replace(tmp/"unsigned.efi")
    fat = esp(tmp,"secure-control","menu-force","yes",entries,bootloader=boot)
    variables = tmp/"secure-control.fd"
    shutil.copyfile(trusted,variables)
    with VM(tmp,"secure-control",fat,variables) as vm:
        vm.wait_screen(is_graph,"secure-control")
        vm.key("end")
        vm.key("ret")
        assert "SECUREBOOT:1" in vm.expect_payload("unsigned","unsigned.conf")
    passed_check("secure-untrusted: unsigned fixture blocked; same selected fixture ran after standard signing")

def icon_clip(img, tile, slots):
    scale = 2 if img.width >= 1800 and img.height >= 880 else 1
    width = min(1056, img.width // scale)
    panel_x = (img.width - width * scale)//2
    panel_y = (img.height - 384 * scale)//2
    x = panel_x + ((width - (slots*170 + (slots-1)*18))//2 + tile*188 + 49)*scale
    y = panel_y + 124*scale
    return img.crop((x,y,x+72*scale,y+72*scale))

ICON_RASTERS = json.loads(Path(__file__).with_name("yaru-pixel-receipts.json").read_text())

def icon_expect(img, tile, slots, label, icon):
    clip = icon_clip(img, tile, slots)
    if clip.width == 144:
        small = clip.resize((72,72),Image.Resampling.NEAREST)
        # Every authored logical pixel must really occupy one flat 2x2 block.
        assert ImageChops.difference(clip,small.resize((144,144),Image.Resampling.NEAREST)).getbbox() is None
    else:
        small = clip
    actual = hashlib.sha256(small.tobytes()).hexdigest()
    receipt = ICON_RASTERS[icon]
    assert actual in (receipt["idle"],receipt["focused"]), (label,icon,actual,receipt)
    return clip

def distro_image(tmp, fat, source, leaf, lines):
    osrel = tmp/f"{leaf}.osrel"
    osrel.write_text("\n".join(lines)+"\n")
    linux = tmp/"distro-fixture.linux"
    if not linux.exists():
        linux.write_bytes(b"EFI renderer fixture: not a Linux kernel")
    out = tmp/leaf
    run(["objcopy","--add-section",f".osrel={osrel}","--set-section-flags",
         ".osrel=alloc,load,readonly,data,contents","--change-section-vma",".osrel=0x120000",
         "--add-section",f".linux={linux}","--set-section-flags",
         ".linux=alloc,load,readonly,data,contents","--change-section-vma",".linux=0x121000",source,out])
    run(["mcopy","-i",fat,out,f"::/EFI/Linux/{leaf}"])

def icon_pages(tmp, tag, fat, resolution, entries):
    w,h = resolution
    seen = set()
    with VM(tmp,tag,fat,fresh_vars(tmp,tag),resolution=resolution) as vm:
        frame = vm.wait_screen(is_graph,tag+"-00")
        assert frame.size == resolution
        slots = visible_tiles(frame)
        assert slots == min(len(entries),3 if w == 640 else 5), (tag,slots)
        selected = first = 0
        for i in range(0,len(entries)+2):
            # Each frame is from OVMF and its pixels are recorded before advancing.
            for j,(entry_id, label, expected_icon) in enumerate(entries[first:first+slots]):
                icon = icon_expect(frame,j,slots,label,expected_icon)
                if entry_id not in seen:
                    icon.save(OUT/f"{tag}-tile-{entry_id}.png")
                seen.add(entry_id)
            if selected == len(entries)-1:
                break
            vm.key("pgdn")
            selected = min(selected + slots,len(entries)-1)
            first = min(max(first,selected + 1 - slots),len(entries)-slots)
            prior = frame
            frame = vm.wait_screen(lambda img: is_graph(img) and ImageChops.difference(prior,img).getbbox() is not None,
                                   f"{tag}-{i+1:02d}")
        assert len(seen) == len(entries), (tag,len(seen),len(entries))
        vm.key("ret")
        vm.expect_payload("stable",entries[selected][0])

def distro_checks(tmp):
    stable = fixture(tmp,"stable")
    by_icon = {row["icon"]:row for row in json.loads(Path(__file__).with_name("distro-fixtures.json").read_text())}
    assert len(by_icon) == 33
    by_id = {identity:row for row in by_icon.values() for identity in row["ids"]}
    identities = sorted(by_id)
    # The canonical Fedora/Ubuntu/Windows colors are covered here as well as by the older smoke suite.
    aliases = [(f"distro-{i:02d}.conf",by_id[identity]["name"],"stable") for i,identity in enumerate(identities)]
    esp_alias = esp(tmp,"distro-aliases","menu-force","yes",aliases,
                    sort_keys={leaf:identity for (leaf,_,_),identity in zip(aliases,identities)},
                    extra=f"default {aliases[0][0]}\n")
    expected = [(leaf,identity,by_id[identity]["icon"]) for (leaf,_,_),identity in zip(aliases,identities)]
    for width,height in ((640,480),(1280,800)):
        tag = f"aliases-{width}"
        icon_pages(tmp,tag,esp_alias,(width,height),expected)
        passed_check(f"{width}x{height}: {len(expected)} exact Type #1 keys (primary IDs and aliases) drew correct tiles and booted")

    hero_names = ("FEDORA","UBUNTU","ARCH","DEBIAN","NIX")
    hero_settings = sorted((by_icon[n]["ids"][0],by_icon[n]) for n in hero_names)
    hero_rows = [(f"hero-{i}.conf",row["name"],"stable") for i,(_,row) in enumerate(hero_settings)]
    hero = esp(tmp,"distro-hero","menu-force","yes",hero_rows,extra=f"default {hero_rows[0][0]}\n",
               sort_keys={leaf:identity for (leaf,_,_),(identity,_) in zip(hero_rows,hero_settings)})
    for width,height in ((640,480),(1280,800),(1920,1080)):
        tag = f"distro-hero-{width}"
        with VM(tmp,tag,hero,fresh_vars(tmp,tag),resolution=(width,height)) as vm:
            img = vm.wait_screen(is_graph,tag)
            slots = visible_tiles(img)
            assert slots == {640:3, 1280:5, 1920:4}[width]
            for j,(_,row) in enumerate(hero_settings[:slots]):
                icon_expect(img,j,slots,row["name"],row["icon"])
            oled_surfaces(img, tile_count=slots)
            shortcut_keycaps(img)
            vm.key("ret")
            vm.expect_payload("stable",hero_rows[0][0])
    passed_check("compact, normal, and 2x OVMF hero captures preserve OLED black and all keycaps")

    gallery_names = ("STEAMOS","BAZZITE","CACHY","MINT","POP")
    gallery_settings = sorted((by_icon[n]["ids"][0],by_icon[n]) for n in gallery_names)
    gallery_rows = [(f"gallery-{i}.conf",row["name"],"stable") for i,(_,row) in enumerate(gallery_settings)]
    gallery = esp(tmp,"yaru-gallery","menu-force","yes",gallery_rows,extra=f"default {gallery_rows[0][0]}\n",
                  sort_keys={leaf:identity for (leaf,_,_),(identity,_) in zip(gallery_rows,gallery_settings)})
    with VM(tmp,"yaru-gallery",gallery,fresh_vars(tmp,"yaru-gallery")) as vm:
        img = vm.wait_screen(is_graph,"yaru-gallery-1280")
        for j,(_,row) in enumerate(gallery_settings):
            icon_expect(img,j,5,row["name"],row["icon"])
        vm.key("ret")
        vm.expect_payload("stable",gallery_rows[0][0])
    passed_check("SteamOS, Bazzite, CachyOS, Mint and Pop!_OS all match the original Yaru-style pixels in OVMF")

    extra_names = ("DEEPIN", "KDE", "LIBERNT", "ORACLE", "GNOME")
    extra_settings = sorted((by_icon[n]["ids"][0], by_icon[n]) for n in extra_names)
    extra_rows = [(f"extra-{i}.conf", row["name"], "stable") for i, (_, row) in enumerate(extra_settings)]
    extra = esp(tmp, "yaru-blue-extra", "menu-force", "yes", extra_rows, extra=f"default {extra_rows[0][0]}\n",
                sort_keys={leaf: identity for (leaf, _, _), (identity, _) in zip(extra_rows, extra_settings)})
    for width,height in ((640,480),(1280,800),(1920,1080)):
        tag = f"yaru-blue-extra-picker-{width}"
        with VM(tmp, tag, extra, fresh_vars(tmp, tag), resolution=(width,height)) as vm:
            first_img = vm.wait_screen(is_graph, tag+"-initial")
            slots = visible_tiles(first_img)
            assert slots == {640:3, 1280:5, 1920:4}[width]
            oled_surfaces(first_img, tile_count=slots, focused=0)
            vm.key("right")
            img = vm.wait_screen(lambda img: is_graph(img) and
                                 ImageChops.difference(first_img, img).getbbox() is not None, tag)
            oled_surfaces(img, tile_count=slots, focused=1)
            shortcut_keycaps(img)
            for j,(_,row) in enumerate(extra_settings[:slots]):
                icon_expect(img,j,slots,row["name"],row["icon"])
            vm.key("ret")
            vm.expect_payload("stable",extra_rows[1][0])
    passed_check("Adwaita blue moves exclusively between the exact selected tile outlines at 640x480, 1280x800, and 1920x1080")

    # Distinct canonical Type #2 cases plus deliberately misleading IMAGE_ID and ID_LIKE.
    uki = esp(tmp,"distro-ukis","menu-force","yes",[],extra="default uki-00.efi\n")
    run(["mmd","-i",uki,"::/EFI/Linux"])
    uk_cases = []
    for i,row in enumerate(by_icon.values()):
        leaf = f"uki-{i:02d}.efi"
        distro_image(tmp,uki,stable,leaf,[f'ID={row["ids"][0]}',f'IMAGE_ID=aaa-{i:02d}',
                     f'PRETTY_NAME={row["name"]}',"ID_LIKE=ubuntu"])
        uk_cases.append((leaf,row["name"],"LINUX" if row.get("type1_only") else row["icon"]))
    # IMAGE_ID still determines upstream order where applicable, never identity.
    for j,fields in enumerate((["IMAGE_ID=arch","ID_LIKE=fedora"],["ID=unrecognized","IMAGE_ID=fedora"],
                               ["ID=ubuntunot","IMAGE_ID=debian"],["ID=","IMAGE_ID=ubuntu"]), len(uk_cases)):
        leaf=f"uki-{j:02d}.efi"
        distro_image(tmp,uki,stable,leaf,[*fields,"PRETTY_NAME=Fedora Linux decoy"])
        uk_cases.append((leaf,fields[0],"LINUX"))
    # Assign expected order independently from generated IDs and upstream sort keys.
    known = uk_cases[:len(by_icon)]
    ambiguous = uk_cases[len(by_icon):]
    order = sorted([("aaa-"+f"{i:02d}",entry) for i,entry in enumerate(known)] +
                   [(image,entry) for image,entry in zip(("arch","fedora","debian","ubuntu"),ambiguous)])
    icon_pages(tmp,"uki-metadata",uki,(1280,800),[entry for _,entry in order])
    type1_only = sum(row.get("type1_only", False) for row in by_icon.values())
    passed_check(f"{len(known)-type1_only} recognized Type #2 IDs; {type1_only} Type #1-only and "
                 f"{len(ambiguous)} missing/empty/unknown IDs use neutral Linux art and ignore title, IMAGE_ID, ID_LIKE")

    hidden = esp(tmp,"distro-hidden-many","0","yes",aliases,
                 sort_keys={leaf:identity for (leaf,_,_),identity in zip(aliases,identities)},
                 extra=f"default {aliases[0][0]}\n")
    with VM(tmp,"distro-hidden-many",hidden,fresh_vars(tmp,"distro-hidden-many"),resolution=(0,0)) as vm:
        assert "MENUTIME:<absent>" in vm.expect_payload("stable",aliases[0][0])
    passed_check(f"unattended timeout zero boots the default from all {len(aliases)} distro entries even without VGA")

    raw = esp(tmp,"metadata-defense","menu-force","yes",[("stable.conf","Fedora Linux", "stable")],
              sort_keys={"stable.conf":"fedora"+"x"*4096})
    with VM(tmp,"oversized-identity",raw,fresh_vars(tmp,"oversized-identity")) as vm:
        img=vm.wait_screen(is_graph,"oversized-identity")
        icon_expect(img,0,1,"long exact-key mismatch uses neutral disk","DISK")
        vm.key("ret")
        vm.expect_payload("stable","stable.conf")

    missing = esp(tmp,"metadata-missing","menu-force","yes",[("stable.conf","Arch Linux", "stable")],
                  sort_keys={"stable.conf":None})
    with VM(tmp,"metadata-missing",missing,fresh_vars(tmp,"metadata-missing")) as vm:
        img=vm.wait_screen(is_graph,"metadata-missing")
        icon_expect(img,0,1,"title alone uses neutral disk","DISK")
        vm.key("ret")
        vm.expect_payload("stable","stable.conf")
    passed_check("Type #1 missing and 4 KiB unknown metadata remain neutral and bootable")

    # Marked Windows path outranks a distro sort hint, but the title still comes from the entry.
    windows = esp(tmp,"windows-exact","menu-force","yes",[("stable.conf","Fedora decoy", "stable")])
    for folder in ("::/EFI/Microsoft","::/EFI/Microsoft/Boot"):
        run(["mmd","-i",windows,folder])
    run(["mcopy","-i",windows,stable,"::/EFI/Microsoft/Boot/bootmgfw.efi"])
    cfg=tmp/"windows-conf"
    cfg.write_text("title Fedora decoy\nsort-key debian\nefi /EFI/Microsoft/Boot/bootmgfw.efi\n")
    run(["mcopy","-o","-i",windows,cfg,"::/loader/entries/stable.conf"])
    with VM(tmp,"windows-exact",windows,fresh_vars(tmp,"windows-exact")) as vm:
        img=vm.wait_screen(is_graph,"windows-exact")
        icon_expect(img,0,1,"Windows conventional path","WINDOWS")
        vm.key("ret")
        vm.expect_payload("stable","stable.conf")
    passed_check("conventional Microsoft path takes precedence over a conflicting Type #1 sort hint")

    huge = esp(tmp,"oversized-title","menu-force","yes",[("stable.conf","Fedora "+"x"*2048,"stable")],
               sort_keys={"stable.conf":"fedora"})
    with VM(tmp,"oversized-title",huge,fresh_vars(tmp,"oversized-title")) as vm:
        vm.wait_screen(is_sdboot_text_menu,"oversized-title-text-fallback")
        vm.key("ret")
        vm.expect_payload("stable","stable.conf")
    passed_check("2 KiB title uses the stock text fallback without losing the intended EFI entry")

    repeated = esp(tmp,"held-key","menu-force","yes",aliases,
                   sort_keys={leaf:identity for (leaf,_,_),identity in zip(aliases,identities)},
                   extra=f"default {aliases[0][0]}\n")
    with VM(tmp,"held-key",repeated,fresh_vars(tmp,"held-key")) as vm:
        vm.wait_screen(is_graph,"held-key-first")
        vm.key("right",hold=1250,settle=1.45)
        vm.key("ret")
        assert vm.proc.wait(timeout=20) == 33
        selected = next(line.split(":",1)[1] for line in vm.debug.read_text().splitlines()
                        if line.startswith("SELECTED:"))
        index = next(i for i,(leaf,_,_) in enumerate(aliases) if leaf == selected)
        assert index > 0, selected
    passed_check(f"held Right key reached index {index}; firmware reported the selected EFI entry")

if opts.icons_only:
    with tempfile.TemporaryDirectory(prefix="sd-boot-distro-test-") as d:
        distro_checks(Path(d))
    raise SystemExit(0)

if opts.secure_only:
    with tempfile.TemporaryDirectory(prefix="sd-boot-secure-test-") as d:
        secure_check(Path(d))
    raise SystemExit(0)

if opts.stress_only:
    with tempfile.TemporaryDirectory(prefix="sd-boot-stress-") as d:
        stress_check(Path(d))
    raise SystemExit(0)

if opts.uki_only:
    with tempfile.TemporaryDirectory(prefix="sd-boot-uki-test-") as d:
        type2_icon_check(Path(d))
    raise SystemExit(0)

with tempfile.TemporaryDirectory(prefix="sd-boot-test-") as d:
    tmp = Path(d)
    for name in ("stable","trial","third"):
        fixture(tmp, name)
    fixture(tmp, "seed", seed=True)
    entries = [("stable.conf","Fedora Linux","stable"),
               ("trial.conf","Fedora Linux (trial kernel)","trial")]
    hidden = esp(tmp,"hidden","0","yes",entries)
    with VM(tmp,"hidden",hidden,fresh_vars(tmp,"hidden")) as vm:
        assert "MENUTIME:<absent>" in vm.expect_payload("stable","stable.conf")
    passed_check("timeout 0 boots the default fixture without input")
    with VM(tmp,"hidden-no-vga",hidden,fresh_vars(tmp,"hidden-no-vga"),resolution=(0,0)) as vm:
        vm.expect_payload("stable","stable.conf")
    passed_check("timeout 0 also boots the default fixture without a virtual video device")

    brand_entries = [("stable.conf","Debian","stable"),("trial.conf","Gentoo","trial")]
    brand_keys = {"stable.conf":"debian", "trial.conf":"gentoo", "rescue.conf":"zz-rescue"}
    graph = esp(tmp,"graph","menu-force","yes",brand_entries,mock_windows=True,sort_keys=brand_keys)
    with VM(tmp,"graph",graph,fresh_vars(tmp,"graph")) as vm:
        a = vm.wait_screen(is_graph,"graphical-picker")
        shortcut_keycaps(a)
        oled_surfaces(a)
        icon_expect(a,0,3,"Debian Type #1","DEBIAN")
        icon_expect(a,1,3,"Gentoo Type #1","GENTOO")
        icon_expect(a,2,3,"Windows autodetected","WINDOWS")
        vm.key("right")
        b = vm.wait_screen(lambda c: is_graph(c) and a.tobytes() != c.tobytes(),"center-selected")
        vm.key("left")
        vm.wait_screen(lambda c: is_graph(c) and a.tobytes() == c.tobytes(),"left-return")
        vm.key("right")
        vm.wait_screen(lambda c: is_graph(c) and b.tobytes() == c.tobytes(),"right-select")
        vm.key("right")
        vm.wait_screen(lambda c: is_graph(c) and all(x.tobytes() != c.tobytes() for x in (a,b)),
                       "windows-selected")
        vm.key("ret")
        vm.expect_payload("third","auto-windows")
    passed_check("original Debian/Gentoo badges and automatic Windows icon; Left/Right and Windows fixture boot")

    with VM(tmp,"ubuntu",graph,fresh_vars(tmp,"ubuntu")) as vm:
        vm.wait_screen(is_graph,"ubuntu-start")
        vm.key("right")
        vm.key("ret")
        vm.expect_payload("trial","trial.conf")
    passed_check("Gentoo metadata decorates the entry without changing the entry selection or payload")

    with VM(tmp,"f4",graph,fresh_vars(tmp,"f4")) as vm:
        vm.wait_screen(is_graph,"pre-f4")
        vm.key("right")
        vm.key("f4")
        vm.wait_screen(is_sdboot_text_menu,"text-f4")
        vm.key("right")
        vm.expect_payload("trial","trial.conf")
    passed_check("F4 preserves the selection; stock Right shortcut then boots the chosen entry")

    compact = esp(tmp,"compact","menu-force","yes",
                  brand_entries + [("rescue.conf","Linux rescue","stable")],mock_windows=True,sort_keys=brand_keys,
                  linux_entries=("rescue.conf",))
    with VM(tmp,"compact",compact,fresh_vars(tmp,"compact"),resolution=(640,480)) as vm:
        a = vm.wait_screen(is_graph,"compact-picker")
        assert a.size == (640,480) and visible_tiles(a) == 3, (a.size, visible_tiles(a))
        icon_expect(a,2,3,"generic Linux","LINUX")
        shortcut_keycaps(a)
        oled_surfaces(a)
        for _ in range(3):
            vm.key("right")
        b = vm.wait_screen(is_graph,"compact-scrolled")
        assert visible_tiles(b) == 3 and a.tobytes() != b.tobytes()
        vm.key("ret")
        vm.expect_payload("third","auto-windows")
    passed_check("640x480 shows three tiles at a time and scrolls to the off-screen fourth")
    passed_check("exact RGB 0,0,0 beyond the dialog and untinted gray UI surfaces at 1280x800 and 640x480")

    extended = entries + [(f"extra-{i}.conf",f"Fedora Linux testing build branch 7.1.0 custom profile {i}","third")
                          for i in range(1,6)]
    overflow = esp(tmp,"overflow","menu-force","yes",extended)
    with VM(tmp,"overflow",overflow,fresh_vars(tmp,"overflow")) as vm:
        vm.wait_screen(is_graph,"overflow-start")
        for _ in range(6):
            vm.key("right")
        vm.wait_screen(is_graph,"overflow-end")
        vm.key("left")
        vm.key("ret")
        vm.expect_payload("third","extra-4.conf")
    passed_check("seven-entry overflow scrolls both ways and preserves the exact long-title selection")

    plain = esp(tmp,"plain","menu-force","yes",[("stable.conf","Fedora-named EFI fixture","stable")])
    with VM(tmp,"plain",plain,fresh_vars(tmp,"plain")) as vm:
        p = vm.wait_screen(is_graph,"neutral-with-fedora-label")
        icon_expect(p,0,1,"misleading title stays neutral","DISK")
        vm.key("ret")
        vm.expect_payload("stable","stable.conf")
    passed_check("unrelated EFI entry with a Fedora display title stays neutral")

    stock = esp(tmp,"stock","menu-force",None,entries)
    with VM(tmp,"stock",stock,fresh_vars(tmp,"stock")) as vm:
        vm.wait_screen(is_sdboot_text_menu,"text-default")
        vm.key("ret")
        vm.expect_payload("stable","stable.conf")
    passed_check("unset option remains stock text even when GOP exists")

    unicode_esp = esp(tmp,"unicode","menu-force","yes",
                      [("stable.conf","Fedora Réscue (non-ASCII title)","stable"), entries[1]])
    with VM(tmp,"unicode",unicode_esp,fresh_vars(tmp,"unicode")) as vm:
        vm.wait_screen(is_sdboot_text_menu,"text-unicode")
        vm.key("ret")
        vm.expect_payload("stable","stable.conf")
    passed_check("unrenderable title falls back without modifying or hiding the entry")

    timed = esp(tmp,"timed","5","yes",entries)
    with VM(tmp,"timed",timed,fresh_vars(tmp,"timed")) as vm:
        timed_screen = vm.wait_screen(is_graph,"countdown")
        shortcut_keycaps(timed_screen)
        vm.expect_payload("stable","stable.conf")
    passed_check("countdown still automatically boots the selected default")
    passed_check("four separate rounded keycaps fit at 1280x800 and 640x480 and remain visible during countdown")

    with VM(tmp,"hidden-invoked",hidden,fresh_vars(tmp,"hidden-invoked")) as vm:
        # Repeated short hardware keypresses avoid a firmware reset eating the first one.
        # Sample the frame periodically without blocking the input timing for a long screenshot.
        deadline = time.monotonic() + 15
        tick = 0
        while True:
            assert time.monotonic() < deadline, "Space did not open boot menu"
            assert vm.proc.poll() is None, vm.debug.read_text()
            try:
                vm.qmp("input-send-event", {"events":[
                       {"type":"key", "data":{"down":True, "key":{"type":"qcode","data":"spc"}}}]})
                time.sleep(.015)
                vm.qmp("input-send-event", {"events":[
                       {"type":"key", "data":{"down":False, "key":{"type":"qcode","data":"spc"}}}]})
                if tick % 6 == 0:
                    img = vm.shot()
                    if is_graph(img):
                        img.save(OUT/"hidden-picker.png")
                        break
            except (BrokenPipeError, json.JSONDecodeError):
                raise AssertionError(vm.debug.read_text()) from None
            tick += 1
            time.sleep(.015)
        vm.key("ret")
        vm.expect_payload("stable","stable.conf")
    passed_check("Space opens the opt-in hidden picker; Enter boots selected entry")

    seed = esp(tmp,"seed","0","yes",[("stable.conf","Set fixture oneshot","seed")])
    oneshot = fresh_vars(tmp,"oneshot")
    with VM(tmp,"seed",seed,oneshot) as vm:
        assert "SEED:OK" in vm.expect_payload("seed","stable.conf")

    counted = esp(tmp,"counted","0","yes",
                  [("stable.conf","Fedora Linux","stable"),("trial+1.conf","Fedora Linux trial","trial")],
                  extra="preferred trial.conf\n", counted=True)
    with VM(tmp,"counted-trial",counted,oneshot) as vm:
        s = vm.expect_payload("trial","trial.conf")
        assert "ONESHOT:<absent>" in s and "trial+0-1.conf" in s, s
    listing = run(["mdir","-i",counted,"-b","::/loader/entries"],capture_output=True,text=True).stdout
    assert "trial+0-1.conf" in listing, listing
    with VM(tmp,"counted-return",counted,oneshot) as vm:
        vm.expect_payload("stable","stable.conf")
    passed_check("one-shot consumed, real counter rename persisted, next boot chose stable")

with tempfile.TemporaryDirectory(prefix="sd-boot-uki-test-") as d:
    type2_icon_check(Path(d))

(OUT/"test-summary.txt").write_text("\n".join(passed) + "\n")
