"""Find long vertical runs of map tiles (exact id and autotile-window)."""
import struct, sys, zipfile

sys.path.insert(0, r"E:\Games\Pokemon-SA-Andriod\tools")
from _table import parse_table

PLAIN = r"E:\Games\Pokemon-SA-Andriod\work\game-plain.zip"
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

z = zipfile.ZipFile(PLAIN)
exact = []
auto = []
for info in z.infolist():
    n = info.filename
    if not (n.startswith("Data/Map") and n.lower().endswith(".rxdata")):
        continue
    buf = z.read(info)
    t = parse_table(buf)
    if not t:
        continue
    w, h, d, off, nbytes = t
    arr = struct.unpack_from("<%dh" % (w * h * d), buf, off)
    for layer in range(d):
        base = layer * w * h
        for x in range(w):
            y = 0
            while y < h:
                v = arr[base + y * w + x]
                if v == 0:
                    y += 1
                    continue
                y2 = y + 1
                while y2 < h and arr[base + y2 * w + x] == v:
                    y2 += 1
                if y2 - y >= 8:
                    exact.append((y2 - y, n, w, h, layer, x, y, y2 - 1, v))
                y = max(y2, y + 1)

print("EXACT-id vertical runs >=8:")
for r in sorted(exact, reverse=True)[:12]:
    print(f"  run={r[0]:3d} {r[1]:<22s} {r[2]}x{r[3]} L{r[4]} x={r[5]} y={r[6]}..{r[7]} id={r[8]}")