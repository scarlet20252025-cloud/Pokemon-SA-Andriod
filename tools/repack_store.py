"""Repack the game zip as STORED (no per-entry deflate).

Why: the fd mount reads entries through PHYSFS directly from the APK asset.
With every entry DEFLATED, each image/audio open pays a deflate pass on the
weak Snapdragon 710 CPUs, which shows up as multi-second menu stalls. STORED
removes that CPU cost; the APK grows by roughly the compressible share (~90MB).

Entry names are kept byte-for-byte: entries without the UTF-8 flag are cp437
decoded by zipfile and must be encoded back as cp437; flagged entries go back
as UTF-8. (A plain cp437 re-encode fails on the UTF-8 names.)
"""
import sys
import zipfile

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

SRC = sys.argv[1] if len(sys.argv) > 1 else "work/game-fd3-opt.zip"
OUT = sys.argv[2] if len(sys.argv) > 2 else "work/game-store.zip"


def enc(info):
    if info.flag_bits & 0x800:
        return info.filename.encode("utf-8"), 0x800
    return info.filename.encode("cp437"), 0


orig = zipfile.ZipInfo._encodeFilenameFlags
zipfile.ZipInfo._encodeFilenameFlags = enc
try:
    zin = zipfile.ZipFile(SRC)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_STORED, allowZip64=True) as zout:
        for i, info in enumerate(zin.infolist()):
            data = zin.read(info.filename)
            ni = zipfile.ZipInfo(info.filename, info.date_time)
            ni.compress_type = zipfile.ZIP_STORED
            ni.external_attr = info.external_attr
            ni.internal_attr = info.internal_attr
            ni.create_system = info.create_system
            zout.writestr(ni, data)
            if (i + 1) % 10000 == 0:
                print("  %d entries" % (i + 1), flush=True)
finally:
    zipfile.ZipInfo._encodeFilenameFlags = orig

print("wrote", OUT)