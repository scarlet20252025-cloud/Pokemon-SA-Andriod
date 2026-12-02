"""Extract specific tiles from Map033's tileset so we can see what they look like."""
import io, re, sys, zipfile
from PIL import Image

Z = zipfile.ZipFile(r"E:\Games\Pokemon-SA-Andriod\work\game-plain.zip")


def fixnum(buf, i):
    b = buf[i]
    if 5 <= b < 128:
        return b - 5
    if 1 <= b <= 4:
        return int.from_bytes(buf[i + 1:i + 1 + b], "little") + (b + 5)
    return None


mb = Z.read("Data/Map033.rxdata")
i = mb.find(b"@tileset_id")
# value follows the ivar name; find the byte right after the symbol string
j = mb.find(b"tileset_id", i)
tid = None
for k in range(j + 10, j + 14):
    v = fixnum(mb, k)
    if v is not None and 1 <= v <= 500:
        tid = v
        break
print("map033 tileset_id =", tid)

tb = Z.read("Data/Tilesets.rxdata")
strs = []
for m in re.finditer(rb"[\x20-\x7e\xc2-\xf4][\x20-\x7e\x80-\xbf]{1,40}", tb):
    try:
        strs.append(m.group().decode("utf-8"))
    except Exception:
        pass
name = None
for s in strs:
    if s.lower().endswith(".png") or s.lower().endswith(".jpg") or "tileset" in s.lower():
        name = s
        break
print("candidate tileset image names:", [s for s in strs[:12]])

# fall back: pick the first string that matches a png in Graphics/Tilesets
names_in_zip = [i.filename for i in Z.infolist() if i.filename.lower().startswith("graphics/tilesets/")]
pick = None
for s in strs:
    for cand in names_in_zip:
        base = cand.split("/")[-1]
        if base.lower() == s.lower() or base.lower() == (s + ".png").lower():
            pick = cand
            break
    if pick:
        break
print("picked tileset:", pick)
if not pick:
    sys.exit(0)

im = Image.open(io.BytesIO(Z.read(pick))).convert("RGBA")
print("tileset size", im.size)


def dump(tile_id, out):
    col = tile_id % 8
    row = tile_id // 8
    x, y = col * 32, row * 32
    if x + 32 > im.size[0] or y + 32 > im.size[1]:
        print("  out of range", tile_id)
        return
    crop = im.crop((x, y, x + 32, y + 32)).resize((128, 128), Image.NEAREST)
    crop.save(out)
    px = im.crop((x, y, x + 32, y + 32)).convert("RGB").resize((1, 1)).getpixel((0, 0))
    print(f"  tile {tile_id} -> {out} avg RGB {px}")


for t in (384, 1229, 1230, 1239, 48, 64, 68, 681, 699):
    dump(t, rf"E:\Games\Pokemon-SA-Andriod\work\shots\tile-{t}.png")