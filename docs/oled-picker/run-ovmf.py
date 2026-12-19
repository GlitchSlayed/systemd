#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Disposable EFI smoke tests. Requires QEMU, matching OVMF flash files, GCC, GNU binutils,
mtools, mkfs.fat and Python Pillow. Does not install a bootloader or access a host ESP."""
import argparse
from contextlib import suppress
import json
from pathlib import Path
import shutil
import select
import subprocess
import tempfile
import time

from PIL import Image

P = argparse.ArgumentParser(description=__doc__)
P.add_argument("--efi", required=True, type=Path)
P.add_argument("--ovmf-code", required=True, type=Path)
P.add_argument("--ovmf-vars", required=True, type=Path)
P.add_argument("--out", type=Path, default=Path("ovmf-evidence"))
P.add_argument("--qemu", default="qemu-system-x86_64")
P.add_argument("--qemu-data", type=Path)
P.add_argument("--uki-only", action="store_true", help="Run only the Type #2 identity metadata fixture")
opts = P.parse_args()
OUT = opts.out.resolve()
OUT.mkdir(exist_ok=True, parents=True)
for src in (opts.efi, opts.ovmf_code, opts.ovmf_vars):
    assert src.is_file(), src
FIXTURE = Path(__file__).with_name("efi-fixture.c")
PANEL = (65, 65, 65)
OUTLINE = (244, 150, 115)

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
        cmd = [opts.qemu, "-machine", "q35,accel=tcg", "-m", "256", "-display", "none", "-nic", "none",
               "-serial", "none", "-monitor", "none", "-qmp", "stdio",
               "-drive", f"if=pflash,format=raw,unit=0,readonly=on,file={opts.ovmf_code.resolve()}",
               "-drive", f"if=pflash,format=raw,unit=1,file={vars_fd}",
               "-drive", f"if=virtio,format=raw,file={fat}",
               "-device", "isa-debug-exit,iobase=0xf4,iosize=4",
               "-debugcon", f"file:{self.debug}"]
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
            msg = json.loads(self.proc.stdout.readline())
            if "error" in msg:
                raise RuntimeError(msg)
            if "return" in msg:
                return msg["return"]

    def key(self, key, hold=100):
        self.qmp("human-monitor-command", {"command-line":f"sendkey {key} {hold}"})
        time.sleep(.16)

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

def oled_surfaces(img, tile_count=3):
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
    assert img.getpixel((first_tile_x+12*scale,origin_y+202*scale)) == PANEL
    assert img.getpixel((first_tile_x+(188+12)*scale,origin_y+202*scale)) == (47,47,47)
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

def esp(directory, name, timeout, graph, entries, extra="", counted=False, mock_windows=False, sort_keys=None, linux_entries=()):
    fat = directory / f"{name}.img"
    with fat.open("wb") as f:
        f.truncate(32*1024*1024)
    run(["mkfs.fat", "-F", "16", fat], stdout=subprocess.DEVNULL)
    for folder in ("::/EFI", "::/EFI/BOOT", "::/EFI/Test", "::/loader", "::/loader/entries"):
        run(["mmd", "-i", fat, folder])
    run(["mcopy", "-i", fat, opts.efi, "::/EFI/BOOT/BOOTX64.EFI"])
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
        f.write_text(f"title {title}\nsort-key {sortkey}\n{directive} /EFI/Test/{payload}.efi\n")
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
    osrel.write_text("ID=fedora\nIMAGE_ID=unrelated-appliance\nVERSION_ID=45\nPRETTY_NAME=Workstation test image\n")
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
        assert n_pixels(a,(32,90,164)) > 1800 and visible_tiles(a) == 2
        vm.key("ret")
        vm.expect_payload("third","workstation.efi")
    passed_check("Type #2 mock uses embedded ID even when IMAGE_ID and the display name differ")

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

    brand_entries = [entries[0],("trial.conf","Ubuntu Linux","trial")]
    brand_keys = {"stable.conf":"fedora", "trial.conf":"ubuntu", "rescue.conf":"zz-rescue"}
    graph = esp(tmp,"graph","menu-force","yes",brand_entries,mock_windows=True,sort_keys=brand_keys)
    with VM(tmp,"graph",graph,fresh_vars(tmp,"graph")) as vm:
        a = vm.wait_screen(is_graph,"graphical-picker")
        shortcut_keycaps(a)
        oled_surfaces(a)
        for badge in ((32,90,164),(166,56,35),(33,99,132)):
            assert n_pixels(a,badge) > 1800, badge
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
    passed_check("three distinct Fedora, Ubuntu and automatic Windows icons; Left/Right and Windows fixture boot")

    with VM(tmp,"ubuntu",graph,fresh_vars(tmp,"ubuntu")) as vm:
        vm.wait_screen(is_graph,"ubuntu-start")
        vm.key("right")
        vm.key("ret")
        vm.expect_payload("trial","trial.conf")
    passed_check("Ubuntu metadata decorates the entry without changing the entry selection or payload")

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
        assert n_pixels(a,(59,59,59)) > 1800 and n_pixels(a,(248,162,62)) > 20, "missing neutral Linux penguin badge"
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
        assert n_pixels(p,(32,90,164)) == 0 and n_pixels(p,(80,80,80)) > 1800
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
