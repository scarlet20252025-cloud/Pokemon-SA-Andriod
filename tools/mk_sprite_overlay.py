"""Engine root fix (CRLF-safe): clamp Sprite src_rect without negative bounds."""
import io, os, sys

ROOT = r"E:\Games\Pokemon-SA-Andriod"
SRC = os.path.join(ROOT, "engine", "mkxp-z-android-reworked", "app", "jni",
                   "mkxp-z", "src", "display", "sprite.cpp")
DST_DIR = os.path.join(ROOT, "engine-patches", "files", "app", "jni", "mkxp-z", "src", "display")
DST = os.path.join(DST_DIR, "sprite.cpp")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

s = io.open(SRC, encoding="utf-8", newline="").read()
nl = "\r\n" if "\r\n" in s else "\n"

old = nl.join([
    "        rect.w = clamp<int>(rect.w, 0, bmSize.x-rect.x);",
    "        rect.h = clamp<int>(rect.h, 0, bmSize.y-rect.y);",
])
new = nl.join([
    "        /* Clamp against the bitmap, but never let the upper bound go",
    "         * negative: an out-of-range src_rect (e.g. an invalid tile id",
    "         * from a Ruby map renderer) used to yield a negative height and",
    "         * a huge up-extending smear. */",
    "        const int maxW = bmSize.x > rect.x ? bmSize.x - rect.x : 0;",
    "        const int maxH = bmSize.y > rect.y ? bmSize.y - rect.y : 0;",
    "        rect.w = clamp<int>(rect.w, 0, maxW);",
    "        rect.h = clamp<int>(rect.h, 0, maxH);",
])
if old not in s:
    raise SystemExit("anchor not found (nl=%r)" % nl)
s = s.replace(old, new, 1)
os.makedirs(DST_DIR, exist_ok=True)
io.open(DST, "w", encoding="utf-8", newline="").write(s)
print("overlay written:", DST)