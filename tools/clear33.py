"""Generic Map033 cell clearer for the fast override loop.

Usage: python tools/clear33.py <layers> <x0,x1,y0,y1> [mode]
  layers: e.g. "1" or "1,2"
  mode:   zero (default) | ground (layer0 cells -> 384)
Writes work/ovr/Data/Map033.rxdata
"""
import os, struct, sys, zipfile

sys.path.insert(0, r"E:\Games\Pokemon-SA-Andriod\tools")
from _table import parse_table

ROOT = r"E:\Games\Pokemon-SA-Andriod"
SRC = os.path.join(ROOT, "work", "game-slim-nowebp2.zip")
OUT = os.path.join(ROOT, "work", "ovr", "Data", "Map033.rxdata")

layers = [int(v) for v in sys.argv[1].split(",")]
x0, x1, y0, y1 = [int(v) for v in sys.argv[2].split(",")]
mode = sys.argv[3] if len(sys.argv) > 3 else "zero"

z = zipfile.ZipFile(SRC)
buf = bytearray(z.read("Data/Map033.rxdata"))
w, h, d, off, nb = parse_table(bytes(buf))
arr = list(struct.unpack_from("<%dh" % (w * h * d), buf, off))
changed = 0
for layer in layers:
    for y in range(max(0, y0), min(h, y1)):
        for x in range(max(0, x0), min(w, x1)):
            i = layer * w * h + y * w + x
            tgt = 384 if (mode == "ground" and layer == 0) else 0
            if arr[i] != tgt:
                arr[i] = tgt
                changed += 1
struct.pack_into("<%dh" % len(arr), buf, off, *arr)
os.makedirs(os.path.dirname(OUT), exist_ok=True)
open(OUT, "wb").write(bytes(buf))
print(f"layers={layers} rect=({x0},{x1},{y0},{y1}) mode={mode} changed={changed}")