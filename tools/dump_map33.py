import sys, zipfile

sys.path.insert(0, r"E:\Games\Pokemon-SA-Andriod\tools")
from _table import parse_table

z = zipfile.ZipFile(r"E:\Games\Pokemon-SA-Andriod\work\game-plain.zip")
buf = z.read("Data/Map033.rxdata")
w, h, d, off, nbytes = parse_table(buf)
print("Map033 dims", w, "x", h, "layers", d)
import struct

arr = struct.unpack_from("<%dh" % (w * h * d), buf, off)


def at(x, y, l):
    if 0 <= x < w and 0 <= y < h:
        return arr[l * w * h + y * w + x]
    return -1


X0, X1 = 28, 40
Y0, Y1 = 30, 52
for l in range(d):
    print(f"--- layer {l}  x={X0}..{X1-1} ---")
    print("      " + "".join(f"{x:>6d}" for x in range(X0, X1)))
    for y in range(Y0, Y1):
        row = "".join(f"{at(x, y, l):>6d}" for x in range(X0, X1))
        print(f"y={y:3d} {row}")