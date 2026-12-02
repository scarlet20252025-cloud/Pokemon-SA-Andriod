"""Re-encode all .ogv in the game zip with libtheora q5 (mild) to cut size.

Keeps every other entry byte-identical; only Movies/*.ogv are replaced.
"""
import os, subprocess, sys, tempfile, zipfile

ROOT = r"E:\Games\Pokemon-SA-Andriod"
SRC = os.path.join(ROOT, "work", "game-fixed.zip")
OUT = os.path.join(ROOT, "work", "game-fixed2.zip")
FF = os.path.join(ROOT, "tools", "vendor", "ffmpeg-master-latest-win64-gpl", "bin", "ffmpeg.exe")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")


class GZipInfo(zipfile.ZipInfo):
    def _encodeFilenameFlags(self):
        try:
            return self.filename.encode("gbk"), self.flag_bits & ~0x800
        except UnicodeEncodeError:
            return self.filename.encode("utf-8"), self.flag_bits | 0x800


def reencode(data, suffix):
    with tempfile.TemporaryDirectory() as td:
        src = os.path.join(td, "in" + suffix)
        dst = os.path.join(td, "out" + suffix)
        open(src, "wb").write(data)
        r = subprocess.run([FF, "-y", "-v", "error", "-i", src,
                            "-c:v", "libtheora", "-q:v", "5",
                            "-c:a", "libvorbis", "-q:a", "3", dst],
                           capture_output=True, text=True)
        if r.returncode != 0 or not os.path.exists(dst):
            return None
        out = open(dst, "rb").read()
        return out if len(out) < len(data) else None


zin = zipfile.ZipFile(SRC, metadata_encoding="gbk")
saved = 0
total = 0
with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as zo:
    for i in zin.infolist():
        if i.is_dir():
            continue
        data = zin.read(i)
        if i.filename.lower().endswith(".ogv"):
            new = reencode(data, ".ogv")
            if new is not None:
                saved += len(data) - len(new)
                total += 1
                data = new
        ni = GZipInfo(i.filename, date_time=i.date_time)
        ni.compress_type = zipfile.ZIP_DEFLATED
        ni.external_attr = i.external_attr
        zo.writestr(ni, data)
print(f"reencoded {total} ogv, saved {saved/1e6:.1f}MB")
print("out MB:", round(os.path.getsize(OUT) / 1e6, 1))