"""Lossless PNG recompression pass over a slim zip (nowebp3).

For every .png entry: re-save with Pillow optimize=True/compress_level=9,
verify pixel-identical (tobytes) against the original; keep the recompressed
bytes ONLY if smaller AND identical, else keep original. All other entries
copied verbatim. Names preserved exactly (GBK-no-flag / UTF-8-flag as input).
"""
import io, os, sys, zipfile
from concurrent.futures import ProcessPoolExecutor
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "work", "game-slim-nowebp2.zip")
OUT = os.path.join(ROOT, "work", "game-slim-nowebp3.zip")
sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)


def work(args):
    name, data = args
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
        orig = im.tobytes()
        buf = io.BytesIO()
        im.save(buf, "PNG", optimize=True, compress_level=9)
        new = buf.getvalue()
        if len(new) >= len(data):
            return name, data, 0
        chk = Image.open(io.BytesIO(new))
        chk.load()
        if chk.tobytes() != orig or chk.size != im.size or chk.mode != im.mode:
            return name, data, 0
        return name, new, len(data) - len(new)
    except Exception:
        return name, data, 0


class GZipInfo(zipfile.ZipInfo):
    """Preserve GBK-no-flag names (DeployActivity decodes GBK); reading the
    input with metadata_encoding='gbk' yields correct unicode, re-encode GBK."""
    def _encodeFilenameFlags(self):
        try:
            return self.filename.encode("gbk"), self.flag_bits & ~0x800
        except UnicodeEncodeError:
            return self.filename.encode("utf-8"), self.flag_bits | 0x800


def main():
    zin = zipfile.ZipFile(SRC, metadata_encoding="gbk")
    infos = [i for i in zin.infolist() if not i.is_dir()]
    pngs = [i for i in infos if i.filename.lower().endswith(".png")]
    tasks = [(i.filename, zin.read(i)) for i in pngs]
    saved = 0
    done = 0
    results = {}
    with ProcessPoolExecutor(max_workers=12) as ex:
        for name, new, gain in ex.map(work, tasks, chunksize=64):
            results[name] = new
            saved += gain
            done += 1
            if done % 4000 == 0:
                print(f"  {done}/{len(tasks)} saved={saved/1e6:.1f}MB", flush=True)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as zo:
        for i in infos:
            data = results.get(i.filename)
            if data is None:
                data = zin.read(i)
            ni = GZipInfo(i.filename, date_time=i.date_time)
            ni.compress_type = zipfile.ZIP_DEFLATED
            ni.external_attr = i.external_attr
            ni.flag_bits = i.flag_bits
            zo.writestr(ni, data)
    print(f"png={len(pngs)} saved={saved/1e6:.1f}MB")
    print("out MB:", round(os.path.getsize(OUT) / 1e6, 1))


if __name__ == "__main__":
    main()