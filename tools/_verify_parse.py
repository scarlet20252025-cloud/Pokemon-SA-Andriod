import struct, zipfile

PLAIN = r"E:\Games\Pokemon-SA-Andriod\work\game-plain.zip"


def parse_table(buf):
    # user-marshalled Table: 'u' ':' len(10) 'Table' 02 1c 07 <dims...>
    i = buf.find(b"u:\nTable")
    if i < 0:
        return None
    p = i + 8
    if buf[p:p + 3] != b"\x02\x1c\x07":
        return None
    p += 3
    ndims, w, h, d = struct.unpack_from("<4i", buf, p)
    p += 16
    nbytes = struct.unpack_from("<i", buf, p)[0]
    p += 4
    if ndims not in (2, 3) or w <= 0 or h <= 0 or d <= 0:
        return None
    if w * h * d != nbytes or p + nbytes * 2 > len(buf):
        return None
    return w, h, d, p, nbytes * 2


z = zipfile.ZipFile(PLAIN)
ok = tot = 0
bad = []
dims = []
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
print("sample dims:", dims[:5])
print("bad:", bad[:5], "..." if len(bad) > 5 else "")