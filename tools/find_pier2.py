"""Locate the long vertical 'pier' run inside RMXP map .rxdata files.

RGSS Table layout (verified on Map001):
  '@data' 'u' ':' len 'Table' 02 1c 07 <i32 ndims> <i32 w> <i32 h> <i32 d>
  <i32 nbytes> <int16 LE tile ids, w*h*d entries>

Scan every Data/Map*.rxdata for a vertical run of one non-zero id.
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
                    if v == 0:
                        y += 1
                        continue
                    y2 = y + 1
                    while y2 < h and arr[base + y2 * w + x] == v:
                        y2 += 1
                    if y2 - y >= 10:
                        rows.append((y2 - y, n, w, h, layer, x, y, y2 - 1, v))
                    y = y2
    rows.sort(reverse=True)
    print("top vertical runs:")
    for r in rows[:15]:
        print(f"run={r[0]:3d} {r[1]:<22s} {r[2]}x{r[3]} layer={r[4]} x={r[5]} y={r[6]}..{r[7]} id={r[8]}")


if __name__ == "__main__":
    main()