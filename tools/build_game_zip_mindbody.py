"""Build work/mindbody-game.zip from the extracted Mind & Body folder.

- ASCII/GBK entry names without the UTF-8 flag (the SAplay shell decodes GBK).
- Skips Windows-only files (Game.exe, DLLs, logs, the Reborn demo folder,
  saves at the root, launcher settings).
- Adds the mkxp/Essentials compat preloads used by the SA port and points
  mkxp.json's preloadScript at them.
"""
import io
import os
import re
import zipfile

SRC = r"E:/Games/RPG/心灵与身体/extracted/心灵与身体机翻"
OUT = r"E:/Games/Pokemon-SA-Andriod/work/mindbody-game.zip"
HOOKS = r"E:/Games/Pokemon-SA-Andriod/game-hooks/mindbody"
# Graphics fallbacks copied from the SA build: the Mind & Body repack is
# missing some RTP-era tilesets (Inside.png, Fountain2.png, ...), which
# leaves map tiles blank while autotiles still draw.
FALLBACK = r"E:/Games/Pokemon-SA-Andriod/work/fallback-graphics"

HOOK_FILES = [
    "mb_pbs_bootstrap.rb",
    "pksa_extguard.rb",
    "pksa_skipintro.rb",
    "android_zlib.rb",
    "win32_wrap.rb",
    "mkxp_wrap.rb",
    "ruby_classic_wrap.rb",
    "pk_plugins_compat.rb",
    "pk_launch_compat.rb",
]

SKIP_TOP = {
    "Reborn-19.5.0-windows 19.5.36 - 0.98汉化公测版",
    "Walkthroughs & Guides",
    "UserData",
}
SKIP_FILES = {
    "Game.exe", "RGSS104E.dll", "x64-msvcrt-ruby310.dll", "zlib1.dll",
    "logs.txt", "settings.json", "gamepad.json", "keymap.json",
    ".online_path_cache", "knownpoint.bmp", "selpoint.bmp",
    "Auto 1.rxdata", "Auto 2.rxdata", "Auto 3.rxdata", "File A.rxdata",
}


class GBKZipInfo(zipfile.ZipInfo):
    def _encodeFilenameFlags(self):
        try:
            return self.filename.encode("gbk"), self.flag_bits & ~0x800
        except UnicodeEncodeError:
            return self.filename.encode("utf-8"), self.flag_bits | 0x800


def patch_mkxp_json(raw):
    text = raw.decode("utf-8")
    if '"preloadScript"' in text:
        text = re.sub(r'"preloadScript"\s*:\s*\[[^\]]*\]',
                      '"preloadScript": ' + repr(HOOK_FILES).replace("'", '"'),
                      text, count=1)
    else:
        # insert right after the opening brace, keeping the comments intact
        idx = text.index("{") + 1
        block = '\n    "preloadScript": ' + repr(HOOK_FILES).replace("'", '"') + ",\n"
        text = text[:idx] + block + text[idx:]
    # mkxp's readConfFile() runs the file through uchardet + iconv. A mostly
    # ASCII file with one or two high bytes makes uchardet guess a legacy
    # charset (e.g. ISO-8859-1); bionic's iconv_open() can return -1 for those
    # and the unchecked handle crashes the engine (SIGSEGV in libiconv).
    # Keep mkxp.json pure ASCII: JSON-escape every non-ASCII character.
    text = "".join(c if ord(c) < 128 else "\\u%04x" % ord(c) for c in text)
    return text.encode("ascii")


def main():
    total = 0
    count = 0
    added = set()
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for name in HOOK_FILES:
            p = os.path.join(HOOKS, name)
            data = io.open(p, "rb").read()
            zi = GBKZipInfo(name)
            zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, data)
            total += len(data)
            count += 1
            if name == "pksa_extguard.rb":
                pass

        for root, dirs, files in os.walk(SRC):
            rel_root = os.path.relpath(root, SRC)
            if rel_root == ".":
                dirs[:] = [d for d in dirs if d not in SKIP_TOP]
            for f in files:
                full = os.path.join(root, f)
                rel = os.path.relpath(full, SRC).replace("\\", "/")
                if rel_root == "." and f in SKIP_FILES:
                    continue
                if rel_root == "." and f.lower().endswith(".dll"):
                    continue
                if not os.path.isfile(full):
                    continue
                data = io.open(full, "rb").read()
                if rel == "mkxp.json":
                    data = patch_mkxp_json(data)
                zi = GBKZipInfo(rel)
                zi.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(zi, data)
                added.add(rel.lower())
                total += len(data)
                count += 1
                if count % 5000 == 0:
                    print("  %d files, %.0f MB" % (count, total / 1e6), flush=True)
        # 3) missing Graphics fallbacks (RTP-era tilesets/autotiles/charsets)
        if os.path.isdir(FALLBACK):
            fcount = 0
            for root, dirs, files in os.walk(FALLBACK):
                for f in files:
                    full = os.path.join(root, f)
                    rel = os.path.relpath(full, FALLBACK).replace("\\", "/")
                    if rel.lower() in added:
                        continue
                    data = io.open(full, "rb").read()
                    zi = GBKZipInfo(rel)
                    zi.compress_type = zipfile.ZIP_DEFLATED
                    z.writestr(zi, data)
                    added.add(rel.lower())
                    total += len(data)
                    count += 1
                    fcount += 1
            print("  + %d fallback graphics" % fcount, flush=True)

    print("done: %d files, %.1f MB raw -> %s (%.1f MB)" % (
        count, total / 1e6, OUT, os.path.getsize(OUT) / 1e6))


if __name__ == "__main__":
    main()