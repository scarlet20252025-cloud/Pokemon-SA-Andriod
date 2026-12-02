"""Build a CORRECT-name slim zip that KEEPS PNG (nowebp v2).

Root cause of v1: make_slim_zip writes names as GBK without the UTF-8 flag
(DeployActivity decodes GBK). v1 read those via zipfile (cp437 for no-flag)
-> mojibake -> failed to map back to plain PNG -> kept mojibake .webp.

v2 strategy: iterate game-plain.zip (correct unicode names). Skip the unused
deletion set; for .ogg/.wav take the already-re-encoded bytes from the slim
zip (matched by CORRECT name, decoding slim raw names as GBK/UTF-8); for
everything else (incl. all PNG) copy plain bytes verbatim. Write names as
GBK without flag when encodable, else UTF-8 with flag (DeployActivity
honors the flag), so on-device names match the Ruby requests.
"""
import os, re, struct, sys, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLAIN = os.path.join(ROOT, "work", "game-plain.zip")
SLIM = os.path.join(ROOT, "work", "game-slim.zip")
OUT = os.path.join(ROOT, "work", "game-slim-nowebp2.zip")

sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)

DELETE_EXT = (".backup", ".psd", ".eps")
DELETE_NAME = {"rgss104e.dll", "x64-msvcrt-ruby310.dll", "zlib1.dll",
               "game.rxproj", "game.exe"}


def raw_name_map(path):
    """central-dir raw bytes -> {correct_unicode_name: (raw, flag)}"""
    with open(path, "rb") as f:
        data = f.read()
    eocd = data.rfind(b"PK\x05\x06")
    cd_off = struct.unpack("<I", data[eocd + 16:eocd + 20])[0]
    cd_n = struct.unpack("<H", data[eocd + 10:eocd + 12])[0]
    p = cd_off
    out = {}
    for _ in range(cd_n):
        assert data[p:p + 4] == b"PK\x01\x02"
        flag = struct.unpack("<H", data[p + 8:p + 10])[0]
        nlen = struct.unpack("<H", data[p + 28:p + 30])[0]
        elen = struct.unpack("<H", data[p + 30:p + 32])[0]
        clen = struct.unpack("<H", data[p + 32:p + 34])[0]
        raw = data[p + 46:p + 46 + nlen]
        name = raw.decode("utf-8") if flag & 0x800 else raw.decode("gbk", errors="replace")
        out[name] = (raw, flag)
        p += 46 + nlen + elen + clen
    return out


class NameZipInfo(zipfile.ZipInfo):
    def _encodeFilenameFlags(self):
        try:
            return self.filename.encode("gbk"), self.flag_bits & ~0x800
        except UnicodeEncodeError:
            return self.filename.encode("utf-8"), self.flag_bits | 0x800


slim_raw = raw_name_map(SLIM)
zs = zipfile.ZipFile(SLIM)
# correct-name -> slim entry filename (as zipfile sees it) for byte lookup
slim_by_correct = {}
for i in zs.infolist():
    raw, flag = slim_raw.get(i.filename, (None, None))
    if raw is None:
        continue
    correct = raw.decode("utf-8") if flag & 0x800 else raw.decode("gbk", errors="replace")
    slim_by_correct[correct] = i.filename

zp = zipfile.ZipFile(PLAIN)
n_png = n_ogg = n_wav = n_del = n_other = 0
with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as zo:
    for i in zp.infolist():
        if i.is_dir():
            continue
        name = i.filename.replace("\\", "/")
        low = name.lower()
        base = low.rsplit("/", 1)[-1]
        if low.endswith(DELETE_EXT) or base in DELETE_NAME:
            n_del += 1
            continue
        ni = NameZipInfo(name, date_time=i.date_time)
        ni.compress_type = zipfile.ZIP_DEFLATED
        ni.external_attr = i.external_attr
        if low.endswith(".ogg") or low.endswith(".wav"):
            sname = slim_by_correct.get(name)
            if sname is not None:
                zo.writestr(ni, zs.read(sname))
                if low.endswith(".ogg"):
                    n_ogg += 1
                else:
                    n_wav += 1
                continue
        data = zp.read(i)
        zo.writestr(ni, data)
        if low.endswith(".png"):
            n_png += 1
        else:
            n_other += 1
print(f"png={n_png} ogg={n_ogg} wav={n_wav} other={n_other} deleted={n_del}")
print("out MB:", round(os.path.getsize(OUT) / 1e6, 1))