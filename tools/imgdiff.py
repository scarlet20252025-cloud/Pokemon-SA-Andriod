"""Mean-absolute-diff of two PNGs downscaled to 128x64 grayscale (0-255).

Usage: python imgdiff.py a.png b.png  -> prints MAD float.
Used by measure-boot-real.ps1 to detect "title screen reached" on devices
whose logcat is restricted (vivo), where logcat-based timing is unavailable.
"""
import sys
from PIL import Image


def sig(p):
    im = Image.open(p).convert("L").resize((128, 64))
    return list(im.getdata())


a, b = sig(sys.argv[1]), sig(sys.argv[2])
mad = sum(abs(x - y) for x, y in zip(a, b)) / len(a)
print(f"{mad:.2f}")