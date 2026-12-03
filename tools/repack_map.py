"""Replace one entry inside the game data zip (for hand-edited map files).

The game zip uses GBK entry names without the UTF-8 flag, which Python's
zipfile cannot write back byte-for-byte (it re-encodes as UTF-8). Bandizip's
console tool deletes and re-adds the entry while keeping every other entry's
name/order intact, so this script drives `bz d` + `bz a`.

Usage:
    python tools/repack_map.py --zip work/game-fd3-opt.zip \
        --entry Data/Map033.rxdata --file work/edit/Map033.rxdata \
        --out work/game-fd3-custom.zip

    # verify a replacement without keeping the archive
    python tools/repack_map.py ... --dry-run

After it writes the custom zip, build with:
    tools\\build-standalone.ps1 -Mode deploy -GameZip work\\game-fd3-custom.zip
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

BZ = r"C:\Program Files\Bandizip\bz.exe"


def entry_count(path):
    with zipfile.ZipFile(path) as z:
        return len(z.infolist())


def run_bz(args, cwd):
    cmd = [BZ] + args
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    out = (p.stdout or "") + (p.stderr or "")
    if p.returncode != 0:
        raise RuntimeError("bz failed (%d): %s\n%s" % (p.returncode, " ".join(cmd), out[-800:]))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", required=True)
    ap.add_argument("--entry", required=True, help="zip entry path, e.g. Data/Map033.rxdata")
    ap.add_argument("--file", required=True, help="replacement file on disk")
    ap.add_argument("--out", required=True)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    if not os.path.isfile(a.zip):
        sys.exit("zip not found: " + a.zip)
    if not os.path.isfile(a.file):
        sys.exit("replacement not found: " + a.file)
    with zipfile.ZipFile(a.zip) as z:
        names = z.namelist()
    if a.entry not in names:
        sys.exit("entry not in zip: " + a.entry)
    before = len(names)

    rel = a.entry.replace("/", "\\")
    tmp = tempfile.mkdtemp(prefix="pksa-map-")
    try:
        target = os.path.join(tmp, *a.entry.split("/"))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copy2(a.file, target)

        if a.dry_run:
            print("dry-run: would replace %s (%d bytes) in %s" %
                  (a.entry, os.path.getsize(a.file), a.zip))
            return

        if os.path.exists(a.out):
            os.remove(a.out)
        shutil.copy2(a.zip, a.out)
        out_abs = os.path.abspath(a.out)

        # delete then add, both relative to the staging dir so the entry keeps
        # the Data/Map033.rxdata path inside the archive
        run_bz(["d", "-y", out_abs, rel], tmp)
        run_bz(["a", "-y", out_abs, rel], tmp)

        after = entry_count(a.out)
        if after != before:
            sys.exit("entry count changed: %d -> %d" % (before, after))
        print("replaced %s in %s" % (a.entry, a.out))
        print("  size %d bytes, entries %d" % (os.path.getsize(a.out), after))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()