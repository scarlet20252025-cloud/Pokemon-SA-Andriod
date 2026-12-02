"""Create the engine overlay tilemap.cpp with tilemap/atlas diagnostics.

Source: engine/mkxp-z-android-reworked/.../display/tilemap.cpp
Target: engine-patches/files/.../display/tilemap.cpp
"""
import io, os, sys

ROOT = r"E:\Games\Pokemon-SA-Andriod"
SRC = os.path.join(ROOT, "engine", "mkxp-z-android-reworked", "app", "jni",
                   "mkxp-z", "src", "display", "tilemap.cpp")
DST_DIR = os.path.join(ROOT, "engine-patches", "files", "app", "jni", "mkxp-z", "src", "display")
DST = os.path.join(DST_DIR, "tilemap.cpp")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

s = io.open(SRC, encoding="utf-8", newline="").read()
orig = s

# 1) android log include
anchor = '#include "tilemap.h"'
if anchor not in s:
    raise SystemExit("anchor tilemap.h not found")
inc = (anchor + "\n\n"
       "#ifdef __ANDROID__\n"
       "#include <android/log.h>\n"
       "#define MKXPDBG(...) __android_log_print(ANDROID_LOG_ERROR, \"MKXPDBG\", __VA_ARGS__)\n"
       "#else\n"
       "#define MKXPDBG(...) do {} while (0)\n"
       "#endif")
s = s.replace(anchor, inc, 1)

# 2) atlas info log
a2 = ('\t\tatlas.size = TileAtlas::minSize(atlas.efTilesetH, glState.caps.maxTexSize);')
if a2 not in s:
    raise SystemExit("anchor atlas.size not found")
s = s.replace(a2, a2 + '\n\t\tMKXPDBG("tilemap atlas tsH=%d efTilesetH=%d atlas=%dx%d maxTex=%d",\n'
                       '\t\t        tsH, atlas.efTilesetH, atlas.size.x, atlas.size.y,\n'
                       '\t\t        glState.caps.maxTexSize);', 1)

# 3) per-tile log for the suspicious id range, rate limited
a3 = ('\t\tVec2i texPos = TileAtlas::tileToAtlasCoor(tileX, tileY, atlas.efTilesetH, atlas.size.y);')
if a3 not in s:
    raise SystemExit("anchor texPos not found")
log3 = (a3 + '\n'
        '\t\t{\n'
        '\t\t\tstatic int dbgCount = 0;\n'
        '\t\t\tif (tileInd >= 1220 && tileInd <= 1250 && dbgCount < 40)\n'
        '\t\t\t{\n'
        '\t\t\t\t++dbgCount;\n'
        '\t\t\t\tMKXPDBG("tilemap tile=%d xy=%d,%d tileXY=%d,%d texPos=%d,%d efH=%d atlasH=%d",\n'
        '\t\t\t\t        tileInd, x, y, tileX, tileY, texPos.x, texPos.y,\n'
        '\t\t\t\t        atlas.efTilesetH, atlas.size.y);\n'
        '\t\t\t}\n'
        '\t\t}')
s = s.replace(a3, log3, 1)

os.makedirs(DST_DIR, exist_ok=True)
io.open(DST, "w", encoding="utf-8", newline="").write(s)
print("overlay written:", DST)
print("size:", len(s), "delta:", len(s) - len(orig))