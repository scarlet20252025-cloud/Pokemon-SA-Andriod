"""Mean-absolute-diff of two PNGs downscaled to 128x64 grayscale (0-255).

Usage: python imgdiff.py a.png b.png [x,y,w,h]  -> prints MAD float.
Optional 3rd arg crops BOTH images to the box before downscaling; used to
compare only the constant title-logo region (the title trainer cast is
randomized per boot, so full-frame MAD can never match across boots).
Used by measure-boot-real.ps1 to detect "title screen reached" on devices
whose logcat is restricted (vivo), where logcat-based timing is unavailable.
"""
import sys
from PIL import Image


def sig(p, box):
    im = Image.open(p).convert("L")
    if box:
        im = im.crop(box)
    im = im.resize((128, 64))
    return list(im.getdata())


box = None
if len(sys.argv) > 3:
    x, y, w, h = (int(v) for v in sys.argv[3].split(","))
    box = (x, y, x + w, y + h)
a, b = sig(sys.argv[1], box), sig(sys.argv[2], box)
mad = sum(abs(x - y) for x, y in zip(a, b)) / len(a)
print(f"{mad:.2f}")