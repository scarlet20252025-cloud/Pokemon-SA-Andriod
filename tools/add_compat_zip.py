"""Append pksa_android_compat.rb as the LAST preloadScript entry and ship it."""
import os, re, sys, zipfile

ROOT = r"E:\Games\Pokemon-SA-Andriod"
SRC = os.path.join(ROOT, "work", "game-fd.zip")
OUT = os.path.join(ROOT, "work", "game-fd2.zip")
SCRIPT = os.path.join(ROOT, "tools", "pksa_android_compat.rb")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")


class GZipInfo(zipfile.ZipInfo):
    def _encodeFilenameFlags(self):
        try:
            return self.filename.encode("gbk"), self.flag_bits & ~0x800
        except UnicodeEncodeError:
            return self.filename.encode("utf-8"), self.flag_bits | 0x800


blob = open(SCRIPT, "rb").read()
zin = zipfile.ZipFile(SRC, metadata_encoding="gbk")
changed = False
with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as zo:
    for i in zin.infolist():
        if i.is_dir():
            continue
        data = zin.read(i)
        if i.filename == "mkxp.json":
            txt = data.decode("utf-8")
            if "pksa_android_compat.rb" not in txt:
                m = re.search(r'"preloadScript"\s*:\s*\[', txt)
                if not m:
                    sys.exit("preloadScript not found")
                txt = txt[:m.end()] + '"pksa_android_compat.rb", ' + txt[m.end():]
                changed = True
            data = txt.encode("utf-8")
        ni = GZipInfo(i.filename, date_time=i.date_time)
        ni.compress_type = zipfile.ZIP_DEFLATED
        ni.external_attr = i.external_attr
        zo.writestr(ni, data)
    if "pksa_android_compat.rb" not in set(zin.namelist()):
        ni = GZipInfo("pksa_android_compat.rb")
        ni.compress_type = zipfile.ZIP_DEFLATED
        zo.writestr(ni, blob)
print("preload prepended:", changed, "->", OUT, round(os.path.getsize(OUT) / 1e6, 1), "MB")