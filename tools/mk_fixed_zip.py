"""Build the shipping game zip: known-good data + ext-layer bounds guard.

Adds tools/pksa_extguard.rb and appends it to mkxp.json's preloadScript list,
so the fix travels inside the APK instead of /sdcard overrides.
"""
import os, sys, zipfile

ROOT = r"E:\Games\Pokemon-SA-Andriod"
SRC = os.path.join(ROOT, "work", "game-slim-nowebp2.zip")
OUT = os.path.join(ROOT, "work", "game-fixed.zip")
GUARD = os.path.join(ROOT, "tools", "pksa_extguard.rb")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")


class GZipInfo(zipfile.ZipInfo):
    def _encodeFilenameFlags(self):
        try:
            return self.filename.encode("gbk"), self.flag_bits & ~0x800
        except UnicodeEncodeError:
            return self.filename.encode("utf-8"), self.flag_bits | 0x800


zin = zipfile.ZipFile(SRC, metadata_encoding="gbk")
guard = open(GUARD, "rb").read()
patched = 0
with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as zo:
    for i in zin.infolist():
        if i.is_dir():
            continue
        data = zin.read(i)
        if i.filename == "mkxp.json":
            txt = data.decode("utf-8")
            marker = '"preloadScript": ['
            if "pksa_extguard.rb" not in txt:
                txt = txt.replace(marker, marker + '"pksa_extguard.rb", ', 1)
                patched = 1
            data = txt.encode("utf-8")
        ni = GZipInfo(i.filename, date_time=i.date_time)
        ni.compress_type = zipfile.ZIP_DEFLATED
        ni.external_attr = i.external_attr
        zo.writestr(ni, data)
    ni = GZipInfo("pksa_extguard.rb")
    ni.compress_type = zipfile.ZIP_DEFLATED
    zo.writestr(ni, guard)
print("preload patched:", patched, "out MB:", round(os.path.getsize(OUT) / 1e6, 1))