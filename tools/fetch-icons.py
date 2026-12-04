#!/usr/bin/env python3
"""Fetch Material Symbols (outlined, 24px) and convert them to Android
VectorDrawable XML under work/saplay-decompiled/res/drawable.

Why SVG -> VectorDrawable instead of bitmaps: the app draws its own UI with no
resource pipeline of its own, and VectorDrawable is just XML that apktool
compiles like any other drawable. The Java side looks icons up by name with
Resources.getIdentifier(), so nothing here needs to touch R.java.

Usage:  python tools/fetch-icons.py
"""
import io
import os
import re
import sys
import urllib.request

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(REPO, "work", "saplay-decompiled", "res", "drawable")

BASE = ("https://raw.githubusercontent.com/google/material-design-icons/master/"
        "symbols/web/%s/materialsymbolsoutlined/%s_24px.svg")

# icon name in code -> Material Symbols name
ICONS = {
    "pksa_ic_appearance": "palette",
    "pksa_ic_control": "sports_esports",
    "pksa_ic_keys": "keyboard",
    "pksa_ic_save": "save",
    "pksa_ic_cloud": "cloud",
    "pksa_ic_misc": "more_horiz",

    "pksa_ic_image": "image",
    "pksa_ic_gallery": "photo_library",
    "pksa_ic_dark": "dark_mode",
    "pksa_ic_portrait": "screen_rotation",
    "pksa_ic_rotate": "screen_lock_rotation",
    "pksa_ic_fullscreen": "fullscreen",

    "pksa_ic_scale": "open_in_full",
    "pksa_ic_opacity": "opacity",
    "pksa_ic_dpad": "gamepad",
    "pksa_ic_diagonal": "control_camera",
    "pksa_ic_vibrate": "vibration",
    "pksa_ic_gamepad": "videogame_asset",

    "pksa_ic_key": "vpn_key",
    "pksa_ic_size": "format_size",
    "pksa_ic_edit": "edit",
    "pksa_ic_move": "open_with",

    "pksa_ic_export": "upload",
    "pksa_ic_import": "download",

    "pksa_ic_account": "person",
    "pksa_ic_upload": "cloud_upload",
    "pksa_ic_download": "cloud_download",
    "pksa_ic_list": "list",

    "pksa_ic_home": "home",
    "pksa_ic_exit": "logout",
}

PATH_RE = re.compile(r'<path[^>]*\sd="([^"]+)"', re.S)
VIEW_RE = re.compile(r'viewBox="([-\d.\s]+)"')


def fetch(name):
    url = BASE % (name, name)
    with urllib.request.urlopen(url, timeout=20) as r:
        return r.read().decode("utf-8")


def convert(svg):
    m = VIEW_RE.search(svg)
    if not m:
        raise ValueError("no viewBox")
    nums = [float(x) for x in m.group(1).split()]
    minx, miny, w, h = nums
    paths = PATH_RE.findall(svg)
    if not paths:
        raise ValueError("no path data")
    body = []
    for d in paths:
        body.append('        <path android:fillColor="#FFFFFFFF"\n'
                    '              android:pathData="%s" />' % d.replace('"', "&quot;"))
    group = ('    <group android:translateX="%g" android:translateY="%g">\n%s\n    </group>'
             % (-minx, -miny, "\n".join(body)))
    return ('<?xml version="1.0" encoding="utf-8"?>\n'
            '<vector xmlns:android="http://schemas.android.com/apk/res/android"\n'
            '    android:width="24dp"\n'
            '    android:height="24dp"\n'
            '    android:viewportWidth="%g"\n'
            '    android:viewportHeight="%g">\n%s\n</vector>\n'
            % (w, h, group))


def main():
    os.makedirs(OUT, exist_ok=True)
    ok = 0
    for local, remote in ICONS.items():
        dest = os.path.join(OUT, local + ".xml")
        try:
            svg = fetch(remote)
            xml = convert(svg)
            io.open(dest, "w", encoding="utf-8", newline="\n").write(xml)
            ok += 1
            print("ok  ", local, "<-", remote)
        except Exception as exc:
            print("FAIL", local, "<-", remote, ":", exc)
    print("\n%d/%d icons written to %s" % (ok, len(ICONS), OUT))
    if ok == 0:
        sys.exit(1)


if __name__ == "__main__":
    main()