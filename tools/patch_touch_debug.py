"""Temporary touch-chain logging for the SAplay shell (diagnostic only).

Injects `Log.i("PKSA-Touch", event.toString())` at three layers:
  1. MainActivity.dispatchTouchEvent  -> did the Activity see the touch at all?
  2. com.saplay.rpgm.gamepad.GamepadButton.onTouchEvent -> did a virtual key win?
  3. org.libsdl.app.SDLSurface.onTouch -> did the surface get what was left?

Idempotent, backs up each file under work/patch-backups/touch-debug/.
Build with `-TouchDebug`; any normal build calls `--revert` first, so the logs
never leak into a shipped APK.

Usage:
    python tools/patch_touch_debug.py
    python tools/patch_touch_debug.py --revert
    python tools/patch_touch_debug.py --check
"""
import io
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(ROOT, "work", "saplay-decompiled")
BACKUP = os.path.join(ROOT, "work", "patch-backups", "touch-debug")
MAIN = os.path.join(WORK, "smali", "com", "saplay", "rpgm", "MainActivity.smali")
BUTTON = os.path.join(WORK, "smali", "com", "saplay", "rpgm", "gamepad",
                      "GamepadButton.smali")
SURFACE = os.path.join(WORK, "smali", "org", "libsdl", "app", "SDLSurface.smali")
MARK = "PKSA-Touch"

MAIN_RE = (r"\.method[ \t]+(?:[a-z]+[ \t]+)*"
           r"dispatchTouchEvent\(Landroid/view/MotionEvent;\)Z")
BUTTON_RE = (r"\.method[ \t]+(?:[a-z]+[ \t]+)*"
             r"onTouchEvent\(Landroid/view/MotionEvent;\)Z")
SURFACE_RE = (r"\.method[ \t]+(?:[a-z]+[ \t]+)*"
              r"onTouch\(Landroid/view/View;Landroid/view/MotionEvent;\)Z")

SNIPPET = """\
    const-string v0, "PKSA-Touch"

    invoke-virtual {EVENT}, Landroid/view/MotionEvent;->toString()Ljava/lang/String;

    move-result-object v1

    invoke-static {v0, v1}, Landroid/util/Log;->e(Ljava/lang/String;Ljava/lang/String;)I

"""


def read_text(path):
    with io.open(path, encoding="utf-8", newline="") as f:
        return f.read()


def write_text(path, text):
    with io.open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def backup_path(path):
    return os.path.join(BACKUP, os.path.relpath(path, WORK))


def backup(path):
    """Keep the pre-debug file; refresh it if the tree changed since the last
    -TouchDebug build (the immersive patch may have added code in between)."""
    dst = backup_path(path)
    if os.path.exists(dst) and MARK in read_text(path):
        return  # already patched; the existing backup is the pristine one
    parent = os.path.dirname(dst)
    if parent and not os.path.isdir(parent):
        os.makedirs(parent)
    shutil.copy2(path, dst)


def find_method(text, sig):
    m = re.search(r"(?ms)^[ \t]*" + sig + r"[ \t]*\r?\n.*?^[ \t]*\.end method[ \t]*\r?\n?",
                  text)
    return (m.start(), m.end()) if m else None


def add_log(text, sig, event_reg, extra_locals):
    span = find_method(text, sig)
    if not span:
        raise SystemExit("method not found: " + sig)
    body = text[span[0]:span[1]]
    if MARK in body:
        return text, False
    m = re.search(r"(?m)^([ \t]*\.locals[ \t]+)(\d+)([ \t]*\r?\n)", body)
    if m:
        n = int(m.group(2)) + extra_locals
        body = body[:m.start()] + m.group(1) + str(n) + m.group(3) + body[m.end():]
    else:
        m = re.search(r"(?m)^([ \t]*\.registers[ \t]+)(\d+)([ \t]*\r?\n)", body)
        if not m:
            raise SystemExit("no .locals/.registers in " + sig)
        n = int(m.group(2)) + extra_locals
        body = body[:m.start()] + m.group(1) + str(n) + m.group(3) + body[m.end():]
    at = m.end()
    nl = "\r\n" if "\r\n" in text else "\n"
    snippet = SNIPPET.replace("EVENT", event_reg).replace("\n", nl)
    body = body[:at] + snippet + body[at:]
    return text[:span[0]] + body + text[span[1]:], True


def patch():
    changed = []
    text = read_text(MAIN)
    backup(MAIN)
    new, did = add_log(text, MAIN_RE, "p1", 2)
    if did:
        write_text(MAIN, new)
        changed.append("MainActivity.dispatchTouchEvent")

    text = read_text(BUTTON)
    backup(BUTTON)
    new, did = add_log(text, BUTTON_RE, "p1", 2)
    if did:
        write_text(BUTTON, new)
        changed.append("GamepadButton.onTouchEvent")

    text = read_text(SURFACE)
    backup(SURFACE)
    new, did = add_log(text, SURFACE_RE, "p2", 2)
    if did:
        write_text(SURFACE, new)
        changed.append("SDLSurface.onTouch")

    print("touch debug: " + (", ".join(changed) if changed else "already patched"))
    return 0


def revert():
    restored = []
    for path in (MAIN, BUTTON, SURFACE):
        bak = backup_path(path)
        # Only undo OUR change: if another patch (e.g. --LegacyImmersive) has
        # already replaced the file, restoring a stale debug backup would undo
        # that patch too.
        if not os.path.exists(bak) or not os.path.exists(path):
            continue
        if MARK not in read_text(path):
            continue
        shutil.copy2(bak, path)
        restored.append(os.path.relpath(path, ROOT))
    print("touch debug reverted: " + (", ".join(restored) if restored else "nothing"))
    return 0


def check():
    ok = True
    for path, sig in ((MAIN, MAIN_RE), (BUTTON, BUTTON_RE), (SURFACE, SURFACE_RE)):
        text = read_text(path)
        span = find_method(text, sig)
        if not span or MARK not in text[span[0]:span[1]]:
            print("CHECK FAIL: " + os.path.relpath(path, ROOT))
            ok = False
    print("CHECK OK: touch debug in place" if ok else "CHECK FAILED")
    return 0 if ok else 1


def main(argv):
    if "--revert" in argv:
        return revert()
    if "--check" in argv:
        return check()
    return patch()


if __name__ == "__main__":
    sys.exit(main(sys.argv))