"""Fix the MissingConstant crash in the Overworld ripple effect.

Overworld line 164 calls Settings::RIPPLE_ANIMATION_ID, a constant this repack
never defines -> NameError as soon as the player steps on a tile with
"shows_ripple" (e.g. Viridian Forest). Guard the call so the cosmetic ripple
is skipped when the constant is absent.

Rewrites Data/Scripts.rxdata in place (keeps a .bak-ripple).
"""
import os
import shutil
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from repack_ui_load import parse_scripts, darr, dstr, fixint  # noqa: E402

GAME = r"E:/Games/RPG/心灵与身体/extracted/心灵与身体机翻"
PATH = os.path.join(GAME, "Data", "Scripts.rxdata")
BAK = PATH + ".bak-ripple"

OLD = "spriteset&.addUserAnimation(Settings::RIPPLE_ANIMATION_ID, x, y, true, -1)"
NEW = ("spriteset&.addUserAnimation(Settings::RIPPLE_ANIMATION_ID, x, y, true, -1) "
       "if Settings.const_defined?(:RIPPLE_ANIMATION_ID)")


def main():
    raw = open(PATH, "rb").read()
    arr = parse_scripts(raw)
    hits = 0
    out = []
    for sid, name, blob in arr:
        text = zlib.decompress(blob).decode("utf-8")
        if OLD in text:
            text = text.replace(OLD, NEW)
            blob = zlib.compress(text.encode("utf-8"))
            hits += 1
        out.append((sid, name, blob))
    if not hits:
        print("anchor not found / already patched")
        return 1
    entries = []
    for sid, name, blob in out:
        entries.append(b"[" + fixint(3) + b"i" + fixint(sid) + dstr(name) + dstr(blob))
    data = b"\x04\x08" + darr(entries)
    if not os.path.exists(BAK):
        shutil.copy2(PATH, BAK)
    open(PATH, "wb").write(data)
    again = parse_scripts(open(PATH, "rb").read())
    ok = False
    for e in again:
        if e[1] == b"Overworld":
            text = zlib.decompress(e[2]).decode("utf-8")
            ok = NEW in text
    print("patched entries:", hits, "entries:", len(again), "verify:", ok,
          "bytes:", len(data))
    return 0


if __name__ == "__main__":
    sys.exit(main())
