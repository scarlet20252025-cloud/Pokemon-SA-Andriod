"""Write the PKSA visual assets that live inside the decompiled tree.

The decompiled `work/saplay-decompiled` tree is gitignored, so the look of the
floating ball and the in-game edit bar must be reproducible from the repo.
This script rewrites the four files the build actually packages:

  res/drawable/gamepad_gear_bg.xml    - Pokeball logo (red/white halves + ring)
  res/layout/gamepad_layout.xml       - gear TextView without the "⚙" glyph
  res/drawable/gamepad_edit_bar_bg.xml- dark rounded bar (sheet palette)
  res/drawable/gamepad_edit_done_bg.xml- control-yellow rounded button

Idempotent; `--check` verifies, `--revert` restores the backups.
"""
import io
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, "work", "saplay-decompiled", "res")
BACKUP = os.path.join(ROOT, "work", "patch-backups", "visual-assets")

GEAR_BG = """<?xml version="1.0" encoding="utf-8"?>
<!-- PKSA: floating-ball logo is the same Pokeball the settings header draws
     (pumpBall in PksaSettingsDialog): red top, light bottom, dark band.
     The two halves stop at r=15.2 and the ring is stroked on top of them, so
     no red/white can bleed outside the black outline. -->
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="34dp"
    android:height="34dp"
    android:viewportWidth="34"
    android:viewportHeight="34">
    <path
        android:fillColor="#F2F1F5"
        android:pathData="M1.8,17 A15.2,15.2 0 0,0 32.2,17 Z" />
    <path
        android:fillColor="#E2302A"
        android:pathData="M1.8,17 A15.2,15.2 0 0,1 32.2,17 Z" />
    <path
        android:fillColor="#16161E"
        android:pathData="M2,15.7 H32 V18.3 H2 Z" />
    <path
        android:fillColor="#00000000"
        android:strokeColor="#16161E"
        android:strokeWidth="1.7"
        android:pathData="M17,1.8 A15.2,15.2 0 1,1 16.99,1.8 Z" />
    <path
        android:fillColor="#16161E"
        android:pathData="M17,12.3 A4.7,4.7 0 1,1 16.99,12.3 Z" />
    <path
        android:fillColor="#F2F1F5"
        android:pathData="M17,14.1 A2.9,2.9 0 1,1 16.99,14.1 Z" />
</vector>
"""

EDIT_BAR = """<?xml version="1.0" encoding="utf-8"?>
<!-- PKSA: same palette as the settings sheet (card #1E1C25 on #0E0D11). -->
<shape android:shape="rectangle"
  xmlns:android="http://schemas.android.com/apk/res/android">
    <solid android:color="#F21E1C25" />
    <corners android:radius="14.0dp" />
    <stroke android:width="1.0dp" android:color="#22FFFFFF" />
</shape>
"""

EDIT_DONE = """<?xml version="1.0" encoding="utf-8"?>
<!-- PKSA: control accent (#FFCB05) with dark text, matching the sheet. -->
<shape android:shape="rectangle"
  xmlns:android="http://schemas.android.com/apk/res/android">
    <solid android:color="#FFCB05" />
    <corners android:radius="10.0dp" />
</shape>
"""

FILES = {
    "drawable/gamepad_gear_bg.xml": GEAR_BG,
    "drawable/gamepad_edit_bar_bg.xml": EDIT_BAR,
    "drawable/gamepad_edit_done_bg.xml": EDIT_DONE,
}


def read_text(path):
    with io.open(path, encoding="utf-8", newline="") as f:
        return f.read()


def write_text(path, text):
    parent = os.path.dirname(path)
    if parent and not os.path.isdir(parent):
        os.makedirs(parent)
    with io.open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def backup(path):
    rel = os.path.relpath(path, os.path.join(ROOT, "work", "saplay-decompiled"))
    dst = os.path.join(BACKUP, rel)
    if os.path.exists(dst):
        return
    parent = os.path.dirname(dst)
    if parent and not os.path.isdir(parent):
        os.makedirs(parent)
    if os.path.exists(path):
        shutil.copy2(path, dst)


def patch_layout():
    p = os.path.join(RES, "layout", "gamepad_layout.xml")
    t = read_text(p)
    orig = t
    t = t.replace('android:text="⚙"', "", 1)
    t = t.replace('android:text="&#9881;"', "", 1)
    if t != orig:
        backup(p)
        write_text(p, t)
        return True
    return False


def patch():
    changed = 0
    for rel, content in FILES.items():
        p = os.path.join(RES, rel.replace("/", os.sep))
        old = read_text(p) if os.path.exists(p) else ""
        if old != content:
            backup(p)
            write_text(p, content)
            changed += 1
    if patch_layout():
        changed += 1
    print("visual assets: %d file(s) written" % changed)
    return 0


def check():
    bad = []
    for rel, content in FILES.items():
        p = os.path.join(RES, rel.replace("/", os.sep))
        if not os.path.exists(p) or read_text(p) != content:
            bad.append(rel)
    p = os.path.join(RES, "layout", "gamepad_layout.xml")
    if os.path.exists(p) and ('android:text="⚙"' in read_text(p)
                              or 'android:text="&#9881;"' in read_text(p)):
        bad.append("layout/gamepad_layout.xml (gear glyph)")
    if bad:
        print("CHECK FAIL: " + ", ".join(bad))
        return 1
    print("CHECK OK: Pokeball logo, gear label removed, edit-bar palette")
    return 0


def revert():
    if not os.path.isdir(BACKUP):
        print("no backups: " + os.path.relpath(BACKUP, ROOT))
        return 1
    dst_root = os.path.join(ROOT, "work", "saplay-decompiled")
    n = 0
    for dirpath, _, names in os.walk(BACKUP):
        for name in names:
            src = os.path.join(dirpath, name)
            rel = os.path.relpath(src, BACKUP)
            shutil.copy2(src, os.path.join(dst_root, rel))
            n += 1
    print("reverted %d file(s)" % n)
    return 0


def main(argv):
    if "--check" in argv:
        return check()
    if "--revert" in argv:
        return revert()
    return patch()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))