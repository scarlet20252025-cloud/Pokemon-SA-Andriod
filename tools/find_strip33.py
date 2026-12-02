"""List every cell of Map033 whose tile id is in the suspected 'bridge strip'
range (1220..1245), per layer, with bounding box. Data-driven, no colour
guessing."""
import struct, sys, zipfile

sys.path.insert(0, r"E:\Games\Pokemon-SA-Andriod\tools")
from _table import parse_table

z = zipfile.ZipFile(r"E:\Games\Pokemon-SA-Andriod\work\game-plain.zip")
buf = z.read("Data/Map033.rxdata")
w, h, d, off, nbytes = parse_table(buf)
arr = struct.unpack_from("<%dh" % (w * h * d), buf, off)
print("Map033", w, "x", h, "layers", d)

LO, HI = 1220, 1245
for layer in range(d):
    base = layer * w * h
    cells = []
    for y in range(h):
        for x in range(w):
            v = arr[base + y * w + x]
            if LO <= v <= HI:
                cells.append((x, y, v))
    if not cells:
        continue
    xs = [c[0] for c in cells]
    ys = [c[1] for c in cells]
    print(f"layer{layer}: {len(cells)} cells  bbox x={min(xs)}..{max(xs)} y={min(ys)}..{max(ys)}")
    # row/col histogram to see the shape
    import collections
    bycol = collections.Counter(c[0] for c in cells)
    byrow = collections.Counter(c[1] for c in cells)
    print("  cols:", sorted(bycol.items())[:20])
    print("  rows:", sorted(byrow.items())[:20])