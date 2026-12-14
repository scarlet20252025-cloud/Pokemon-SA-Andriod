"""Mind & Body pad labels (GamepadConfig.SLOT_BUTTON_LABELS).

This game's Input module maps USE/BACK/ACTION/JUMPUP/JUMPDOWN/SPECIAL/AUX1/AUX2
to C/B/A/X/Y/Z/L/R, i.e. Z / X / LeftShift / A / S / D / Q / W on the keyboard.
The SAplay pad was labelled for Pokemon SA (上翻页/下翻页/注册/加速/图鉴), so the
labels shown on screen must be swapped for this game's functions.

Idempotent; `--check` / `--revert` supported.
"""
import io
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, "work", "saplay-decompiled", "smali", "com", "saplay",
                 "rpgm", "gamepad", "GamepadConfig.smali")
BACKUP = os.path.join(ROOT, "work", "patch-backups", "mindbody-keys",
                      "GamepadConfig.smali")
MARK = "# PKSA: mindbody slot labels"

# escaped forms used by smali (\uXXXX)
LABELS = ["\u4f7f\u7528", "\u8fd4\u56de", "\u884c\u52a8", "\u8df3\u8dc3\u4e0a",
          "\u8df3\u8dc3\u4e0b", "\u7279\u6b8a", "AUX1", "AUX2", "CTRL", "ALT",
          "\u56de\u8f66", "M", "N"]


def esc(s):
    return "".join("\\u%04x" % ord(c) if ord(c) > 127 else c for c in s)


def block():
    lines = [MARK]
    for i, s in enumerate(LABELS):
        lines.append('    const-string v%d, "%s"' % (i + 1, esc(s)))
        lines.append("")
    lines += [
        "    .line 77",
        "    filled-new-array/range {v1 .. v13}, [Ljava/lang/String;",
        "",
        "    move-result-object v0",
        "",
        "    sput-object v0, Lcom/saplay/rpgm/gamepad/GamepadConfig;->SLOT_BUTTON_LABELS:[Ljava/lang/String;",
    ]
    return "\n".join(lines)


def read(path):
    with io.open(path, encoding="utf-8", newline=None) as f:
        return f.read()


def write(path, text):
    with io.open(path, "w", encoding="utf-8", newline="\r\n") as f:
        f.write(text)


def patch():
    if not os.path.isfile(P):
        raise SystemExit("GamepadConfig.smali not found: " + P)
    t = read(P)
    start = t.find(MARK)
    if start < 0:
        start = t.find("    const-string v1, \"\\u4f7f\\u7528\"")
        if start < 0:
            raise SystemExit("mindbody label block not found")
        # include a leading blank line
        start = t.rfind("\n", 0, start - 1)
    end = t.find("sput-object v0, Lcom/saplay/rpgm/gamepad/GamepadConfig;->SLOT_BUTTON_LABELS:[Ljava/lang/String;", start)
    if end < 0:
        raise SystemExit("SLOT_BUTTON_LABELS anchor not found")
    end = t.find("\n", end) + 1
    if not os.path.exists(BACKUP):
        parent = os.path.dirname(BACKUP)
        if parent and not os.path.isdir(parent):
            os.makedirs(parent)
        shutil.copy2(P, BACKUP)
    t = t[:start] + block() + "\n" + t[end:]
    write(P, t)
    print("mindbody labels: 使用/返回/行动/跳跃上/跳跃下/特殊/AUX1/AUX2")
    return 0


def check():
    if not os.path.isfile(P):
        print("CHECK FAIL: missing GamepadConfig.smali")
        return 1
    t = read(P)
    ok = MARK in t and esc("\u8df3\u8dc3\u4e0a") in t and esc("\u8fd4\u56de") in t
    print("CHECK OK: mindbody labels" if ok else "CHECK FAIL: labels not applied")
    return 0 if ok else 1


def revert():
    if not os.path.exists(BACKUP):
        print("no backup")
        return 1
    shutil.copy2(BACKUP, P)
    print("reverted")
    return 0


def main(argv):
    if "--check" in argv:
        return check()
    if "--revert" in argv:
        return revert()
    return patch()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
