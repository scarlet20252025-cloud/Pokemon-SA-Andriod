"""Resolve Map033's tileset image via Tilesets.rxdata order, then dump tiles."""
import io, re, sys, zipfile
from PIL import Image

Z = zipfile.ZipFile(r"E:\Games\Pokemon-SA-Andriod\work\game-plain.zip")


def marshal_string_at(buf, i):
    """i points at the ':' of a symbol; skip symbol, return next String value."""
    # symbol: ':' len name ; value follows after the symbol bytes
    ln = buf[i + 1] if buf[i] == 0x3A else buf[i]
    j = i + 2 + ln if buf[i] == 0x3A else i + 1 + ln
    if j < len(buf) and buf[j] == 0x22:  # String marker
        n = int.from_bytes(buf[j + 1:j + 5], "little")
        return buf[j + 5:j + 5 + n].decode("utf-8", "replace")
    return None


tb = Z.read("Data/Tilesets.rxdata")
names = []
for m in re.finditer(rb":@tileset_name", tb):
    s = marshal_string_at(tb, m.start())
    if s:
        names.append(s)
print("tileset entries:", len(names))
print("id 100 ->", names[99] if len(names) > 99 else None)
print("first 5:", names[:5])

if len(names) > 99:
    cand = "Graphics/Tilesets/" + names[99]
    print("trying", cand, cand in Z.namelist())
    if cand not in Z.namelist():
        for n in Z.namelist():
            if n.lower() == cand.lower():
                cand = n
                break
    im = Image.open(io.BytesIO(Z.read(cand))).convert("RGBA")
    print("size", im.size, "tiles", (im.size[0] // 32) * (im.size[1] // 32))
    for tid in (384, 1229, 1230, 1239, 48, 64, 68):
        idx = tid - 384 if tid >= 384 else tid
        col, row = idx % 8, idx // 8
        x, y = col * 32, row * 32
        if x + 32 > im.size[0] or y + 32 > im.size[1]:
            print("  tile", tid, "-> idx", idx, "out of range")
            continue
        crop = im.crop((x, y, x + 32, y + 32))
        crop.resize((128, 128), Image.NEAREST).save(
            rf"E:\Games\Pokemon-SA-Andriod\work\shots\t{tid}.png")
        avg = crop.convert("RGB").resize((1, 1)).getpixel((0, 0))
        print(f"  tile {tid} -> idx {idx} at ({col},{row}) avg RGB {avg}")