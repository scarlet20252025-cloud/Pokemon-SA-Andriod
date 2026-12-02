"""Prepare overrides that add probe5 (tileset size / max tile id) at runtime.

Pushes (via adb) nothing by itself: writes files under work/ovr/ and a patched
mkxp.json whose preloadScript includes pksa_probe5.rb.
"""
import os, sys, zipfile

ROOT = r"E:\Games\Pokemon-SA-Andriod"
SRC = os.path.join(ROOT, "work", "game-slim-nowebp2.zip")
OVR = os.path.join(ROOT, "work", "ovr")
PROBE = os.path.join(ROOT, "tools", "pksa_probe5.rb")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

os.makedirs(OVR, exist_ok=True)
zin = zipfile.ZipFile(SRC, metadata_encoding="gbk")
txt = zin.read("mkxp.json").decode("utf-8")
old = '"preloadScript": ['
if "pksa_probe5.rb" not in txt:
    txt = txt.replace(old, old + '"pksa_probe5.rb", ', 1)
open(os.path.join(OVR, "mkxp.json"), "w", encoding="utf-8", newline="").write(txt)
open(os.path.join(OVR, "pksa_probe5.rb"), "wb").write(open(PROBE, "rb").read())
print("prepared overrides:", os.listdir(OVR))