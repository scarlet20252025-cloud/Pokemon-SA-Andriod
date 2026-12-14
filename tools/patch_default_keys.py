"""Bake assets/default-keys.json into GamepadConfig.DEFAULT_KEYS.

The user asked for "the pad I run now" to be the factory default. Keeping the
table in a JSON asset makes that reproducible: edit the JSON, rebuild, and a
fresh install (or "恢复默认键位") gets exactly that mapping.

Slot order is A,B,C,X,Y,Z,L,R,CTRL,ALT,ENTER,M,N (GamepadConfig.SLOT_*).
Idempotent; `--check` / `--revert` supported.
"""
import io
import json
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JSON = os.environ.get("PKSA_KEYS_JSON") or os.path.join(ROOT, "assets", "default-keys.json")
P = os.path.join(ROOT, "work", "saplay-decompiled", "smali", "com", "saplay",
                 "rpgm", "gamepad", "GamepadConfig.smali")
BACKUP = os.path.join(ROOT, "work", "patch-backups", "default-keys",
                      "GamepadConfig.smali")
MARK = "# PKSA: baked default keys"


def read_text(path):
    with io.open(path, encoding="utf-8", newline="") as f:
        return f.read()


def write_text(path, text):
    with io.open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def load_keys():
    data = json.load(io.open(JSON, encoding="utf-8"))
    keys = data["keys"]
    if len(keys) != 13:
        raise SystemExit("default-keys.json: expected 13 keys, got %d" % len(keys))
    for k in keys:
        if not isinstance(k, int) or k < 0 or k > 0x200:
            raise SystemExit("default-keys.json: bad keycode %r" % (k,))
    return keys


def array_block(text):
    # match only the label line; "fill-array-data v1, :array_0" also contains
    # the text and must not be mistaken for the label.
    m = re.search(r"(?m)^[ \t]*:array_0[ \t]*\r?$", text)
    if not m:
        raise SystemExit(":array_0 not found")
    i = text.rfind("\n", 0, m.start()) + 1
    j = text.find(".end array-data", i)
    if j < 0:
        raise SystemExit(":array_0 end not found")
    j = text.find("\n", j) + 1
    return i, j


def current_values(text):
    i, j = array_block(text)
    return [int(v, 16) for v in re.findall(r"^\s+(0x[0-9a-fA-F]+)\s*$",
                                           text[i:j], re.M)]


def patch():
    if not os.path.isfile(P):
        raise SystemExit("GamepadConfig.smali not found: " + P)
    if not os.path.isfile(JSON):
        raise SystemExit("assets/default-keys.json not found")
    keys = load_keys()
    text = read_text(P)
    if current_values(text) == keys:
        print("default keys: already baked (%s)" %
              ", ".join("0x%02x" % k for k in keys))
        return 0
    i, j = array_block(text)
    nl = "\r\n" if "\r\n" in text[i:j] else "\n"
    lines = ["    :array_0", "    .array-data 4"]
    lines += ["        0x%02x" % k for k in keys]
    lines += ["    .end array-data", ""]
    block = nl.join(lines)
    if not os.path.exists(BACKUP):
        parent = os.path.dirname(BACKUP)
        if parent and not os.path.isdir(parent):
            os.makedirs(parent)
        shutil.copy2(P, BACKUP)
    text = text[:i] + block + text[j:]
    # keep a human-readable marker near the method, purely informational
    if MARK not in text:
        text = text.replace(".method public constructor <init>()V",
                            MARK + "\n.method public constructor <init>()V", 1)
    write_text(P, text)
    print("default keys: baked %s" % ", ".join("0x%02x" % k for k in keys))
    return 0


def check():
    if not os.path.isfile(P):
        print("CHECK FAIL: missing " + P)
        return 1
    try:
        keys = load_keys()
    except Exception as e:
        print("CHECK FAIL: " + str(e))
        return 1
    if current_values(read_text(P)) != keys:
        print("CHECK FAIL: DEFAULT_KEYS does not match assets/default-keys.json")
        return 1
    print("CHECK OK: DEFAULT_KEYS matches assets/default-keys.json")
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