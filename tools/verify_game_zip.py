"""Verify / repair the preload invariants of a game zip.

Usage:
  python tools/verify_game_zip.py <zip> [--fix <out_zip>]

Checks:
  * required entries: Data/Scripts.rxdata, Game.ini, mkxp.json
  * pksa_extguard.rb and pksa_skipintro.rb exist
  * mkxp.json's "preloadScript" list contains both
  * duplicate or path-traversing entry names
  * optional "zipMount" flag presence is reported
With --fix, writes a repaired copy (temp + rename) to <out_zip>.

Exit codes: 0 = OK (or repaired), 1 = problems and no --fix, 2 = usage/IO.
"""
import io
import os
import posixpath
import re
import sys
import zipfile

REQUIRED = ["pksa_extguard.rb", "pksa_skipintro.rb"]
MUST_EXIST = ["Game.ini", "mkxp.json", "Data/Scripts.rxdata"]


class GZipInfo(zipfile.ZipInfo):
    def _encodeFilenameFlags(self):
        try:
            return self.filename.encode("gbk"), self.flag_bits & ~0x800
        except UnicodeEncodeError:
            return self.filename.encode("utf-8"), self.flag_bits | 0x800


def unsafe_name(name):
    norm = posixpath.normpath(name)
    return (name.startswith("/") or norm == ".." or norm.startswith("../")
            or norm.split("/")[0] == "..")


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    src = sys.argv[1]
    fix_out = None
    if "--fix" in sys.argv:
        i = sys.argv.index("--fix")
        if i + 1 >= len(sys.argv):
            print(__doc__)
            return 2
        fix_out = sys.argv[i + 1]

    try:
        zin = zipfile.ZipFile(src, metadata_encoding="gbk")
    except Exception as exc:  # noqa: BLE001
        print("ERROR: cannot open %s: %s" % (src, exc))
        return 2

    infos = zin.infolist()
    names = [i.filename for i in infos]
    name_set = set(names)
    problems = []

    for f in MUST_EXIST:
        if f not in name_set:
            problems.append("missing required entry: " + f)
    if len(names) != len(name_set):
        dup = sorted({n for n in names if names.count(n) > 1})
        problems.append("duplicate entries: %d (%s)" % (
            len(names) - len(name_set), ", ".join(dup[:5])))
    bad = [n for n in names if unsafe_name(n)]
    if bad:
        problems.append("unsafe paths: " + ", ".join(bad[:5]))

    txt = None
    preload = ""
    preload_span = None
    try:
        txt = zin.read("mkxp.json").decode("utf-8")
    except KeyError:
        problems.append("mkxp.json missing; cannot inspect preloadScript")
    except Exception as exc:  # noqa: BLE001
        problems.append("mkxp.json unreadable: %s" % exc)
    if txt is not None:
        m = re.search(r'"preloadScript"\s*:\s*\[(.*?)\]', txt, re.S)
        if m:
            preload = m.group(1)
            preload_span = m.group(0)
        else:
            problems.append('mkxp.json has no "preloadScript": [...] list')
        print("zipMount flag:", "yes" if '"zipMount"' in txt else "no")

    for f in REQUIRED:
        if f not in name_set:
            problems.append("missing file: " + f)
        elif preload_span is not None and f not in preload:
            problems.append("not in preloadScript: " + f)

    if preload_span is not None:
        print("preload entries:", re.findall(r'"([^"]+\.rb)"', preload))
    if not problems:
        print("OK: preload/path invariants satisfied")
        return 0

    print("PROBLEMS:")
    for p in problems:
        print("  -", p)
    if not fix_out:
        return 1

    # Repair: add missing preload entries (files must already exist), keeping
    # everything else byte-identical. Never truncate the source: write .part,
    # then rename over the destination.
    new_preload = preload
    changed = False
    if preload_span is not None:
        for f in REQUIRED:
            if f not in new_preload and f in name_set:
                new_preload = ' "%s",' % f + new_preload
                changed = True
    if not changed:
        print("nothing safely repairable; refusing to rewrite the zip")
        return 1

    txt = txt.replace(preload_span, '"preloadScript": [' + new_preload + ']')
    part = fix_out + ".part"
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as zo:
            for i in infos:
                if i.is_dir():
                    continue
                data = zin.read(i)
                if i.filename == "mkxp.json":
                    data = txt.encode("utf-8")
                ni = GZipInfo(i.filename, date_time=i.date_time)
                ni.compress_type = i.compress_type
                ni.external_attr = i.external_attr
                zo.writestr(ni, data)
        os.replace(part, fix_out)
    except Exception:
        try:
            os.remove(part)
        except OSError:
            pass
        raise
    finally:
        zin.close()
    print("repaired ->", fix_out)
    return 0


if __name__ == "__main__":
    sys.exit(main())