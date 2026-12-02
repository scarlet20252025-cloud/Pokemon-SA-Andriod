"""Find Map033 cells that use wood-coloured tiles of its tileset (Outside7).

Builds a wood mask from the tileset pixels, then reports vertical runs of
wood cells per layer. This is data-driven (no colour guessing per tile id).
"""
import io, struct, sys, zipfile
from PIL import Image

sys.path.insert(0, r"E:\Games\Pokemon-SA-Andriod\tools")
from _table import parse_table

Z = zipfile.ZipFile(r"E:\Games\Pokemon-SA-Andriod\work\game-plain.zip")
TS = "Graphics/Tilesets/Outside7.png"
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

im = Image.open(io.BytesIO(Z.read(TS))).convert("RGBA")
W, H = im.size
cols = W // 32
tiles = (H // 32) * cols
px = im.load()

wood = set()
for idx in range(cols * (H // 32)):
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

print("tileset tiles:", tiles, "wood ids:", len(wood))
if wood:
    print("wood id range:", min(wood), "..", max(wood))

b = Z.read("Data/Map033.rxdata")
w, h, d, off, nb = parse_table(b)
arr = struct.unpack_from("<%dh" % (w * h * d), b, off)

for layer in range(d):
    runs = []
    for x in range(w):
        y = 0
        while y < h:
            v = arr[layer * w * h + y * w + x]
            if v not in wood:
                y += 1
                continue
            y2 = y + 1
            while y2 < h and arr[layer * w * h + y2 * w + x] in wood:
                y2 += 1
            if y2 - y >= 6:
                runs.append((y2 - y, x, y, y2 - 1))
            y = y2
    runs.sort(reverse=True)
    print(f"layer{layer}: {len(runs)} wood runs >=6")
    for r in runs[:6]:
        print(f"   len={r[0]} x={r[1]} y={r[2]}..{r[3]}")