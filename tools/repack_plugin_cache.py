"""Rebuild Data/PluginScripts.rxdata from the current Plugins/**/*.rb sources.

Essentials release builds load plugin scripts from the compiled
Data/PluginScripts.rxdata (PluginManager.runPlugins) - the .rb files under
Plugins/ are only read when compiling in debug mode. Our translations live in
the .rb files, so this cache must be regenerated or the edits stay invisible.

Structure: [[name, meta_hash, [[file, zlib_deflated_source], ...]], ...]
"""
import io
import os
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import marshal_rx as M  # noqa: E402

GAME = r"E:/Games/RPG/心灵与身体/extracted/心灵与身体机翻"
PLUGINS = os.path.join(GAME, "Plugins")
CACHE = os.path.join(GAME, "Data", "PluginScripts.rxdata")
EXTRA_NAME = "PKSA Compat Defaults"
EXTRA_DIR = "ZZZ_PKSA_Compat"


def meta_names():
    """dir name -> plugin name from meta.txt (skip dirs without meta)."""
    out = {}
    for d in os.listdir(PLUGINS):
        md = os.path.join(PLUGINS, d, "meta.txt")
        if not os.path.isfile(md):
            continue
        name = None
        for line in io.open(md, encoding="utf-8-sig", errors="ignore"):
            if line.strip().lower().startswith("name"):
                name = line.split("=", 1)[1].strip()
                break
        if name:
            out[d] = name
    return out


def main():
    data = M.decode(CACHE)
    by_name = {v[0].decode("utf-8", "ignore").strip(): v for v in data}
    dirs = meta_names()
    name_to_dir = {v.strip(): k for k, v in dirs.items()}

    changed = 0
    missing = []
    for entry in data:
        name = entry[0].decode("utf-8", "ignore").strip()
        d = name_to_dir.get(name)
        if d is None:
            missing.append(name)
            continue
        folder = os.path.join(PLUGINS, d)
        for pair in entry[2]:
            fname = pair[0].decode("utf-8", "ignore") if isinstance(pair[0], bytes) else str(pair[0])
            path = os.path.join(folder, fname.replace("\\", "/"))
            if not os.path.isfile(path):
                print("  no source for", name, fname)
                continue
            src = open(path, "rb").read()
            new_deflated = zlib.compress(src, 9)
            old_src = zlib.decompress(pair[1]) if pair[1][:1] == b"\x78" else None
            if old_src == src:
                continue
            pair[1] = new_deflated
            changed += 1

    print("updated scripts:", changed, "plugins missing dir:", missing)

    # append the PKSA compat plugin (defines the Settings constants this
    # repack never sets) if not present
    if EXTRA_NAME not in by_name:
        extra_dir = os.path.join(PLUGINS, EXTRA_DIR)
        src_path = os.path.join(extra_dir, "pksa_settings_defaults.rb")
        if os.path.isfile(src_path):
            src = open(src_path, "rb").read()
            meta = {
                M.Sym(b"name"): EXTRA_NAME.encode("utf-8"),
                M.Sym(b"version"): b"1.0",
                M.Sym(b"essentials"): [b"21.1"],
            }
            data.append([
                EXTRA_NAME.encode("utf-8"),
                meta,
                [[b"pksa_settings_defaults.rb", zlib.compress(src, 9)]],
            ])
            print("added plugin", EXTRA_NAME)
        else:
            print("compat source missing:", src_path)

    n = M.encode(CACHE, data)
    print("wrote", CACHE, n, "bytes; plugins:", len(data))
    # verify it can be decoded again and the new source is inside
    again = M.decode(CACHE)
    ok = False
    for e in again:
        if e[0] == b"Modern Quest System + UI":
            for f, defl in e[2]:
                if f == b"004_Quest_Data.rb":
                    ok = b"\xe8\x85\x90\xe5\x8c\x96\xe4\xb8\x96\xe7\x95\x8c" in zlib.decompress(defl)
    print("verify quest data contains 腐化世界:", ok)
    return 0


if __name__ == "__main__":
    sys.exit(main())
