import struct, sys, zipfile

sys.path.insert(0, r"E:\Games\Pokemon-SA-Andriod\tools")
from _table import parse_table

PLAIN = r"E:\Games\Pokemon-SA-Andriod\work\game-plain.zip"
z = zipfile.ZipFile(PLAIN)
ok = tot = 0
dims = []
bad = []
for i in z.infolist():
    n = i.filename
    if not (n.startswith("Data/Map") and n.lower().endswith(".rxdata")):
        continue
    tot += 1
    t = parse_table(z.read(i))
    if t:
        ok += 1
        dims.append((n, t[0], t[1], t[2]))
    else:
        bad.append(n)
print("parsed", ok, "of", tot)
print("sample", dims[:6])
print("bad", len(bad), bad[:5])