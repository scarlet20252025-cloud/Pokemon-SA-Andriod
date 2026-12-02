"""Variant: inside rect, layer0 -> 384 (ground), layer1/2 -> 0 (cleared).

Used with the fast override loop to find which cells draw the stray plank.
"""
import os, struct, sys, zipfile

sys.path.insert(0, r"E:\Games\Pokemon-SA-Andriod\tools")
from _table import parse_table

ROOT = r"E:\Games\Pokemon-SA-Andriod"
SRC = os.path.join(ROOT, "work", "game-slim-nowebp2.zip")
OUT = os.path.join(ROOT, "work", "ovr", "Data", "Map033.rxdata")

rect = [int(v) for v in (sys.argv[1] if len(sys.argv) > 1 else "20,45,30,50").split(",")]
x0, x1, y0, y1 = rect

z = zipfile.ZipFile(SRC)
buf = bytearray(z.read("Data/Map033.rxdata"))
w, h, d, off, nbytes = parse_table(bytes(buf))
arr = list(struct.unpack_from("<%dh" % (w * h * d), buf, off))

changed = 0
for y in range(max(0, y0), min(h, y1)):
    for x in range(max(0, x0), min(w, x1)):
        i0 = y * w + x
        if arr[i0] != 384:
            arr[i0] = 384
            changed += 1
        for layer in (1, 2):
            i = layer * w * h + i0
            if arr[i] != 0:
                arr[i] = 0
                changed += 1
struct.pack_into("<%dh" % len(arr), buf, off, *arr)
os.makedirs(os.path.dirname(OUT), exist_ok=True)
open(OUT, "wb").write(bytes(buf))
print(f"rect={rect} changed={changed} -> {OUT}")