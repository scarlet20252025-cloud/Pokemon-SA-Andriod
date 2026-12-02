"""Prepare overrides that add the extended-layer bounds guard (pksa_extguard.rb)."""
import os, sys, zipfile

ROOT = r"E:\Games\Pokemon-SA-Andriod"
SRC = os.path.join(ROOT, "work", "game-slim-nowebp2.zip")
OVR = os.path.join(ROOT, "work", "ovr")
PROBE = os.path.join(ROOT, "tools", "pksa_extguard.rb")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

os.makedirs(OVR, exist_ok=True)
txt = zipfile.ZipFile(SRC).read("mkxp.json").decode("utf-8")
marker = '"preloadScript": ['
if "pksa_extguard.rb" not in txt:
    txt = txt.replace(marker, marker + '"pksa_extguard.rb", ', 1)
open(os.path.join(OVR, "mkxp.json"), "w", encoding="utf-8", newline="").write(txt)
open(os.path.join(OVR, "pksa_extguard.rb"), "wb").write(open(PROBE, "rb").read())
print("prepared extguard overrides")