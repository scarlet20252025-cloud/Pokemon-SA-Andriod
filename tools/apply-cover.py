"""Apply a cover image to every launcher icon density of the decompiled SAplay res tree.

Usage:
  python tools/apply-cover.py <cover.png> <res-dir> [--preview <dir>]

Called by tools/build-standalone.ps1 -CoverPng <path>. Overwrites, per existing
mipmap-<dpi> directory (mdpi..xxxhdpi):

  ic_launcher.png             legacy icon: cover scaled to 48/72/96/144/192
  ic_launcher_foreground.png  adaptive foreground: cover fitted into the 66/108
                              safe zone, centered on a transparent 108dp canvas,
                              so launcher masks (circle/squircle) never crop the
                              cover or its bottom "Pokemon SA" text strip
  ic_launcher_background.png  adaptive background: cover scaled to fill the full
                              108dp canvas, gaussian-blurred and slightly darkened
  ic_launcher_monochrome.png  Android 13 themed icon: cover luminance as alpha
                              of white, full canvas (system tints it)

Target sizes are read from the existing PNGs when present (so a non-standard
source apk keeps its own dimensions), else the standard table above is used.
With --preview, every generated file is also written to <dir>/mipmap-<dpi>/ and
a circle-masked composite (xxxhdpi) is written to <dir>/adaptive-circle-preview.png
to simulate an Android 8+ launcher. All written files are reopened and size-checked.
Exit code 0 = all densities applied and verified.
"""
import argparse
import os
import sys

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

DENSITIES = ["mdpi", "hdpi", "xhdpi", "xxhdpi", "xxxhdpi"]
LEGACY_STD = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}
ADAPT_STD = {"mdpi": 108, "hdpi": 162, "xhdpi": 216, "xxhdpi": 324, "xxxhdpi": 432}
SAFE_RATIO = 66.0 / 108.0  # adaptive-icon guaranteed safe zone / full canvas
VISIBLE_RATIO = 72.0 / 108.0  # typical launcher mask visible diameter / canvas


def existing_size(path, fallback):
    if os.path.isfile(path):
        with Image.open(path) as im:
            if im.size[0] == im.size[1]:
                return im.size[0]
    return fallback


def make_legacy(cover, size):
    return cover.resize((size, size), Image.LANCZOS)


def make_foreground(cover, size):
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    inner = max(1, round(size * SAFE_RATIO))
    img = cover.resize((inner, inner), Image.LANCZOS)
    off = (size - inner) // 2
    canvas.paste(img, (off, off), img)
    return canvas


def make_background(cover, size):
    bg = cover.resize((size, size), Image.LANCZOS)
    bg = bg.filter(ImageFilter.GaussianBlur(max(2, size // 18)))
    return ImageEnhance.Brightness(bg).enhance(0.85)


def make_monochrome(cover, size):
    lum = cover.resize((size, size), Image.LANCZOS).convert("L")
    white = Image.new("L", (size, size), 255)
    return Image.merge("RGBA", (white, white, white, lum))


def save_verified(img, path, expect):
    img.save(path)
    with Image.open(path) as check:
        if check.size != (expect, expect):
            raise RuntimeError("size check failed for %s: %s != %s" % (path, check.size, expect))
    return "%s  %dx%d" % (path, expect, expect)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cover")
    ap.add_argument("resdir")
    ap.add_argument("--preview", default="")
    args = ap.parse_args()

    with Image.open(args.cover) as im:
        cover = im.convert("RGBA")
    print("cover: %s %dx%d" % (args.cover, cover.width, cover.height))

    applied = []
    biggest = None  # (size, bg, fg) for the circle-mask preview
    for dpi in DENSITIES:
        d = os.path.join(args.resdir, "mipmap-" + dpi)
        if not os.path.isdir(d):
            print("skip mipmap-%s (absent)" % dpi)
            continue
        legacy_size = existing_size(os.path.join(d, "ic_launcher.png"), LEGACY_STD[dpi])
        adapt_size = existing_size(os.path.join(d, "ic_launcher_foreground.png"), ADAPT_STD[dpi])
        jobs = [
            ("ic_launcher.png", make_legacy(cover, legacy_size), legacy_size),
            ("ic_launcher_foreground.png", make_foreground(cover, adapt_size), adapt_size),
            ("ic_launcher_background.png", make_background(cover, adapt_size), adapt_size),
            ("ic_launcher_monochrome.png", make_monochrome(cover, adapt_size), adapt_size),
        ]
        for name, img, size in jobs:
            applied.append(save_verified(img, os.path.join(d, name), size))
            if args.preview:
                pd = os.path.join(args.preview, "mipmap-" + dpi)
                os.makedirs(pd, exist_ok=True)
                save_verified(img, os.path.join(pd, name), size)
        if biggest is None or adapt_size > biggest[0]:
            biggest = (adapt_size, jobs[2][1], jobs[1][1])
        print("mipmap-%s: legacy=%d adaptive=%d OK" % (dpi, legacy_size, adapt_size))

    if not applied:
        print("ERROR: no mipmap-<dpi> directories found under %s" % args.resdir)
        return 1

    if args.preview and biggest is not None:
        size, bg, fg = biggest
        comp = Image.alpha_composite(bg, fg)
        mask = Image.new("L", (size, size), 0)
        dia = round(size * VISIBLE_RATIO)
        off = (size - dia) // 2
        ImageDraw.Draw(mask).ellipse((off, off, off + dia - 1, off + dia - 1), fill=255)
        out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        out.paste(comp, (0, 0), mask)
        p = os.path.join(args.preview, "adaptive-circle-preview.png")
        save_verified(out, p, size)
        applied.append(p + "  (circle-mask simulation)")

    print("--- applied %d files ---" % len(applied))
    for line in applied:
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
