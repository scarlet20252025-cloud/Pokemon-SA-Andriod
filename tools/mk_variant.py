"""Generate a Map033 variant for the fast override loop.

Usage:
  python tools/mk_variant.py <tag> [--layers 1,2] [--rect x0,x1,y0,y1] [--mode zero|id]

Writes work/ovr/Data/Map033.rxdata (to be pushed to
/sdcard/PKSA-dev/overrides/Data/Map033.rxdata).
"""
import os, struct, sys, zipfile

sys.path.insert(0, r"E:\Games\Pokemon-SA-Andriod\tools")
from _table import parse_table

ROOT = r"E:\Games\Pokemon-SA-Andriod"
SRC = os.path.join(ROOT, "work", "game-slim-nowebp2.zip")
OUT = os.path.join(ROOT, "work", "ovr", "Data", "Map033.rxdata")

tag = sys.argv[1] if len(sys.argv) > 1 else "variant"
layers = [int(v) for v in (sys.argv[2] if len(sys.argv) > 2 else "1,2").split(",")]
rect = [int(v) for v in (sys.argv[3] if len(sys.argv) > 3 else "30,41,10,47").split(",")]
x0, x1, y0, y1 = rect
mode = sys.argv[4] if len(sys.argv) > 4 else "zero"
repl = 384

z = zipfile.ZipFile(SRC)
buf = bytearray(z.read("Data/Map033.rxdata"))
w, h, d, off, nbytes = parse_table(bytes(buf))
arr = list(struct.unpack_from("<%dh" % (w * h * d), buf, off))
changed = 0
for layer in layers:
    base = layer * w * h
    for y in range(max(0, y0), min(h, y1)):
        for x in range(max(0, x0), min(w, x1)):
            i = base + y * w + x
            if mode == "zero":
                if arr[i] != 0:
                    arr[i] = 0
                    changed += 1
            else:
                if arr[i] != repl:
                    arr[i] = repl
                    changed += 1
struct.pack_into("<%dh" % len(arr), buf, off, *arr)
os.makedirs(os.path.dirname(OUT), exist_ok=True)
open(OUT, "wb").write(bytes(buf))
print(f"tag={tag} layers={layers} rect={rect} mode={mode} changed={changed}")
print("wrote", OUT, len(buf), "bytes")