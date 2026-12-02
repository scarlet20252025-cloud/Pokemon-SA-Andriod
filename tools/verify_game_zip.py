"""Verify / repair the preload invariants of a game zip.

Usage:
  python tools/verify_game_zip.py <zip> [--fix <out_zip>]

Checks:
  * pksa_extguard.rb and pksa_skipintro.rb exist
  * mkxp.json's "preloadScript" list contains both
  * optional "zipMount" flag presence is reported
With --fix, writes a repaired copy to <out_zip>.
"""
import io, json, os, re, sys, zipfile

REQUIRED = ["pksa_extguard.rb", "pksa_skipintro.rb"]
ROOT = r"E:\Games\Pokemon-SA-Andriod"


class GZipInfo(zipfile.ZipInfo):
    def _encodeFilenameFlags(self):
        try:
            return self.filename.encode("gbk"), self.flag_bits & ~0x800
        except UnicodeEncodeError:
            return self.filename.encode("utf-8"), self.flag_bits | 0x800


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    src = sys.argv[1]
    fix_out = None
    if "--fix" in sys.argv:
        fix_out = sys.argv[sys.argv.index("--fix") + 1]

    zin = zipfile.ZipFile(src, metadata_encoding="gbk")
    names = set(zin.namelist())
    txt = zin.read("mkxp.json").decode("utf-8")
    m = re.search(r'"preloadScript"\s*:\s*\[(.*?)\]', txt, re.S)
    preload = m.group(1) if m else ""
    problems = []
    for f in REQUIRED:
        if f not in names:
            problems.append("missing file: " + f)
        if f not in preload:
            problems.append("not in preloadScript: " + f)
    if "pksa_extguard.rb" not in preload and "pksa_extguard.rb" in names:
        pass
    print("zipMount flag:", "yes" if '"zipMount"' in txt else "no")
    print("preload entries:", re.findall(r'"([^"]+\.rb)"', preload))
    if not problems:
        print("OK: preload invariants satisfied")
        return
    print("PROBLEMS:")
    for p in problems:
        print("  -", p)
    if not fix_out:
        sys.exit(1)

    # Repair: add missing preload entries (files must already exist in the zip).
    new_preload = preload
    for f in REQUIRED:
        if f not in new_preload and f in names:
            new_preload = ' "%s",' % f + new_preload
    txt = txt.replace(m.group(0), '"preloadScript": [' + new_preload + ']')
    with zipfile.ZipFile(fix_out, "w", zipfile.ZIP_DEFLATED) as zo:
        for i in zin.infolist():
            if i.is_dir():
                continue
            data = zin.read(i)
            if i.filename == "mkxp.json":
                data = txt.encode("utf-8")
            ni = GZipInfo(i.filename, date_time=i.date_time)
            ni.compress_type = zipfile.ZIP_DEFLATED
            ni.external_attr = i.external_attr
            zo.writestr(ni, data)
    print("repaired ->", fix_out)


if __name__ == "__main__":
    main()