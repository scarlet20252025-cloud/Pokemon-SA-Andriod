"""Build a diagnostic zip: known-good nowebp2 data + pksa_probe.rb preload."""
import os, sys, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "work", "game-slim-nowebp2.zip")
OUT = os.path.join(ROOT, "work", "game-probe.zip")
PROBE = os.path.join(ROOT, "tools", "pksa_probe.rb")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")


class GZipInfo(zipfile.ZipInfo):
    def _encodeFilenameFlags(self):
        try:
            return self.filename.encode("gbk"), self.flag_bits & ~0x800
        except UnicodeEncodeError:
            return self.filename.encode("utf-8"), self.flag_bits | 0x800


zin = zipfile.ZipFile(SRC, metadata_encoding="gbk")
probe = open(PROBE, "rb").read()
patched = 0
with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as zo:
    for i in zin.infolist():
        if i.is_dir():
            continue
        data = zin.read(i)
        if i.filename == "mkxp.json":
            txt = data.decode("utf-8")
            old = '"preloadScript": ['
            if old in txt:
                txt = txt.replace(old, old + '"pksa_probe.rb", ', 1)
                patched = 1
            data = txt.encode("utf-8")
        ni = GZipInfo(i.filename, date_time=i.date_time)
        ni.compress_type = zipfile.ZIP_DEFLATED
        ni.external_attr = i.external_attr
        zo.writestr(ni, data)
    ni = GZipInfo("pksa_probe.rb")
    ni.compress_type = zipfile.ZIP_DEFLATED
    zo.writestr(ni, probe)
print("mkxp.json patched:", patched)
print("out MB:", round(os.path.getsize(OUT) / 1e6, 1))