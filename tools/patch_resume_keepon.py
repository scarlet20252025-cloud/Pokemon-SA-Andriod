"""Standby hardening for the SDL surface (vivo V1824A black/rotated frame).

Two shell-level changes, both in MainActivity.onResume:

1. FLAG_KEEP_SCREEN_ON while the game is in front. The screen turning off is
   what destroys the SDL surface; on this ROM the engine comes back with a
   blank/rotated frame until the surface is rebuilt.
2. mSizePushedOnFocus = false, so the author's onWindowFocusChanged() pushes
   the real surface size again after every resume (it was once-per-process).

Idempotent; `--check` / `--revert` supported.
"""
import io
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, "work", "saplay-decompiled", "smali", "com", "saplay",
                 "rpgm", "MainActivity.smali")
BACKUP = os.path.join(ROOT, "work", "patch-backups", "resume-keepon",
                      "MainActivity.smali")
MARK = "# PKSA: keep screen on"

OLD = """\
.method protected onResume()V
    .locals 0

    invoke-super {p0}, Lorg/libsdl/app/SDLActivity;->onResume()V

    invoke-direct {p0}, Lcom/saplay/rpgm/MainActivity;->applyFullscreen()V

    return-void
.end method"""

NEW = """\
.method protected onResume()V
    .locals 3

    invoke-super {p0}, Lorg/libsdl/app/SDLActivity;->onResume()V

    invoke-direct {p0}, Lcom/saplay/rpgm/MainActivity;->applyFullscreen()V

    # PKSA: keep screen on - screen-off destroys the SDL surface and this ROM
    # brings it back blank/rotated until something forces a rebuild.
    const/4 v0, 0x0

    iput-boolean v0, p0, Lcom/saplay/rpgm/MainActivity;->mSizePushedOnFocus:Z

    invoke-virtual {p0}, Lcom/saplay/rpgm/MainActivity;->getWindow()Landroid/view/Window;

    move-result-object v0

    const/16 v1, 0x80

    invoke-virtual {v0, v1}, Landroid/view/Window;->addFlags(I)V

    return-void
.end method"""


def read_text(path):
    with io.open(path, encoding="utf-8", newline="") as f:
        return f.read()


def write_text(path, text):
    with io.open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def patch():
    if not os.path.isfile(P):
        raise SystemExit("MainActivity.smali not found: " + P)
    text = read_text(P)
    if MARK in text:
        print("resume keep-on: already patched")
        return 0
    if OLD not in text:
        raise SystemExit("onResume anchor not found (shape changed)")
    if not os.path.exists(BACKUP):
        parent = os.path.dirname(BACKUP)
        if parent and not os.path.isdir(parent):
            os.makedirs(parent)
        shutil.copy2(P, BACKUP)
    write_text(P, text.replace(OLD, NEW, 1))
    print("resume keep-on: FLAG_KEEP_SCREEN_ON + size re-push")
    return 0


def check():
    if not os.path.isfile(P):
        print("CHECK FAIL: missing " + P)
        return 1
    text = read_text(P)
    if MARK not in text or "0x80" not in text or "mSizePushedOnFocus" not in text:
        print("CHECK FAIL: keep-screen-on / size re-arm missing")
        return 1
    print("CHECK OK: keep-screen-on + resume size re-arm")
    return 0


def revert():
    if not os.path.exists(BACKUP):
        print("no backup: " + os.path.relpath(BACKUP, ROOT))
        return 1
    shutil.copy2(BACKUP, P)
    print("reverted: " + os.path.relpath(P, ROOT))
    return 0


def main(argv):
    if "--check" in argv:
        return check()
    if "--revert" in argv:
        return revert()
    return patch()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))