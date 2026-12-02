"""Neutralise SDLActivity.setWindowStyle(): SDL posts it asynchronously from
onCreate, i.e. AFTER MainActivity.applyFullscreen(); it adds
FLAG_FORCE_NOT_FULLSCREEN and clears FLAG_FULLSCREEN, which brings the status
bar back on the first launch (resume later only hides it again).

Why a whole-method no-op and not a call-site edit: the command also rewrites
legacy SYSTEM_UI flags and layoutInDisplayCutoutMode; the theme already sets
shortEdges, and MainActivity/PksaImmersive own the window flags here. The
method is only called from SDLActivity.onCreate in this engine, but keeping it
a valid method (instead of deleting the caller) preserves the static symbol if
native code ever resolves it.

Idempotent; backs up the pristine file outside the apktool tree (aapt2/baksmali
must not see stray files) and supports --check / --revert.

Usage:
    python tools/patch_sdl_windowstyle.py           # patch (idempotent)
    python tools/patch_sdl_windowstyle.py --check   # verify, no writes
    python tools/patch_sdl_windowstyle.py --revert  # restore the backup
"""
import io
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(ROOT, "work", "saplay-decompiled")
P = os.path.join(WORK, "smali", "org", "libsdl", "app", "SDLActivity.smali")
BACKUP = os.path.join(ROOT, "work", "patch-backups", "smali", "org",
                      "libsdl", "app", "SDLActivity.smali")
LEGACY_BAK = P + ".pksa-bak"
MARK = "pksa: disabled on purpose"
SIGNATURE = ".method public static setWindowStyle(Z)V"

NEW = """.method public static setWindowStyle(Z)V
    .locals 0

    # pksa: disabled on purpose. SDL sends this command asynchronously from
    # onCreate(), so it ran after MainActivity.applyFullscreen() and re-applied
    # FLAG_FORCE_NOT_FULLSCREEN / cleared FLAG_FULLSCREEN (status bar returned
    # on first launch only). The game always runs fullscreen here.
    return-void
.end method"""


def read_text(path):
    with io.open(path, encoding="utf-8", newline="") as f:
        return f.read()


def write_text(path, text):
    with io.open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def ensure_backup():
    """Keep a pristine copy in work/patch-backups, never inside the smali tree."""
    if os.path.exists(BACKUP):
        return
    parent = os.path.dirname(BACKUP)
    if not os.path.isdir(parent):
        os.makedirs(parent)
    # The first version of this script wrote the backup next to the smali file.
    # Prefer that copy (it predates the patch) and remove it from the build tree.
    if os.path.exists(LEGACY_BAK):
        shutil.copy2(LEGACY_BAK, BACKUP)
    else:
        shutil.copy2(P, BACKUP)
    if os.path.exists(LEGACY_BAK):
        os.remove(LEGACY_BAK)


def method_span(text):
    i = text.find(SIGNATURE)
    if i < 0:
        return None
    j = text.find(".end method", i)
    if j < 0:
        return None
    return i, j + len(".end method")


def patch():
    if not os.path.isfile(P):
        raise SystemExit("SDLActivity.smali not found: " + P)
    text = read_text(P)
    if MARK in text:
        if not os.path.exists(BACKUP) and not os.path.exists(LEGACY_BAK):
            raise SystemExit("already patched but no pristine backup; re-run apktool d")
        ensure_backup()  # also migrates/removes the legacy in-tree .pksa-bak
        print("already patched")
        return 0
    ensure_backup()
    span = method_span(text)
    if span is None:
        raise SystemExit("setWindowStyle(Z)V not found in " + P)
    ensure_backup()
    nl = "\r\n" if "\r\n" in text else "\n"
    text = text[:span[0]] + NEW.replace("\n", nl) + text[span[1]:]
    write_text(P, text)
    print("setWindowStyle neutralised (backup: %s)" % os.path.relpath(BACKUP, ROOT))
    return 0


def check():
    if not os.path.isfile(P):
        print("CHECK FAIL: missing " + P)
        return 1
    if MARK not in read_text(P):
        print("CHECK FAIL: setWindowStyle is not neutralised")
        return 1
    print("CHECK OK: setWindowStyle neutralised")
    return 0


def revert():
    if not os.path.exists(BACKUP):
        print("no backup: " + os.path.relpath(BACKUP, ROOT)
              + " (re-run apktool d for a pristine tree)")
        return 1
    shutil.copy2(BACKUP, P)
    print("restored: " + os.path.relpath(P, ROOT))
    return 0


def main(argv):
    if "--check" in argv:
        return check()
    if "--revert" in argv:
        return revert()
    return patch()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))