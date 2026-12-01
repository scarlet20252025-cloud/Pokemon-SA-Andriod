"""Rewrite game zip with ALL POKE-PROTECT entries decrypted (personal use only).

v2 (2026-12-01): v1 only replaced Scripts/PluginScripts, but ppguard encrypts
275 more Data/*.rxdata/.dat (maps, actors, items...). SAplay's engine decrypts
any CR-header file at read time so v1 still ran on A-line; the upstream mkxp-z
(B-line) has no ppguard and died at StartGame load_data with
"incompatible marshal file format ... 67.82 given" ('C','R' = CRACKERS magic).
Now every CRACKERS-ASS-HOLE entry is decrypted offline with the same key.
Key/algorithm live in work/ppguard/decrypt.py (gitignored, never committed).
"""
import sys
import zipfile

sys.path.insert(0, r"E:\Games\Pokemon-SA-Andriod\work\ppguard")
import decrypt  # noqa: E402

SRC = r"E:\Games\Pokemon-SA-Andriod\work\game.zip"
DST = r"E:\Games\Pokemon-SA-Andriod\work\game-plain.zip"

KEY = decrypt.derive_key()
decrypted = []
bad = []
with zipfile.ZipFile(SRC) as zin, zipfile.ZipFile(DST, "w", allowZip64=True) as zout:
    for info in zin.infolist():
        data = zin.read(info.filename)
        if data[:17] == decrypt.MAGIC and data[17] == 2:
            plain = decrypt.chacha20_xor(data[26:], KEY, data[18:26])
            if plain[:2] != b"\x04\x08":
                bad.append((info.filename, plain[:2].hex()))
            ni = zipfile.ZipInfo(info.filename, date_time=info.date_time)
            ni.compress_type = zipfile.ZIP_DEFLATED
            ni.external_attr = info.external_attr
            zout.writestr(ni, plain)
            decrypted.append((info.filename, info.file_size, len(plain)))
        else:
            zout.writestr(info, data)
print("decrypted entries:", len(decrypted))
for n, a, b in decrypted[:6]:
    print("  ", n, a, "->", b)
print("bad marshal heads:", bad)
if bad:
    sys.exit("ABORT: decrypted content not Marshal 4.8")
print("done:", DST)