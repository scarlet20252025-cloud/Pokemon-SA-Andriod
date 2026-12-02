"""Remove the stray wooden plank from Map033: zero WOOD cells on layers 1/2
within a rectangle (default x=33..39, y=50..93). Wood is detected from the
map's own tileset pixels, so no id guessing."""
import io, os, struct, sys, zipfile
from PIL import Image

sys.path.insert(0, r"E:\Games\Pokemon-SA-Andriod\tools")
from _table import parse_table

ROOT = r"E:\Games\Pokemon-SA-Andriod"
SRC = os.path.join(ROOT, "work", "game-slim-nowebp2.zip")
OUT = os.path.join(ROOT, "work", "ovr", "Data", "Map033.rxdata")
TS = "Graphics/Tilesets/Outside7.png"

rect = [int(v) for v in (sys.argv[1] if len(sys.argv) > 1 else "33,39,50,93").split(",")]
x0, x1, y0, y1 = rect

z = zipfile.ZipFile(SRC)
im = Image.open(io.BytesIO(z.read(TS))).convert("RGBA")
px = im.load()
cols = im.size[0] // 32
wood = set()
for idx in range(cols * (im.size[1] // 32)):
    cx, cy = (idx % cols) * 32, (idx // cols) * 32
    r = g = b = n = 0
    for y in range(cy, cy + 32, 4):
        for x in range(cx, cx + 32, 4):
            c = px[x, y]
            if c[3] > 200:
                r += c[0]; g += c[1]; b += c[2]; n += 1
    if n < 40:
        continue
    r //= n; g //= n; b //= n
    if 140 <= r <= 240 and 100 <= g <= 200 and 40 <= b <= 165 and r > g > b and (r - b) > 35:
        wood.add(384 + idx)

buf = bytearray(z.read("Data/Map033.rxdata"))
w, h, d, off, nb = parse_table(bytes(buf))
arr = list(struct.unpack_from("<%dh" % (w * h * d), buf, off))
changed = 0
for layer in (1, 2):
    for y in range(max(0, y0), min(h, y1)):
        for x in range(max(0, x0), min(w, x1)):
            i = layer * w * h + y * w + x
            if arr[i] in wood:
                arr[i] = 0
                changed += 1
struct.pack_into("<%dh" % len(arr), buf, off, *arr)
os.makedirs(os.path.dirname(OUT), exist_ok=True)
open(OUT, "wb").write(bytes(buf))
print(f"rect={rect} wood ids={len(wood)} cleared={changed}")