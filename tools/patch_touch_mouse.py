"""Forward surface touches to SDL as absolute mouse events.

The SA fork added mouse-driven UI (campfire picnic: the game draws a hand cursor
and reads System.mouse_x / System.mouse_y + Input mouse buttons). An Android
phone has no mouse, and mkxp only fills its mouse state from SDL_MOUSE events -
fingers go to touchState, never to the mouse. So those menus cannot be operated
with the virtual pad.

SDLActivity already exposes `public static native void onNativeMouse(int button,
int action, float x, float y, boolean relative)`. Calling it from the surface's
onTouch with the touch position gives the game a real left-click at that point
(drag = press-move-release).

The behaviour is behind SDLSurface.pksaTouchMouse (default on) so the settings
sheet can turn it off if a scene reacts badly to stray clicks. The conversion
lives in a helper method so onTouch's registers keep their original types (an
inline float write made ART's verifier reject such methods before).

Also calls PksaSettingsDialog.applyTouchMousePref() from MainActivity.onCreate so
the persisted switch value is in effect before the game starts.

Idempotent; `--check` / `--revert` supported.
"""
import io
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, "work", "saplay-decompiled", "smali", "org", "libsdl",
                 "app", "SDLSurface.smali")
MAIN = os.path.join(ROOT, "work", "saplay-decompiled", "smali", "com", "saplay",
                    "rpgm", "MainActivity.smali")
BACKUP = os.path.join(ROOT, "work", "patch-backups", "touch-mouse")
MARK = "# PKSA: touch -> mouse"

HEADER_OLD = '.source "SDLSurface.java"\n'
HEADER_NEW = """\
.source "SDLSurface.java"

# PKSA: touch -> mouse switch (default on, toggled from the settings sheet).
.field public static pksaTouchMouse:Z

.method static constructor <clinit>()V
    .locals 1

    const/4 v0, 0x1

    sput-boolean v0, Lorg/libsdl/app/SDLSurface;->pksaTouchMouse:Z

    return-void
.end method
"""

HELPER = """\
# PKSA: touch -> mouse helper.
.method private static pksaTouchToMouse(Landroid/view/MotionEvent;)V
    .locals 6

    sget-boolean v5, Lorg/libsdl/app/SDLSurface;->pksaTouchMouse:Z

    if-nez v5, :cond_0

    invoke-virtual {p0}, Landroid/view/MotionEvent;->getActionMasked()I

    move-result v0

    invoke-virtual {p0}, Landroid/view/MotionEvent;->getX()F

    move-result v1

    invoke-virtual {p0}, Landroid/view/MotionEvent;->getY()F

    move-result v2

    const/4 v3, 0x1

    const/4 v4, 0x0

    invoke-static {v3, v0, v1, v2, v4}, Lorg/libsdl/app/SDLActivity;->onNativeMouse(IIFFZ)V

    :cond_0
    return-void
.end method

.method public onTouch(Landroid/view/View;Landroid/view/MotionEvent;)Z
    .locals 11

    # PKSA: touch -> mouse - mouse menus (campfire picnic) need SDL mouse events.
    invoke-static {p2}, Lorg/libsdl/app/SDLSurface;->pksaTouchToMouse(Landroid/view/MotionEvent;)V
"""

ANCHOR = """\
.method public onTouch(Landroid/view/View;Landroid/view/MotionEvent;)Z
    .locals 11
"""

MAIN_ANCHOR = "    :cond_pksa_z\n"
MAIN_NEW = """\
    :cond_pksa_z

    # PKSA: hand the game a real mouse for its mouse-driven scenes.
    invoke-static {p0}, Lcom/saplay/rpgm/PksaSettingsDialog;->applyTouchMousePref(Landroid/app/Activity;)V
"""


def read_universal(path):
    with io.open(path, encoding="utf-8", newline=None) as f:
        return f.read()


def write(path, text, crlf):
    with io.open(path, "w", encoding="utf-8",
                 newline="\r\n" if crlf else "\n") as f:
        f.write(text)


def backup(path, sub):
    dst = os.path.join(BACKUP, sub)
    if os.path.exists(dst):
        return
    parent = os.path.dirname(dst)
    if parent and not os.path.isdir(parent):
        os.makedirs(parent)
    shutil.copy2(path, dst)


def patch():
    if not os.path.isfile(P) or not os.path.isfile(MAIN):
        raise SystemExit("smali files not found")
    surf = read_universal(P)
    main = read_universal(MAIN)
    if MARK in surf and "applyTouchMousePref" in main:
        print("touch->mouse: already patched")
        return 0
    if MARK not in surf:
        if ANCHOR not in surf:
            raise SystemExit("onTouch anchor not found (shape changed)")
        if HEADER_OLD not in surf:
            raise SystemExit("class header anchor not found")
        backup(P, os.path.join("SDLSurface.smali"))
        surf = surf.replace(HEADER_OLD, HEADER_NEW, 1)
        surf = surf.replace(ANCHOR, HELPER, 1)
        write(P, surf, True)
    if "applyTouchMousePref" not in main:
        if MAIN_ANCHOR not in main:
            raise SystemExit("onCreate anchor not found")
        backup(MAIN, os.path.join("MainActivity.smali"))
        main = main.replace(MAIN_ANCHOR, MAIN_NEW, 1)
        write(MAIN, main, False)
    print("touch->mouse: surface touches now produce SDL mouse events")
    return 0


def check():
    ok = True
    if not os.path.isfile(P) or MARK not in read_universal(P):
        print("CHECK FAIL: SDLSurface touch->mouse missing")
        ok = False
    if not os.path.isfile(MAIN) or "applyTouchMousePref" not in read_universal(MAIN):
        print("CHECK FAIL: MainActivity does not apply the touch-mouse pref")
        ok = False
    if ok:
        print("CHECK OK: touch->mouse present (switch pksaTouchMouse)")
        return 0
    return 1


def revert():
    n = 0
    for sub, dst in (("SDLSurface.smali", P), ("MainActivity.smali", MAIN)):
        src = os.path.join(BACKUP, sub)
        if os.path.exists(src):
            shutil.copy2(src, dst)
            n += 1
    print("reverted %d file(s)" % n)
    return 0 if n else 1


def main(argv):
    if "--check" in argv:
        return check()
    if "--revert" in argv:
        return revert()
    return patch()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))