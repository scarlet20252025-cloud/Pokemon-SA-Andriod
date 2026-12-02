"""Re-encode every .ogg at 32 kHz / Vorbis q1 (and drop *.sketch).

Reads work/game-fixed3.zip -> work/game-fixed4.zip.
NOTE: everything runs under __main__ so Windows spawn workers do not re-execute
the module body (BrokenProcessPool otherwise).
"""
import os, subprocess, sys, tempfile, zipfile
from concurrent.futures import ProcessPoolExecutor

ROOT = r"E:\Games\Pokemon-SA-Andriod"
SRC = os.path.join(ROOT, "work", "game-fixed3.zip")
OUT = os.path.join(ROOT, "work", "game-fixed4.zip")
FF = os.path.join(ROOT, "tools", "vendor", "ffmpeg-master-latest-win64-gpl", "bin", "ffmpeg.exe")
FP = os.path.join(ROOT, "tools", "vendor", "ffmpeg-master-latest-win64-gpl", "bin", "ffprobe.exe")
DROP_EXT = (".sketch",)


class GZipInfo(zipfile.ZipInfo):
    def _encodeFilenameFlags(self):
        try:
            return self.filename.encode("gbk"), self.flag_bits & ~0x800
        except UnicodeEncodeError:
            return self.filename.encode("utf-8"), self.flag_bits | 0x800


def conv(args):
    name, data = args
    try:
        with tempfile.TemporaryDirectory() as td:
            src = os.path.join(td, "in.ogg")
            dst = os.path.join(td, "out.ogg")
            open(src, "wb").write(data)
            r = subprocess.run([FF, "-y", "-v", "error", "-i", src,
                                "-ar", "32000", "-c:a", "libvorbis", "-q:a", "1", dst],
                               capture_output=True, text=True)
            if r.returncode != 0 or not os.path.exists(dst):
                return name, data, 0
            new = open(dst, "rb").read()
            if len(new) >= len(data):
                return name, data, 0
            p = subprocess.run([FP, "-v", "error", "-show_entries", "format=duration",
                                "-of", "default=nw=1", dst], capture_output=True, text=True)
            if p.returncode != 0:
                return name, data, 0
            return name, new, len(data) - len(new)
    except Exception:
        return name, data, 0


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    zin = zipfile.ZipFile(SRC, metadata_encoding="gbk")
    infos = [i for i in zin.infolist() if not i.is_dir()]
    ogg = [i for i in infos if i.filename.lower().endswith(".ogg")]
    tasks = [(i.filename, zin.read(i)) for i in ogg]
    print("ogg tasks:", len(tasks))
    results = {}
    saved = 0
    done = 0
    with ProcessPoolExecutor(max_workers=12) as ex:
        for name, new, gain in ex.map(conv, tasks, chunksize=32):
            results[name] = new
            saved += gain
            done += 1
            if done % 1000 == 0:
                print(f"  {done}/{len(tasks)} saved={saved/1e6:.1f}MB")
    dropped = 0
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as zo:
        for i in infos:
            if i.filename.lower().endswith(DROP_EXT):
                dropped += 1
                continue
            data = results.get(i.filename)
            if data is None:
                data = zin.read(i)
            ni = GZipInfo(i.filename, date_time=i.date_time)
            ni.compress_type = zipfile.ZIP_DEFLATED
            ni.external_attr = i.external_attr
            zo.writestr(ni, data)
    print(f"ogg saved={saved/1e6:.1f}MB dropped={dropped}")
    print("out MB:", round(os.path.getsize(OUT) / 1e6, 1))


if __name__ == "__main__":
    main()