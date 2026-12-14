"""Port branch: rename the on-screen pad slot labels for Mind & Body.

GamepadConfig.SLOT_BUTTON_LABELS holds the short function names drawn on the pad
(确认/取消/功能/上翻页/注册/加速/图鉴/...). Mind & Body is Essentials 21.1 with
mkxp's RGSS1 defaults, so the same slots mean: 使用 / 取消 / 行动 / 上翻页 /
下翻页 / 特殊 / L / R.

Idempotent; `--check` / `--revert` supported.
"""
import io
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, "work", "saplay-decompiled", "smali", "com", "saplay",
                 "rpgm", "gamepad", "GamepadConfig.smali")
BACKUP = os.path.join(ROOT, "work", "patch-backups", "slot-labels",
                      "GamepadConfig.smali")
MARK = "# PKSA: mindbody slot labels"

OLD = """    const-string v1, "\\u786e\\u8ba4"

    const-string v2, "\\u53d6\\u6d88"

    const-string v3, "\\u529f\\u80fd"

    const-string v4, "\\u4e0a\\u7ffb\\u9875"

    const-string v5, "\\u4e0b\\u7ffb\\u9875"

    const-string v6, "\\u6ce8\\u518c"

    const-string v7, "\\u52a0\\u901f"

    const-string v8, "\\u56fe\\u9274"

    const-string v9, "CTRL"

    const-string v10, "ALT"

    const-string v11, "\\u56de\\u8f66"

    const-string v12, "M"

    const-string v13, "N"
"""

NEW = """    # PKSA: mindbody slot labels
    const-string v1, "\\u4f7f\\u7528"

    const-string v2, "\\u53d6\\u6d88"

    const-string v3, "\\u884c\\u52a8"

    const-string v4, "\\u4e0a\\u7ffb\\u9875"

    const-string v5, "\\u4e0b\\u7ffb\\u9875"

    const-string v6, "\\u7279\\u6b8a"

    const-string v7, "L"

    const-string v8, "R"

    const-string v9, "CTRL"

    const-string v10, "ALT"

    const-string v11, "\\u56de\\u8f66"

    const-string v12, "M"

    const-string v13, "N"
"""


def read_text(path):
    with io.open(path, "rb") as f:
        raw = f.read()
    eol = "\r\n" if b"\r\n" in raw else "\n"
    return raw.replace(b"\r\n", b"\n").decode("utf-8"), eol


def write_text(path, text, eol):
    data = text.replace("\n", eol).encode("utf-8")
    with io.open(path, "wb") as f:
        f.write(data)


def patch():
    if not os.path.isfile(P):
        raise SystemExit("GamepadConfig.smali not found: " + P)
    text, eol = read_text(P)
    if MARK in text:
        print("slot labels: already patched")
        return 0
    if OLD not in text:
        raise SystemExit("SLOT_BUTTON_LABELS block not found")
    if not os.path.exists(BACKUP):
        parent = os.path.dirname(BACKUP)
        if parent and not os.path.isdir(parent):
            os.makedirs(parent)
        shutil.copy2(P, BACKUP)
    write_text(P, text.replace(OLD, NEW, 1), eol)
    print("slot labels -> 使用/取消/行动/上翻页/下翻页/特殊/L/R")
    return 0


def check():
    if not os.path.isfile(P):
        print("CHECK FAIL: missing " + P)
        return 1
    text, _ = read_text(P)
    if MARK not in text or "\\u4f7f\\u7528" not in text:
        print("CHECK FAIL: mindbody slot labels missing")
        return 1
    print("CHECK OK: mindbody slot labels")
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