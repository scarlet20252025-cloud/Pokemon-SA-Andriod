"""Montage: crop candidate tile ids from every tileset big enough to hold them.

RMXP normal-tile id -> index = id - 384. A tileset must have >= index+1 tiles.
We render one row per candidate tileset, one column per requested id, each cell
labelled, so a human can confirm which tileset/lookup is correct.
"""
import io, os, sys, zipfile
from PIL import Image, ImageDraw

Z = zipfile.ZipFile(r"E:\Games\Pokemon-SA-Andriod\work\game-plain.zip")
OUT = r"E:\Games\Pokemon-SA-Andriod\work\shots\tile-montage.png"
IDS = [384, 1229, 1222, 1239, 48, 64, 68, 681]
CELL = 72
PAD = 4

cands = []
for i in Z.infolist():
    n = i.filename
    if not n.lower().startswith("graphics/tilesets/") or not n.lower().endswith(".png"):
        continue
    try:
        im = Image.open(io.BytesIO(Z.read(i))).convert("RGBA")
    except Exception:
        continue
    cols, rows = im.size[0] // 32, im.size[1] // 32
    total = cols * rows
    if total >= 1240:
        cands.append((n, im, total, cols))
cands.sort(key=lambda c: -c[2])
print("candidate tilesets:", [(c[0], c[2]) for c in cands][:10])

if not cands:
    sys.exit("no tileset large enough")

rows_n = min(len(cands), 6)
w = PAD + len(IDS) * (CELL + PAD)
h = PAD + 18 + rows_n * (CELL + 18 + PAD)
sheet = Image.new("RGBA", (w, h), (30, 30, 30, 255))
d = ImageDraw.Draw(sheet)
for c, (name, im, total, cols) in enumerate(cands[:rows_n]):
    y = PAD + 18 + c * (CELL + 18 + PAD)
    d.text((PAD, y - 12), os.path.basename(name)[:40], fill=(255, 255, 0, 255))
    for k, tid in enumerate(IDS):
        idx = tid - 384 if tid >= 384 else tid
        x = PAD + k * (CELL + PAD)
        cx, cy = (idx % 8) * 32, (idx // 8) * 32
        if cx + 32 <= im.size[0] and cy + 32 <= im.size[1]:
            crop = im.crop((cx, cy, cx + 32, cy + 32)).resize((CELL, CELL), Image.NEAREST)
            sheet.alpha_composite(crop, (x, y))
        d.text((x + 2, y + CELL + 1), str(tid), fill=(0, 255, 255, 255))
sheet.save(OUT)
print("saved", OUT, sheet.size)