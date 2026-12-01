"""Rewrite game zip with ALL POKE-PROTECT entries decrypted (personal use only).

v2 (2026-12-01): v1 only replaced Scripts/PluginScripts, but ppguard encrypts
46,561 of 46,602 entries (scripts, all Data/*.rxdata/.dat, AND every ogg/png
asset). SAplay's engine decrypts any CR-header file at read time so v1 still
ran on A-line (with full runtime decrypt cost); the upstream mkxp-z (B-line)
has no ppguard and died at StartGame load_data with
"incompatible marshal file format ... 67.82 given" ('C','R' = CRACKERS magic).
Now every CRACKERS-ASS-HOLE entry is decrypted offline with the same key.
Key/algorithm live in work/ppguard/decrypt.py (gitignored, never committed).
"""
import struct
import sys
import zipfile

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, r"E:\Games\Pokemon-SA-Andriod\work\ppguard")
import decrypt  # noqa: E402

SRC = r"E:\Games\Pokemon-SA-Andriod\work\game.zip"
DST = r"E:\Games\Pokemon-SA-Andriod\work\game-plain.zip"

KEY = decrypt.derive_key()

# C-speed ChaCha20 (pure-python fallback is ~0.7us/B = hours for 300MB).
# cryptography nonce16 = counter(4 LE) || nonce12; our nonce12 = 00000000||nonce8, counter0=1.
try:
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms

    def fast_xor(data, nonce8):
        n16 = struct.pack("<I", 1) + b"\x00" * 4 + nonce8
        e = Cipher(algorithms.ChaCha20(KEY, n16), mode=None).encryptor()
        return e.update(data) + e.finalize()

    probe = bytes(range(256)) * 4
    assert fast_xor(probe, b"12345678") == decrypt.chacha20_xor(probe, KEY, b"12345678")
    print("chacha: cryptography C path, self-check OK")
except ImportError:
    def fast_xor(data, nonce8):
        return decrypt.chacha20_xor(data, KEY, nonce8)
    print("chacha: pure-python fallback (slow)")
decrypted = []
bad = []
with zipfile.ZipFile(SRC) as zin, zipfile.ZipFile(DST, "w", allowZip64=True) as zout:
    for info in zin.infolist():
        data = zin.read(info.filename)
        if data[:17] == decrypt.MAGIC and data[17] == 2:
            plain = fast_xor(data[26:], data[18:26])
            # ppguard encrypts EVERY asset type (46.5k entries: ogg/png/rxdata...).
            # Marshal 4.8 head only applies to RGSS data files.
            if info.filename.lower().endswith((".rxdata", ".dat")):
                if plain[:2] != b"\x04\x08":
                    bad.append((info.filename, plain[:2].hex()))
            elif plain[:17] == decrypt.MAGIC:
                bad.append((info.filename, "still-encrypted"))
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