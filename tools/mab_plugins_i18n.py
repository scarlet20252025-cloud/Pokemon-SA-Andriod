"""Translate hard-coded _INTL("...") strings inside Plugins/**/*.rb.

The 机翻 pack only translated the message files; plugin literals such as
pbMessage(_INTL("New quest discovered!")) stay English. This tool exports the
literals, merges translations back into the .rb files, and skips anything with
Ruby interpolation (#{...}) so the code cannot break.

  python tools/mab_plugins_i18n.py export
  python tools/mab_plugins_i18n.py merge
  python tools/mab_plugins_i18n.py stats
"""
import io
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME = r"E:/Games/RPG/心灵与身体/extracted/心灵与身体机翻"
PLUGINS = os.path.join(GAME, "Plugins")
OUT = os.path.join(ROOT, "work", "mab-i18n-plugin")
CJK = re.compile(r"[\u4e00-\u9fff]")
# _INTL("...") with backslash escapes; stops at an unescaped quote
LIT = re.compile(r'_INTL\("((?:[^"\\]|\\.)*)"\)')


def files():
    for base, _, names in os.walk(PLUGINS):
        for n in names:
            if n.endswith(".rb"):
                yield os.path.join(base, n)


def english(s):
    return bool(re.search(r"[A-Za-z]{3,}", s)) and not CJK.search(s) and "#{" not in s


def export():
    os.makedirs(OUT, exist_ok=True)
    seen = {}
    for path in files():
        text = io.open(path, encoding="utf-8", newline=None).read()
        for m in LIT.finditer(text):
            lit = m.group(1)
            if english(lit):
                seen.setdefault(lit, 0)
                seen[lit] += 1
    items = [{"en": k} for k in sorted(seen)]
    with io.open(os.path.join(OUT, "gaps.json"), "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=1)
    chunk_dir = os.path.join(OUT, "chunks")
    os.makedirs(chunk_dir, exist_ok=True)
    per = 120
    n = 0
    for start in range(0, len(items), per):
        with io.open(os.path.join(chunk_dir, "pchunk_%03d.json" % n), "w",
                     encoding="utf-8") as f:
            json.dump(items[start:start + per], f, ensure_ascii=False, indent=1)
        n += 1
    print("plugin literals:", len(items), "chunks:", n)


def merge():
    trans = {}
    for name in sorted(os.listdir(OUT)):
        if name.startswith("pzh_") and name.endswith(".json"):
            for item in json.load(io.open(os.path.join(OUT, name), encoding="utf-8")):
                if item.get("en") and item.get("zh"):
                    trans[item["en"]] = item["zh"]
    print("translations:", len(trans))
    changed = 0
    for path in files():
        text = io.open(path, encoding="utf-8", newline=None).read()
        def repl(m):
            lit = m.group(1)
            return '_INTL("%s")' % trans[lit] if lit in trans else m.group(0)
        new = LIT.sub(repl, text)
        if new != text:
            io.open(path, "w", encoding="utf-8", newline="").write(new)
            changed += 1
    print("files rewritten:", changed)


def stats():
    total = 0
    for path in files():
        for m in LIT.finditer(io.open(path, encoding="utf-8", newline=None).read()):
            if english(m.group(1)):
                total += 1
    print("untranslated plugin literals:", total)


def main(argv):
    cmd = argv[0] if argv else "stats"
    if cmd == "export":
        return export()
    if cmd == "merge":
        return merge()
    return stats()


if __name__ == "__main__":
    main(sys.argv[1:])
