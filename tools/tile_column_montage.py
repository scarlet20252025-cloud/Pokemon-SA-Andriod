"""Montage 2: every tile id used in the Map033 column, from one tileset."""
import io, os, zipfile
from PIL import Image, ImageDraw

Z = zipfile.ZipFile(r"E:\Games\Pokemon-SA-Andriod\work\game-plain.zip")
TS = "Graphics/Tilesets/hoenn_3.png"
OUT = r"E:\Games\Pokemon-SA-Andriod\work\shots\tile-column.png"
IDS = [384, 1226, 1227, 1229, 1230, 1231, 1233, 1234, 1236, 1237, 1238, 1239,
       48, 64, 68, 49, 82, 681, 680, 682, 646, 699, 697, 696]
CELL, PAD, COLS = 64, 6, 6

im = Image.open(io.BytesIO(Z.read(TS))).convert("RGBA")
rows = (len(IDS) + COLS - 1) // COLS
w = PAD + COLS * (CELL + PAD)
h = PAD + rows * (CELL + 16 + PAD)
sheet = Image.new("RGBA", (w, h), (25, 25, 28, 255))
d = ImageDraw.Draw(sheet)
for k, tid in enumerate(IDS):
    idx = tid - 384 if tid >= 384 else tid
    r, c = divmod(k, COLS)
    x = PAD + c * (CELL + PAD)
    y = PAD + r * (CELL + 16 + PAD)
    cx, cy = (idx % 8) * 32, (idx // 8) * 32
    if cx + 32 <= im.size[0] and cy + 32 <= im.size[1]:
        sheet.alpha_composite(
            im.crop((cx, cy, cx + 32, cy + 32)).resize((CELL, CELL), Image.NEAREST), (x, y))
    d.text((x + 2, y + CELL + 1), str(tid), fill=(0, 255, 255, 255))
sheet.save(OUT)
print("saved", OUT, sheet.size)