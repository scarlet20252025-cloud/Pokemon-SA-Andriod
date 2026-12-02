import zipfile

z = zipfile.ZipFile(r"E:\Games\Pokemon-SA-Andriod\work\game-plain.zip")
for name in ("Data/Map002.rxdata", "Data/Map003.rxdata"):
    b = z.read(name)
    i = b.find(b"Table")
    print(name, "len", len(b), "Table@", i)
    print("   hex", b[i:i + 40].hex())
    j = b.find(b"\x02\x1c\x07")
    print("   hdr@", j, "hex", b[j:j + 24].hex() if j >= 0 else None)
    print("   data key@", b.find(b"@data"))