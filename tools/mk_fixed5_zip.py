"""Add pksa_skipintro.rb (and its preload entry) to game-fixed4.zip -> fixed5."""
import os, sys, zipfile

ROOT = r"E:\Games\Pokemon-SA-Andriod"
SRC = os.path.join(ROOT, "work", "game-fixed4.zip")
OUT = os.path.join(ROOT, "work", "game-fixed5.zip")
FILES = [os.path.join(ROOT, "tools", "pksa_skipintro.rb")]
sys.stdout.reconfigure(encoding="utf-8", errors="replace")


class GZipInfo(zipfile.ZipInfo):
    def _encodeFilenameFlags(self):
        try:
            return self.filename.encode("gbk"), self.flag_bits & ~0x800
        except UnicodeEncodeError:
            return self.filename.encode("utf-8"), self.flag_bits | 0x800


zin = zipfile.ZipFile(SRC, metadata_encoding="gbk")
extras = {os.path.basename(p): open(p, "rb").read() for p in FILES}
patched = 0
with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as zo:
    for i in zin.infolist():
        if i.is_dir():
            continue
        data = zin.read(i)
        if i.filename == "mkxp.json":
            txt = data.decode("utf-8")
            marker = '"preloadScript": ['
            for name in extras:
                if name not in txt:
                    txt = txt.replace(marker, marker + '"%s", ' % name, 1)
                    patched += 1
            data = txt.encode("utf-8")
        ni = GZipInfo(i.filename, date_time=i.date_time)
        ni.compress_type = zipfile.ZIP_DEFLATED
        ni.external_attr = i.external_attr
        zo.writestr(ni, data)
    for name, blob in extras.items():
        ni = GZipInfo(name)
        ni.compress_type = zipfile.ZIP_DEFLATED
        zo.writestr(ni, blob)
print("preload entries added:", patched, "out MB:", round(os.path.getsize(OUT) / 1e6, 1))