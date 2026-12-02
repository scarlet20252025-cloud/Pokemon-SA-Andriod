"""Build game-slim-nowebp.zip: slim package but PNG kept as PNG (webp reverted).

Bisection fallback for the slim black-screen issue: keeps the delete/ogg/wav
levers, drops only the webp lever. Reads work/game-slim.zip and restores each
.webp entry from the matching .png in work/game-plain.zip (GBK names preserved
byte-for-byte by copying raw info + bytes).
"""
import sys, zipfile, shutil, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SLIM = os.path.join(ROOT, "work", "game-slim.zip")
PLAIN = os.path.join(ROOT, "work", "game-plain.zip")
OUT = os.path.join(ROOT, "work", "game-slim-nowebp.zip")

zp = zipfile.ZipFile(PLAIN)
plain_by_name = {i.filename: i for i in zp.infolist()}
zs = zipfile.ZipFile(SLIM)
slim_names = {i.filename for i in zs.infolist()}
n_webp = 0
n_keep = 0
with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as zo:
    for i in zs.infolist():
        if i.is_dir():
            continue
        if i.filename.lower().endswith(".webp"):
            png_name = i.filename[:-5] + ".png"
            if png_name in slim_names:
                # png fallback already kept in slim; do not duplicate
                n_keep += 0
                continue
            pi = plain_by_name.get(png_name)
            if pi is None:
                png_name = i.filename[:-5] + ".PNG"
                pi = plain_by_name.get(png_name)
            if pi is None:
                # no png source (originally webp): keep slim bytes
                zo.writestr(i, zs.read(i))
                n_keep += 1
                continue
            data = zp.read(pi)
            ni = zipfile.ZipInfo(png_name, date_time=pi.date_time)
            ni.compress_type = zipfile.ZIP_DEFLATED
            ni.external_attr = pi.external_attr
            zo.writestr(ni, data)
            n_webp += 1
        else:
            zo.writestr(i, zs.read(i))
            n_keep += 1
print("reverted webp->png:", n_webp, "kept:", n_keep)
print("out MB:", os.path.getsize(OUT) / 1e6)