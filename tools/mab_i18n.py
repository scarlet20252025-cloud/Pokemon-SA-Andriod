"""Mind & Body message-file tooling (Essentials MessageTypes .dat).

The .dat files are Ruby Marshal dumps of an Array of Hashes: {original_text =>
translated_text}. The 机翻 pack translated dialogue but left most Pokedex prose
as English (value == key). This tool exports those gaps, merges translations
back, and writes Marshal that the game can load.

Usage:
  python tools/mab_i18n.py export   # gaps -> work/mab-i18n/gaps.json + chunks
  python tools/mab_i18n.py merge    # work/mab-i18n/zh_*.json -> new .dat files
  python tools/mab_i18n.py stats
  python tools/mab_i18n.py roundtrip  # parser/writer self-check
"""
import codecs
import io
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from repack_ui_load import Marshal  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME = r"E:/Games/RPG/心灵与身体/extracted/心灵与身体机翻"
DATA = os.path.join(GAME, "Data")
OUT = os.path.join(ROOT, "work", "mab-i18n")
FILES = {"core": "messages_chinese_core.dat", "game": "messages_chinese_game.dat"}


def load_dat(path):
    raw = open(path, "rb").read()
    assert raw[:3] == b"\x04\x08[", "not a marshal array: " + path
    m = Marshal(raw[2:])
    v = m.load()
    assert m.p == len(m.d), "trailing bytes in " + path
    return v


# ---------------------------------------------------------------- marshal out
def fixint(n):
    if n == 0:
        return b"\x00"
    if 1 <= n <= 122:
        return bytes([5 + n])
    if 123 <= n <= 255:
        return b"\x01" + bytes([n])
    if 256 <= n <= 65535:
        return b"\x02" + n.to_bytes(2, "little")
    if 65536 <= n <= 0xFFFFFF:
        return b"\x03" + n.to_bytes(3, "little")
    return b"\x04" + n.to_bytes(4, "little")


def dstr(b):
    """I" string with the :E (UTF-8) ivar, matching the game's files."""
    return b'I"' + fixint(len(b)) + b + fixint(1) + b":" + fixint(1) + b"E" + b"T"


def dnil():
    return b"0"


def dhash(pairs):
    out = [b"{" + fixint(len(pairs))]
    for k, v in pairs:
        out.append(dstr(k))
        out.append(dstr(v) if v is not None else dnil())
    return b"".join(out)


def darray(items):
    out = [b"[" + fixint(len(items))]
    for it in items:
        if it is None:
            out.append(dnil())
        elif isinstance(it, list):
            out.append(darray(it))
        elif isinstance(it, dict):
            out.append(dhash(list(it.items())))
        else:
            raise TypeError(type(it))
    return b"".join(out)


def save_dat(path, arr):
    data = b"\x04\x08" + darray(arr)
    with open(path, "wb") as f:
        f.write(data)
    return len(data)


def dec(v):
    if isinstance(v, bytes):
        return v.decode("utf-8", "replace")
    return str(v)


IDENT = re.compile(r"[/\\_\\.]|Graphics|Audio|PBS|\\.rxdata|\\{|\\}|%[sd]|\\n")


def is_prose(s):
    """True for anything that should read as Chinese in game.

    Covers full Pokedex prose, trainer quotes, short labels and proper names;
    excludes file paths, identifiers and format strings.
    """
    if not re.search(r"[A-Za-z]{2,}", s):
        return False
    if IDENT.search(s):
        return False
    return True


def gaps():
    """[(file, entry_index, english_text)] still equal to their key."""
    out = []
    for tag, name in FILES.items():
        arr = load_dat(os.path.join(DATA, name))
        for i, d in enumerate(arr):
            if not isinstance(d, dict):
                continue
            for k, v in d.items():
                ks = dec(k)
                if dec(v) == ks and is_prose(ks):
                    out.append((tag, i, ks))
    return out


def export():
    os.makedirs(OUT, exist_ok=True)
    items = gaps()
    seen = set()
    uniq = []
    for tag, i, s in items:
        if s in seen:
            continue
        seen.add(s)
        uniq.append({"file": tag, "entry": i, "en": s})
    with io.open(os.path.join(OUT, "gaps.json"), "w", encoding="utf-8") as f:
        json.dump(uniq, f, ensure_ascii=False, indent=1)
    print("gaps:", len(uniq))
    chunk_dir = os.path.join(OUT, "chunks")
    os.makedirs(chunk_dir, exist_ok=True)
    per = 120
    n = 0
    for start in range(0, len(uniq), per):
        part = uniq[start:start + per]
        with io.open(os.path.join(chunk_dir, "chunk_%03d.json" % n), "w",
                     encoding="utf-8") as f:
            json.dump(part, f, ensure_ascii=False, indent=1)
        n += 1
    print("chunks:", n)


def merge():
    trans = {}
    for name in sorted(os.listdir(OUT)):
        if not (name.startswith("zh_") and name.endswith(".json")):
            continue
        with io.open(os.path.join(OUT, name), encoding="utf-8") as f:
            for item in json.load(f):
                en = item.get("en")
                zh = item.get("zh")
                if en and zh:
                    trans[en] = zh
    print("translations:", len(trans))
    for tag, name in FILES.items():
        path = os.path.join(DATA, name)
        arr = load_dat(path)
        n = 0
        for i, d in enumerate(arr):
            if not isinstance(d, dict):
                continue
            for k, v in list(d.items()):
                ks = dec(k)
                if dec(v) == ks and ks in trans:
                    d[k] = trans[ks].encode("utf-8")
                    n += 1
        size = save_dat(path, arr)
        print("%s: %d strings translated, %d bytes" % (name, n, size))


def stats():
    for tag, name in FILES.items():
        arr = load_dat(os.path.join(DATA, name))
        total = same = prose = 0
        for d in arr:
            if not isinstance(d, dict):
                continue
            for k, v in d.items():
                total += 1
                ks = dec(k)
                if dec(v) == ks:
                    same += 1
                    if is_prose(ks):
                        prose += 1
        print("%s: entries=%d untranslated=%d prose_gaps=%d" % (name, total, same, prose))


def roundtrip():
    for tag, name in FILES.items():
        path = os.path.join(DATA, name)
        arr = load_dat(path)
        tmp = os.path.join(OUT, "rt_" + name)
        os.makedirs(OUT, exist_ok=True)
        save_dat(tmp, arr)
        again = load_dat(tmp)
        ok = len(again) == len(arr) and all(
            (a is None) == (b is None) for a, b in zip(arr, again))
        same = 0
        for a, b in zip(arr, again):
            if isinstance(a, dict) and b is not None:
                same += 1 if [dec(x) for x in a.values()] == [dec(x) for x in b.values()] else 0
        print("%s roundtrip: entries_ok=%s dicts_equal=%d/%d size=%d" %
              (name, ok, same, len([x for x in arr if isinstance(x, dict)]), os.path.getsize(tmp)))


def main(argv):
    if not argv or argv[0] == "stats":
        return stats()
    if argv[0] == "export":
        return export()
    if argv[0] == "merge":
        return merge()
    if argv[0] == "roundtrip":
        return roundtrip()
    print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
