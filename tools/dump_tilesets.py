"""List tileset names / autotile names from Data/Tilesets.rxdata."""
import re, sys, zipfile

z = zipfile.ZipFile(r"E:\Games\Pokemon-SA-Andriod\work\game-plain.zip")
buf = z.read("Data/Tilesets.rxdata")
# Ruby Marshal strings appear as UTF-8 / ASCII runs
strs = []
for m in re.finditer(rb"[\x20-\x7e\xc2-\xf4][\x20-\x7e\x80-\xbf]{1,40}", buf):
    try:
        t = m.group().decode("utf-8")
    except Exception:
        continue
    strs.append(t)

keys = ("water", "sea", "grass", "bridge", "wood", "pier", "dock", "sand",
        "水", "草", "桥", "木", "沙", "海")
seen = []
for s in strs:
    low = s.lower()
    if any(k in low or k in s for k in keys):
        if s not in seen:
            seen.append(s)
print("interesting names:", len(seen))
for s in seen[:60]:
    print("  ", s)

print("\nfirst 40 strings after 'Tilesets':")
i = buf.find(b"Tilesets")
print(i)