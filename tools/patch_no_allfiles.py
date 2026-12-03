"""Remove the base game's startup "all files access" gate (deploy variant).

The stock MainActivity asks for MANAGE_EXTERNAL_STORAGE on every cold start
(SDK >= 30) and jumps to the system settings page when it is not granted.
The deploy build keeps all game data in files/game and mounts the APK asset
zip by fd, so public storage is not required; save backups fall back to the
app-specific external dir. Dropping the gate removes the settings page and
the black screen after returning from it.

Idempotent: if the settings intent string is gone, nothing is done.
Backs up MainActivity.smali under work/patch-backups/no-allfiles/.

Usage:
    python tools/patch_no_allfiles.py
    python tools/patch_no_allfiles.py --check
"""
import io
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(ROOT, "work", "saplay-decompiled")
MAIN = os.path.join(WORK, "smali", "com", "saplay", "rpgm", "MainActivity.smali")
BACKUP = os.path.join(ROOT, "work", "patch-backups", "no-allfiles")
MARK = "MANAGE_APP_ALL_FILES_ACCESS_PERMISSION"


def read_text(path):
    with io.open(path, encoding="utf-8", newline="") as f:
        return f.read()


def write_text(path, text):
    with io.open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def find_block(lines):
    """Return (start, end) 0-based [start:end] of the permission branch.

    Layout in the decompiled tree (line numbers shift between builds):
        :goto_0
        sget p1, Build$VERSION->SDK_INT:I
        const/16 v0, 0x1e
        if-lt p1, v0, :cond_1
        ... isExternalStorageManager / MANAGE_APP_ALL_FILES ... startActivityForResult
        .line 273
        :cond_1
    """
    start = None
    for i, line in enumerate(lines):
        if line.strip() == ":goto_0":
            # the permission branch starts right after this label
            start = i + 1
            break
    if start is None:
        return None
    end = None
    for j in range(start, min(start + 80, len(lines))):
        if lines[j].strip() == ":cond_1":
            end = j
            break
    if end is None:
        return None
    seg = "".join(lines[start:end])
    if MARK not in seg or "isExternalStorageManager" not in seg:
        return None
    return start, end


def main():
    check = "--check" in sys.argv
    if not os.path.isfile(MAIN):
        print("no-allfiles: MainActivity.smali not found")
        return 1
    text = read_text(MAIN)
    if MARK not in text:
        print("no-allfiles: already patched")
        return 0
    lines = text.splitlines(True)
    block = find_block(lines)
    if not block:
        print("no-allfiles: permission block not found (unexpected layout)")
        return 1
    if check:
        print("no-allfiles: would patch lines %d..%d" % (block[0] + 1, block[1]))
        return 0
    os.makedirs(BACKUP, exist_ok=True)
    shutil.copy2(MAIN, os.path.join(BACKUP, "MainActivity.smali.bak"))
    start, end = block
    del lines[start:end]
    write_text(MAIN, "".join(lines))
    print("no-allfiles: removed lines %d..%d" % (start + 1, end))
    return 0


if __name__ == "__main__":
    sys.exit(main())