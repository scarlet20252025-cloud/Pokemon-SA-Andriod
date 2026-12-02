"""Isolated narrow vertical columns (pier candidates): runs not at map edge,
left/right neighbours differ, length 8..45."""
import struct, sys, zipfile

sys.path.insert(0, r"E:\Games\Pokemon-SA-Andriod\tools")
from _table import parse_table

PLAIN = r"E:\Games\Pokemon-SA-Andriod\work\game-plain.zip"
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

z = zipfile.ZipFile(PLAIN)
cand = []
for info in z.infolist():
    n = info.filename
    if not (n.startswith("Data/Map") and n.lower().endswith(".rxdata")):
        continue
    buf = z.read(info)
    t = parse_table(buf)
    if not t:
        continue
    w, h, d, off, nbytes = t
    if w < 12 or h < 12:
        continue
    arr = struct.unpack_from("<%dh" % (w * h * d), buf, off)
    for layer in range(d):
        base = layer * w * h
        for x in range(2, w - 2):
            y = 0
            while y < h:
                v = arr[base + y * w + x]
                if v == 0:
                    y += 1
                    continue
                y2 = y + 1
                while y2 < h and arr[base + y2 * w + x] == v:
                    y2 += 1
                ln = y2 - y
                if 8 <= ln <= 45:
                    iso = 0
                    for yy in range(y, y2):
                        l = arr[base + yy * w + x - 1]
                        r = arr[base + yy * w + x + 1]
                        if l != v and r != v:
                            iso += 1
                    if iso >= ln * 0.8:
                        cand.append((ln, n, w, h, layer, x, y, y2 - 1, v))
                y = max(y2, y + 1)

cand.sort(reverse=True)
print("isolated narrow columns:")
for c in cand[:20]:
    print(f"  len={c[0]:3d} {c[1]:<22s} {c[2]}x{c[3]} L{c[4]} x={c[5]} y={c[6]}..{c[7]} id={c[8]}")
print("total", len(cand))