"""Extra size levers over nowebp3 -> nowebp4: OGG -q:a 1, OGV mild theora q6,
TTF subset to ASCII+CJK+punct (keep all CJK unified so no missing glyphs).
Replace only when smaller and probe/load OK; else keep original bytes.
Names preserved verbatim.
"""
import io, os, subprocess, sys, tempfile, zipfile
from concurrent.futures import ProcessPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "work", "game-slim-nowebp3.zip")
OUT = os.path.join(ROOT, "work", "game-slim-nowebp4.zip")
FF = os.path.join(ROOT, "tools", "vendor", "ffmpeg-master-latest-win64-gpl", "bin", "ffmpeg.exe")
FP = os.path.join(ROOT, "tools", "vendor", "ffmpeg-master-latest-win64-gpl", "bin", "ffprobe.exe")
sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)

UNICODES = "U+0020-007E,U+00A0-00FF,U+2000-206F,U+3000-303F,U+4E00-9FFF,U+FF00-FFEF,U+2018-201D,U+2026,U+00B7"


def probe(path):
    r = subprocess.run([FP, "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=nw=1", path], capture_output=True, text=True)
    return r.returncode == 0


def conv(args):
    name, data, kind = args
    try:
        with tempfile.TemporaryDirectory() as td:
            src = os.path.join(td, "in" + os.path.splitext(name)[1])
            dst = os.path.join(td, "out" + os.path.splitext(name)[1])
            open(src, "wb").write(data)
            if kind == "ogg":
                cmd = [FF, "-v", "error", "-y", "-i", src, "-c:a", "libvorbis", "-q:a", "1", dst]
            else:  # ogv
                cmd = [FF, "-v", "error", "-y", "-i", src, "-c:v", "libtheora", "-q:v", "6",
                       "-c:a", "libvorbis", "-q:a", "3", dst]
            r = subprocess.run(cmd, capture_output=True, text=True)
            if r.returncode != 0 or not os.path.exists(dst):
                return name, data, 0
            new = open(dst, "rb").read()
            if len(new) >= len(data) or not probe(dst):
                return name, data, 0
            return name, new, len(data) - len(new)
    except Exception:
        return name, data, 0


def subset_ttf(data):
    try:
        from fontTools import subset as fts
        from fontTools.ttLib import TTFont
        with tempfile.TemporaryDirectory() as td:
            src = os.path.join(td, "in.ttf")
            dst = os.path.join(td, "out.ttf")
            open(src, "wb").write(data)
            font = fts.load_font(src, fts.Options(unicodes=fts.parse_unicodes(UNICODES)))
            fts.save_font(font, dst, fts.Options(unicodes=fts.parse_unicodes(UNICODES)))
            new = open(dst, "rb").read()
            TTFont(io.BytesIO(new))  # sanity load
            if len(new) < len(data):
                return new, len(data) - len(new)
    except Exception:
        pass
    return data, 0


class GZipInfo(zipfile.ZipInfo):
    def _encodeFilenameFlags(self):
        try:
            return self.filename.encode("gbk"), self.flag_bits & ~0x800
        except UnicodeEncodeError:
            return self.filename.encode("utf-8"), self.flag_bits | 0x800


def main():
    zin = zipfile.ZipFile(SRC, metadata_encoding="gbk")
    infos = [i for i in zin.infolist() if not i.is_dir()]
    tasks = []
    ttf = []
    for i in infos:
        low = i.filename.lower()
        if low.endswith(".ogg"):
            tasks.append((i.filename, zin.read(i), "ogg"))
        elif low.endswith(".ogv"):
            tasks.append((i.filename, zin.read(i), "ogv"))
        elif low.endswith(".ttf"):
            ttf.append(i)
    results = {}
    saved = 0
    with ProcessPoolExecutor(max_workers=12) as ex:
        for name, new, gain in ex.map(conv, tasks, chunksize=32):
            results[name] = new
            saved += gain
    print(f"av done saved={saved/1e6:.1f}MB", flush=True)
    for i in ttf:
        new, gain = subset_ttf(zin.read(i))
        results[i.filename] = new
        saved += gain
        print(f"  ttf {i.filename} gain={gain/1e6:.1f}MB", flush=True)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as zo:
        for i in infos:
            data = results.get(i.filename)
            if data is None:
                data = zin.read(i)
            ni = GZipInfo(i.filename, date_time=i.date_time)
            ni.compress_type = zipfile.ZIP_DEFLATED
            ni.external_attr = i.external_attr
            zo.writestr(ni, data)
    print(f"total saved={saved/1e6:.1f}MB")
    print("out MB:", round(os.path.getsize(OUT) / 1e6, 1))


if __name__ == "__main__":
    main()