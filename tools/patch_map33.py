"""Patch Map033: blank the suspected stretched-bridge mosaic block.

Region x=32..37, y=35..43 on layer 0, tile ids in 1220..1245 (the mosaic that
renders as the wooden strip) -> replaced with 384 (dominant surrounding tile).
Same byte length, so the surrounding Marshal stream is untouched.
"""
import os, struct, sys, zipfile

sys.path.insert(0, r"E:\Games\Pokemon-SA-Andriod\tools")
from _table import parse_table

ROOT = r"E:\Games\Pokemon-SA-Andriod"
SRC = os.path.join(ROOT, "work", "game-slim-nowebp2.zip")
OUT = os.path.join(ROOT, "work", "game-pierfix.zip")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

X0, X1 = 32, 39   # inclusive-exclusive
Y0, Y1 = 13, 45
LO, HI = 1220, 1245
REPL = 384


class GZipInfo(zipfile.ZipInfo):
    def _encodeFilenameFlags(self):
        try:
            return self.filename.encode("gbk"), self.flag_bits & ~0x800
        except UnicodeEncodeError:
            return self.filename.encode("utf-8"), self.flag_bits | 0x800


zin = zipfile.ZipFile(SRC, metadata_encoding="gbk")
mb = bytearray(zin.read("Data/Map033.rxdata"))
w, h, d, off, nbytes = parse_table(bytes(mb))
print("Map033", w, "x", h, "L", d)
arr = list(struct.unpack_from("<%dh" % (w * h * d), mb, off))
changed = 0
for layer in (0,):
    base = layer * w * h
    for y in range(Y0, Y1):
        for x in range(X0, X1):
            i = base + y * w + x
            v = arr[i]
            if LO <= v <= HI:
                arr[i] = REPL
                changed += 1
print("cells replaced:", changed)
struct.pack_into("<%dh" % len(arr), mb, off, *arr)

with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as zo:
    for i in zin.infolist():
        if i.is_dir():
            continue
        data = bytes(mb) if i.filename == "Data/Map033.rxdata" else zin.read(i)
        ni = GZipInfo(i.filename, date_time=i.date_time)
        ni.compress_type = zipfile.ZIP_DEFLATED
        ni.external_attr = i.external_attr
        zo.writestr(ni, data)
print("out MB:", round(os.path.getsize(OUT) / 1e6, 1))