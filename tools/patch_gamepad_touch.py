"""Make GamepadButton consume touch explicitly (vc10361 touch regression).

Evidence from the device: the gear TextView (clickable=true) opens the SAplay
settings dialog, while every GamepadButton (dumpsys `V.ED.....`, i.e. NOT
clickable) does nothing and does not even dim. The custom onTouchEvent returns
true for ACTION_DOWN, but OEM input stacks have been observed to skip the
custom path for non-clickable children; marking the view clickable is the
minimal, non-invasive fix and does not touch the gear/settings path.

Idempotent; backup under work/patch-backups/gamepad-touch/. `--check` /
`--revert` supported.
"""
import io
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, "work", "saplay-decompiled", "smali", "com", "saplay",
                 "rpgm", "gamepad", "GamepadButton.smali")
BACKUP = os.path.join(ROOT, "work", "patch-backups", "gamepad-touch",
                      "GamepadButton.smali")
MARK = "PKSA: clickable"
SIG = (r"\.method[ \t]+(?:[a-z]+[ \t]+)*"
       r"initGamepadButton\(Landroid/util/AttributeSet;Ljava/lang/Integer;\)V")
SNIPPET = """\
    # PKSA: clickable so the platform input stack delivers ACTION_DOWN here;
    # keep it non-focusable so physical gamepad/keyboard focus stays on SDL.
    const/4 v0, 0x1

    invoke-virtual {p0, v0}, Landroid/view/View;->setClickable(Z)V

    const/4 v0, 0x0

    invoke-virtual {p0, v0}, Landroid/view/View;->setFocusable(Z)V

"""


def read_text(path):
    with io.open(path, encoding="utf-8", newline="") as f:
        return f.read()


def write_text(path, text):
    with io.open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def find_method(text):
    m = re.search(r"(?ms)^[ \t]*" + SIG + r"[ \t]*\r?\n.*?^[ \t]*\.end method[ \t]*\r?\n?",
                  text)
    return (m.start(), m.end()) if m else None


def patch():
    if not os.path.isfile(P):
        raise SystemExit("GamepadButton.smali not found: " + P)
    text = read_text(P)
    span = find_method(text)
    if not span:
        raise SystemExit("initGamepadButton not found in " + P)
    if MARK in text[span[0]:span[1]]:
        print("gamepad touch: already patched")
        return 0
    item = text[span[0]:span[1]]
    m = re.search(r"(?m)^[ \t]*\.locals[ \t]+\d+[ \t]*\r?\n", item)
    if not m:
        raise SystemExit("initGamepadButton has no .locals line")
    nl = "\r\n" if "\r\n" in item else "\n"
    snippet = SNIPPET.replace("\n", nl)
    item = item[:m.end()] + snippet + item[m.end():]
    if not os.path.exists(BACKUP):
        parent = os.path.dirname(BACKUP)
        if parent and not os.path.isdir(parent):
            os.makedirs(parent)
        shutil.copy2(P, BACKUP)
    write_text(P, text[:span[0]] + item + text[span[1]:])
    print("gamepad touch: setClickable(true) in initGamepadButton")
    return 0


def check():
    if not os.path.isfile(P):
        print("CHECK FAIL: missing " + P)
        return 1
    span = find_method(read_text(P))
    if not span or MARK not in read_text(P)[span[0]:span[1]]:
        print("CHECK FAIL: GamepadButton is not clickable")
        return 1
    print("CHECK OK: GamepadButton clickable")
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