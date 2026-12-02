"""Resolve tileset name for a given tileset id WITHOUT full Marshal.

Inline strings appear in file order. A tileset's @tileset_name value is one of
them and it matches an existing Graphics/Tilesets/<name> file. Collect those
matches in order; the k-th match (1-based, after the leading sentinel) is
tileset id k.
"""
import re, sys, zipfile

Z = zipfile.ZipFile(r"E:\Games\Pokemon-SA-Andriod\work\game-plain.zip")
b = Z.read("Data/Tilesets.rxdata")

files = {}
for n in Z.namelist():
    if n.lower().startswith("graphics/tilesets/"):
        base = n.split("/")[-1]
        files.setdefault(base.lower(), n)
        stem = base.rsplit(".", 1)[0].lower()
        files.setdefault(stem, n)
print("tileset files:", len(files))

strs = []
for m in re.finditer(rb"[\x20-\x7e\x80-\xff]{2,80}", b):
    raw = m.group()
    try:
        s = raw.decode("utf-8")
    except Exception:
        continue
    strs.append((m.start(), s))
print("inline strings:", len(strs))
print("first 12:", [s for _, s in strs[:12]])

matches = [(off, s, files[s.strip().lower()]) for off, s in strs
           if s.strip().lower() in files]
print("tileset-name matches:", len(matches))
for k in (0, 1, 2, 99, 100):
    if k < len(matches):
        print(f"  #{k+1}: id? name={matches[k][1]!r} -> {matches[k][2]}")