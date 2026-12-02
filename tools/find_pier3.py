"""Second pass: find long vertical runs of AUTOTILE cells.

RMXP autotile ids share a base and differ in the low 'pattern' bits, so the
exact-id scan misses them. Here we look for vertical runs where all ids stay
within a small window (<=64) and are >= 0x180 (autotile range).
"""
import os, struct, sys, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLAIN = os.path.join(ROOT, "work", "game-plain.zip")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def parse_table(buf):
    # user-marshalled Table: 'u' ':' len(10) 'Table' 02 1c 07 <dims...>
    i = buf.find(b"u:\nTable")
    if i < 0:
        return None
    p = i + 8
    if buf[p:p + 3] != b"\x02\x1c\x07":
        return None
    p += 3
    ndims, w, h, d = struct.unpack_from("<4i", buf, p)
    p += 16
    nbytes = struct.unpack_from("<i", buf, p)[0]
    p += 4
    if ndims not in (2, 3) or w <= 0 or h <= 0 or d <= 0:
        return None
    if w * h * d != nbytes or p + nbytes * 2 > len(buf):
        return None
    return w, h, d, p, nbytes * 2


def main():
    z = zipfile.ZipFile(PLAIN)
    rows = []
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
                    if v < 0x180:
                        y += 1
                        continue
                    y2 = y + 1
                    lo = hi = v
                    while y2 < h:
                        nv = arr[base + y2 * w + x]
                        if nv < 0x180:
                            break
                        if max(hi, nv) - min(lo, nv) > 64:
                            break
                        lo = min(lo, nv)
                        hi = max(hi, nv)
                        y2 += 1
                    if y2 - y >= 12:
                        rows.append((y2 - y, n, w, h, layer, x, y, y2 - 1, lo, hi))
                    y = max(y2, y + 1)
    rows.sort(reverse=True)
    print("autotile-like vertical runs:")
    for r in rows[:15]:
        print(f"run={r[0]:3d} {r[1]:<22s} {r[2]}x{r[3]} L{r[4]} x={r[5]} y={r[6]}..{r[7]} ids={r[8]}..{r[9]}")


if __name__ == "__main__":
    main()