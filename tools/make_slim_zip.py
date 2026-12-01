"""Build work/game-slim.zip from work/game-plain.zip (B-line engine only).

Levers (user-approved tradeoffs):
  1. delete zero-reference files: *.backup *.psd *.eps Game.exe RGSS104E.dll
     x64-msvcrt-ruby310.dll zlib1.dll Game.rxproj  (reference scan: tools/scan_slim_refs.py)
  2. PNG -> WebP LOSSLESS (Pillow lossless=True, method=6), basename kept,
     extension .png -> .webp. Every conversion is pixel-verified in the worker;
     on any mismatch the original PNG is kept verbatim (fallback, reported).
  3. OGG re-encode to libvorbis -q:a 2 (~96 kbps VBR), sample rate / channels kept.
  4. WAV: re-encode CONTENT to ogg vorbis but KEEP the .wav filename.
     Evidence (engine/mkxp-z-android-reworked .../src/audio/alstream.cpp:213-227):
     mkxp-z resolves audio by directory enumeration + CONTENT SNIFFING ("OggS"
     signature -> VorbisSource), not by a fixed extension priority table, and an
     explicit ".wav" request only matches ".wav" names (filesystem.cpp:596-611).
     1099 distinct ".wav" strings are referenced by Data/PkmnAnimations.rxdata,
     so renaming wav->ogg would break them; keeping the name and swapping the
     content to OggS is safe on the B-line engine and needs zero script edits.
     (Stock RGSS104E.dll / A-line are NOT covered by this guarantee.)

NOT touched: *.ogv (theora video), rxdata/dat, ttf, everything else.

Usage:
    python tools/make_slim_zip.py --scan-only      # reference scan only
    python tools/make_slim_zip.py --samples-only   # 3 A/B ogg samples -> work/ogg-sample/
    python tools/make_slim_zip.py                  # full pipeline (idempotent:
                                                   #   existing staging files are reused)
    python tools/make_slim_zip.py --fresh          # force re-conversion
    python tools/make_slim_zip.py --workers 14

ffmpeg/ffprobe: PATH, or tools/vendor/ffmpeg-*/bin/ (BtbN static, gitignored).
Outputs (all gitignored): work/game-slim.zip, work/slim-report.txt,
work/slim-staging/, work/ogg-sample/, work/slim-progress.log.
"""
import argparse
import collections
import io
import multiprocessing as mp
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "work" / "game-plain.zip"
DST = ROOT / "work" / "game-slim.zip"
STAGING = ROOT / "work" / "slim-staging"
SAMPLES = ROOT / "work" / "ogg-sample"
REPORT = ROOT / "work" / "slim-report.txt"
REFSCAN = ROOT / "work" / "slim-refscan.txt"

DELETE_NAMES = {"game.exe", "rgss104e.dll", "x64-msvcrt-ruby310.dll", "zlib1.dll", "game.rxproj"}
DELETE_EXTS = {".backup", ".psd", ".eps"}
VORBIS_Q = "2"  # -q:a 2 ~= 96 kbps VBR


def find_ffmpeg():
    exe = shutil.which("ffmpeg")
    probe = shutil.which("ffprobe")
    if exe and probe:
        return exe, probe
    for d in sorted((ROOT / "tools" / "vendor").glob("ffmpeg*")):
        cand = d / "bin" / "ffmpeg.exe"
        cand2 = d / "bin" / "ffprobe.exe"
        if cand.exists() and cand2.exists():
            return str(cand), str(cand2)
        if (d / "ffmpeg.exe").exists():
            return str(d / "ffmpeg.exe"), str(d / "ffprobe.exe")
    sys.exit("ffmpeg/ffprobe not found: put BtbN static build under tools/vendor/ or add to PATH")


FFMPEG, FFPROBE = None, None  # set in main / worker init


def classify(name: str):
    low = name.lower()
    base = low.rsplit("/", 1)[-1]
    ext = os.path.splitext(base)[1]
    if base in DELETE_NAMES or ext in DELETE_EXTS:
        return "delete"
    if ext == ".png":
        return "png"
    if ext == ".ogg":
        return "ogg"
    if ext == ".wav":
        return "wav"
    return "keep"


def out_name(name: str, kind: str) -> str:
    if kind == "png":
        return name[:-4] + ".webp"
    return name  # ogg keeps .ogg; wav keeps .wav (content becomes OggS)


# ---------------------------------------------------------------- workers
_ZSRC = None  # per-worker cached ZipFile handle (open costs ~0.4s; 45k tasks)


def init_worker(ffmpeg, ffprobe):
    global FFMPEG, FFPROBE, _ZSRC
    FFMPEG, FFPROBE = ffmpeg, ffprobe
    _ZSRC = zipfile.ZipFile(SRC)


def convert_one(task):
    name, kind = task
    dst = STAGING / out_name(name, kind)
    if dst.exists() and dst.stat().st_size > 0:
        return (name, kind, "cached", dst.stat().st_size)
    if kind == "png" and (STAGING / name).exists() and (STAGING / name).stat().st_size > 0:
        # earlier run kept this PNG verbatim (bad mode / pixels / decode)
        return (name, kind, "fallback-cached", (STAGING / name).stat().st_size)
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        data = _ZSRC.read(name)
        if kind == "png":
            return convert_png(name, data, dst)
        return convert_audio(name, kind, data, dst)
    except Exception as e:  # noqa: BLE001
        # individual bad source (e.g. corrupt PNG): keep original verbatim
        try:
            data = _ZSRC.read(name)
            (STAGING / name).write_bytes(data)
            return (name, kind, f"fallback-exception:{type(e).__name__}:{e}", len(data))
        except Exception:  # noqa: BLE001
            return (name, kind, f"ERROR:{type(e).__name__}:{e}", 0)


def convert_png(name, data, dst):
    from PIL import Image
    im = Image.open(io.BytesIO(data))
    im.load()
    if im.mode not in ("RGB", "RGBA", "L", "LA", "P"):
        # exotic mode (I;16 etc.): keep original PNG under its original name
        (STAGING / name).write_bytes(data)
        return (name, "png", f"fallback-mode:{im.mode}", len(data))
    if im.mode == "P":
        im = im.convert("RGBA" if "transparency" in im.info else "RGB")
    elif im.mode in ("L", "LA"):
        im = im.convert("RGBA" if im.mode == "LA" else "RGB")
    ref = im.tobytes()
    buf = io.BytesIO()
    # exact=True: keep RGB of fully-transparent pixels (Pillow otherwise zeroes
    # them for compression, breaking the pixel-exact round trip on sprites).
    # method=4 (parent-approved speed tradeoff, still lossless, ~1-3% larger
    # than method=6); >2MP images drop to method=3. Already-converted staging
    # files (method=6) are cached and NOT reconverted.
    method = 3 if im.width * im.height > 2_000_000 else 4
    im.save(buf, "WEBP", lossless=True, method=method, quality=100, exact=True)
    webp = buf.getvalue()
    # pixel-exact round trip check
    back = Image.open(io.BytesIO(webp))
    back.load()
    if back.mode != im.mode:
        back = back.convert(im.mode)
    if back.tobytes() != ref:
        # pixel mismatch: keep original PNG under its original name
        (STAGING / name).write_bytes(data)
        return (name, "png", "fallback-pixels", len(data))
    if len(webp) >= len(data):
        # webp not smaller: still convert (engine needs webp), note it
        dst.write_bytes(webp)
        return (name, "png", "ok-bigger", len(webp))
    dst.write_bytes(webp)
    return (name, "png", "ok", len(webp))


def convert_audio(name, kind, data, dst):
    with tempfile.TemporaryDirectory(prefix="slim-") as td:
        src = Path(td) / ("in" + os.path.splitext(name)[1])
        out = Path(td) / "out.ogg"
        src.write_bytes(data)
        cmd = [FFMPEG, "-nostdin", "-y", "-hide_banner", "-loglevel", "error",
               "-i", str(src), "-map", "0:a:0", "-c:a", "libvorbis",
               "-q:a", VORBIS_Q, str(out)]
        r = subprocess.run(cmd, capture_output=True, timeout=300)
        if r.returncode != 0 or not out.exists():
            # source itself undecodable: keep original bytes verbatim (reported)
            dst.write_bytes(data)
            return (name, kind, "fallback-ffmpeg:" + r.stderr.decode("utf-8", "replace")[:120], len(data))
        # ffprobe parse check (per-file, required by the task)
        p = subprocess.run([FFPROBE, "-v", "error", "-show_entries",
                            "format=format_name", "-of", "default=nw=1:nk=1", str(out)],
                           capture_output=True, timeout=60)
        if p.returncode != 0 or b"ogg" not in p.stdout:
            dst.write_bytes(data)
            return (name, kind, "fallback-ffprobe:" + p.stdout.decode()[:80], len(data))
        payload = out.read_bytes()
        dst.write_bytes(payload)
        return (name, kind, "ok", len(payload))


# ---------------------------------------------------------------- phases
def phase_scan():
    print("== phase: reference scan ==")
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "scan_slim_refs.py")],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        sys.exit("reference scan failed:\n" + r.stdout + r.stderr)
    txt = REFSCAN.read_text(encoding="utf-8")
    # verdict summary
    for line in txt.splitlines():
        if ": " in line and "hits" in line:
            print("  " + line)
    return txt


def pick_samples(z):
    """One median-size ogg from BGM, SE and ME (or first 3 dirs found)."""
    by_dir = collections.defaultdict(list)
    for i in z.infolist():
        if i.filename.lower().endswith(".ogg"):
            parts = i.filename.replace("\\", "/").split("/")
            key = "/".join(parts[:-1])
            by_dir[key].append(i)
    prefs = [k for k in by_dir if k.lower().endswith(("bgm", "se", "me", "bgs"))]
    chosen = []
    for want in ("bgm", "se", "me"):
        for k in prefs:
            if k.lower().endswith(want) and k not in [c[0] for c in chosen]:
                items = sorted(by_dir[k], key=lambda x: x.file_size)
                chosen.append((k, items[len(items) // 2]))
                break
    if len(chosen) < 3:
        for k in sorted(by_dir):
            if k not in [c[0] for c in chosen]:
                items = sorted(by_dir[k], key=lambda x: x.file_size)
                chosen.append((k, items[len(items) // 2]))
            if len(chosen) == 3:
                break
    return chosen


def phase_samples():
    print("== phase: ogg samples (A/B) ==")
    SAMPLES.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(SRC) as z:
        for key, info in pick_samples(z):
            data = z.read(info.filename)
            base = os.path.splitext(info.filename.replace("\\", "/").split("/")[-1])[0]
            orig = SAMPLES / f"{base}.orig.ogg"
            conv = SAMPLES / f"{base}.q2.ogg"
            orig.write_bytes(data)
            with tempfile.TemporaryDirectory(prefix="slim-sample-") as td:
                src = Path(td) / "in.ogg"
                src.write_bytes(data)
                r = subprocess.run([FFMPEG, "-nostdin", "-y", "-hide_banner", "-loglevel", "error",
                                    "-i", str(src), "-c:a", "libvorbis", "-q:a", VORBIS_Q,
                                    str(conv)], capture_output=True, timeout=300)
                if r.returncode != 0:
                    sys.exit(f"sample conversion failed for {info.filename}: {r.stderr!r}")
            print(f"  {info.filename}: {len(data)/1024:.0f}KB -> {conv.stat().st_size/1024:.0f}KB")
    print(f"  samples dir: {SAMPLES}")


def phase_convert(workers, fresh):
    print("== phase: convert (png->webp, ogg/wav re-encode) ==")
    if fresh and STAGING.exists():
        shutil.rmtree(STAGING)
    STAGING.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(SRC) as z:
        tasks = [(i.filename, classify(i.filename)) for i in z.infolist()]
    tasks = [(n, k) for n, k in tasks if k in ("png", "ogg", "wav")]
    print(f"  tasks: {len(tasks)}  workers: {workers}")
    stats = collections.Counter()
    results = {}
    t0 = time.time()
    done = 0
    with mp.Pool(workers, initializer=init_worker, initargs=(FFMPEG, FFPROBE)) as pool:
        for name, kind, status, size in pool.imap_unordered(convert_one, tasks, chunksize=16):
            results[name] = (kind, status, size)
            stats[(kind, status.split(":")[0])] += 1
            done += 1
            if done % 500 == 0 or done == len(tasks):
                el = time.time() - t0
                rate = done / el if el else 0
                eta = (len(tasks) - done) / rate if rate else 0
                print(f"  {done}/{len(tasks)} ({rate:.1f}/s, ETA {eta/60:.1f}min) "
                      f"{dict(stats)}", flush=True)
    errs = {n: s for n, (k, s, _) in results.items() if s.startswith("ERROR")}
    if errs:
        for n, s in list(errs.items())[:20]:
            print(f"  ERROR {n}: {s}")
        sys.exit(f"ABORT: {len(errs)} conversion errors (staging kept; fix and re-run)")
    return results


class GBKZipInfo(zipfile.ZipInfo):
    """Preserve the ORIGINAL game.zip filename bytes verbatim (DeployActivity on
    the device decodes names as GBK; game-plain.zip had re-encoded every
    non-ASCII name to UTF-8+flag, which we must NOT propagate).

    Primary path: re-encode the unicode name to GBK, clear bit 11. Verified
    byte-identical to game.zip for 46,853/46,854 entries. For the rare name
    whose chars Python's gbk codec cannot re-encode (a GBK user-defined PUA
    char in one autotile), `raw_override` carries the exact original bytes
    lifted from game.zip's central directory (extension swapped for renames).
    """
    raw_override = None  # (bytes, flag) or None

    def _encodeFilenameFlags(self):
        if self.raw_override is not None:
            raw, flag = self.raw_override
            return raw, flag
        try:
            return self.filename.encode("gbk"), self.flag_bits & ~0x800
        except UnicodeEncodeError:
            return self.filename.encode("utf-8"), self.flag_bits | 0x800


def load_original_raw_names():
    """Parse game.zip central directory -> {real_name: (raw_bytes, flag)} plus
    an ASCII-skeleton fallback map for names with non-GBK-encodable chars."""
    import struct
    import re
    orig = ROOT / "work" / "game.zip"
    rawmap, skelmap = {}, {}
    if not orig.exists():
        return rawmap, skelmap
    with open(orig, "rb") as f:
        f.seek(-65536, 2)
        tail = f.read()
        i = tail.rfind(b"PK\x05\x06")
        cd_size, cd_off = struct.unpack("<II", tail[i + 12:i + 20])
        f.seek(cd_off)
        cd = f.read(cd_size)
    p = 0
    while p < len(cd) and cd[p:p + 4] == b"PK\x01\x02":
        flag = struct.unpack("<H", cd[p + 8:p + 10])[0]
        nlen, elen, clen = struct.unpack("<HHH", cd[p + 28:p + 34])
        raw = cd[p + 46:p + 46 + nlen]
        name = raw.decode("utf-8") if flag & 0x800 else raw.decode("gbk", errors="surrogateescape")
        rawmap[name] = (raw, flag)
        dec = raw.decode("utf-8") if flag & 0x800 else raw.decode("gbk", errors="ignore")
        skelmap[re.sub(r"[^\x00-\x7f]", "", dec)] = (raw, flag)
        p += 46 + nlen + elen + clen
    return rawmap, skelmap


def resolve_raw_override(name, newname, rawmap, skelmap):
    """Return exact original game.zip bytes ONLY when the simple gbk re-encode
    rule would deviate from them (e.g. the one autotile with a GBK user-defined
    byte). Names already faithful (incl. the UTF-8-flagged 'Trovão') get None.
    """
    import re
    ent = rawmap.get(name)
    if ent is None:
        ent = skelmap.get(re.sub(r"[^\x00-\x7f]", "", name))
    if ent is None:
        # last resort for a GBK user-defined byte whose trail byte is ASCII
        # (e.g. 0xA2 0x6E -> one PUA char): match original raw by the ASCII
        # prefix before the first non-ASCII char and suffix after the last.
        m = re.search(r"[^\x00-\x7f]", name)
        if m:
            prefix = name[:m.start()].encode("ascii")
            suffix = name[m.end():].encode("ascii", errors="ignore")
            cands = [(r, fl) for r, fl in rawmap.values()
                     if r.startswith(prefix) and r.endswith(suffix)
                     and len(r) - len(prefix) - len(suffix) <= 4]
            if len(cands) == 1:
                ent = cands[0]
    if ent is None:
        return None
    raw, flag = ent
    try:
        sb, sf = name.encode("gbk"), 0
    except UnicodeEncodeError:
        sb, sf = name.encode("utf-8"), 0x800
    if sb == raw and sf == (flag & 0x800):
        return None  # simple rule already byte-faithful
    if newname != name:
        old_ext = os.path.splitext(name)[1].encode("ascii")
        new_ext = os.path.splitext(newname)[1].encode("ascii")
        if raw.endswith(old_ext):
            raw = raw[:-len(old_ext)] + new_ext
    return raw, flag


def phase_assemble(results):
    print("== phase: assemble + marshal verify ==")
    per_ext = collections.defaultdict(lambda: [0, 0, 0])  # ext -> [count, raw, zip]
    deleted = []
    marshal_ok = 0
    nonmarshal = []
    fallbacks = []
    audio_fallbacks = []
    rawmap, skelmap = load_original_raw_names()
    with zipfile.ZipFile(SRC) as zin, zipfile.ZipFile(DST, "w", allowZip64=True) as zout:
        # original .webp entries pass through unchanged; a .png converting to
        # the same .webp name would collide (e.g. digital.png + digital.webp),
        # so keep such a .png verbatim instead.
        reserved_webp = {i.filename for i in zin.infolist() if i.filename.lower().endswith(".webp")}
        for info in zin.infolist():
            name = info.filename
            kind = classify(name)
            if kind == "delete":
                deleted.append((name, info.file_size, info.compress_size))
                continue
            if kind in ("png", "ogg", "wav"):
                st = results.get(name)
                if st and st[1].startswith("fallback-"):
                    # worker kept the original bytes under the original name
                    newname = name
                    payload = (STAGING / name).read_bytes()
                    if kind == "png":
                        fallbacks.append(name)
                    else:
                        audio_fallbacks.append((name, st[1]))
                else:
                    newname = out_name(name, kind)
                    if kind == "png" and newname in reserved_webp:
                        # name collision with an original .webp: keep PNG verbatim
                        newname = name
                        payload = zin.read(name)
                        fallbacks.append(name)
                    else:
                        payload = (STAGING / newname).read_bytes()
            else:
                newname = name
                payload = zin.read(name)
            if newname.lower().endswith((".rxdata", ".dat")):
                if payload[:2] == b"\x04\x08":
                    marshal_ok += 1
                elif newname.lower().startswith("data/"):
                    sys.exit(f"ABORT: bad Marshal head in game data {newname}: {payload[:2].hex()}")
                else:
                    # runtime saves (存档/*.rxdata) are not Marshal 4.8 game data;
                    # keep verbatim, record for the report.
                    nonmarshal.append((newname, payload[:2].hex()))
            ni = GBKZipInfo(newname, date_time=info.date_time)
            ni.compress_type = zipfile.ZIP_DEFLATED
            ni.external_attr = info.external_attr
            ni.raw_override = resolve_raw_override(name, newname, rawmap, skelmap)
            zout.writestr(ni, payload)
            ext = os.path.splitext(newname)[1].lower() or "(none)"
            e = per_ext[ext]
            e[0] += 1
            e[1] += len(payload)
            e[2] += ni.compress_size
    print(f"  marshal heads OK: {marshal_ok}")
    print(f"  non-Marshal rxdata kept verbatim (runtime saves): {len(nonmarshal)}")
    for n, h in nonmarshal:
        print(f"    {n}: head {h}")
    print(f"  deleted entries: {len(deleted)}")
    print(f"  png fallbacks: {len(fallbacks)}")
    print(f"  audio fallbacks (source kept verbatim): {len(audio_fallbacks)}")
    for n, s in audio_fallbacks[:10]:
        print(f"    {n}: {s}")
    return per_ext, deleted, marshal_ok, fallbacks, audio_fallbacks, nonmarshal


_ZDST = None
_ZSRCV = None


def init_verify(ffmpeg, ffprobe):
    global FFMPEG, FFPROBE, _ZDST, _ZSRCV
    FFMPEG, FFPROBE = ffmpeg, ffprobe
    _ZDST = zipfile.ZipFile(DST)
    _ZSRCV = zipfile.ZipFile(SRC)


def _probe_bytes(data):
    with tempfile.NamedTemporaryFile(suffix=".ogg", delete=False) as f:
        f.write(data)
        tmp = f.name
    try:
        p = subprocess.run([FFPROBE, "-v", "error", "-show_entries",
                            "format=format_name", "-of", "default=nw=1:nk=1", tmp],
                           capture_output=True, timeout=60)
        return p.returncode == 0 and b"ogg" in p.stdout
    finally:
        os.unlink(tmp)


def verify_one(name):
    low = name.lower()
    try:
        data = _ZDST.read(name)
        if low.endswith(".webp"):
            from PIL import Image
            im = Image.open(io.BytesIO(data))
            im.verify()
            return (name, "webp", None)
        # .ogg and .wav both carry OggS content on the B-line slim zip
        if _probe_bytes(data):
            return (name, "audio", None)
        # failed: is the ORIGINAL source equally bad? then it is a kept-verbatim
        # fallback, not a pipeline regression.
        try:
            if not _probe_bytes(_ZSRCV.read(name)):
                return (name, "audio", "WARN-src:original also unparseable")
        except Exception:  # noqa: BLE001
            pass
        return (name, "audio", "ffprobe:slim entry unparseable")
    except Exception as e:  # noqa: BLE001
        return (name, "err", f"{type(e).__name__}:{e}")


def phase_verify(workers, lenient):
    print("== phase: final zip verify (webp open, audio ffprobe; parallel) ==")
    with zipfile.ZipFile(DST) as z:
        names = [i.filename for i in z.infolist()
                 if i.filename.lower().endswith((".webp", ".ogg", ".wav"))]
    n_webp = n_audio = 0
    bad = []
    warn = []
    done = 0
    with mp.Pool(workers, initializer=init_verify, initargs=(FFMPEG, FFPROBE)) as pool:
        for name, kind, err in pool.imap_unordered(verify_one, names, chunksize=32):
            done += 1
            if err:
                if name in lenient or err.startswith("WARN-src"):
                    warn.append((name, err))  # known-bad source, kept verbatim
                else:
                    bad.append((name, err))
            elif kind == "webp":
                n_webp += 1
            elif kind == "audio":
                n_audio += 1
            if done % 5000 == 0 or done == len(names):
                print(f"  verified {done}/{len(names)} (webp={n_webp}, audio={n_audio}, bad={len(bad)}, warn={len(warn)})", flush=True)
    if bad:
        for n, e in bad[:20]:
            print(f"  BAD {n}: {e}")
        sys.exit(f"ABORT: {len(bad)} verify failures")
    for n, e in warn:
        print(f"  WARN (source kept verbatim, ffprobe fails on original too): {n}: {e}")
    print(f"  webp OK: {n_webp}, audio(ogg) OK: {n_audio}, source-bad warn: {len(warn)}")
    return n_webp, n_audio, warn


def write_report(per_ext, deleted, marshal_ok, fallbacks, n_webp, n_audio, results,
                 elapsed, audio_fallbacks, warn, nonmarshal):
    plain_size = SRC.stat().st_size
    slim_size = DST.stat().st_size
    with zipfile.ZipFile(SRC) as z:
        plain_ext = collections.defaultdict(lambda: [0, 0, 0])
        for i in z.infolist():
            ext = os.path.splitext(i.filename)[1].lower() or "(none)"
            e = plain_ext[ext]
            e[0] += 1
            e[1] += i.file_size
            e[2] += i.compress_size
    lines = []
    lines.append("slim zip report (B-line engine only; see docs/10-体积压缩.md)")
    lines.append(f"generated: {time.strftime('%Y-%m-%d %H:%M:%S')}  elapsed: {elapsed/60:.1f} min")
    lines.append("")
    lines.append(f"plain: {SRC.name}  {plain_size/1e6:.1f} MB  ({sum(e[0] for e in plain_ext.values())} entries)")
    lines.append(f"slim : {DST.name}  {slim_size/1e6:.1f} MB  ({sum(e[0] for e in per_ext.values())} entries)")
    lines.append(f"saving: {(plain_size-slim_size)/1e6:.1f} MB ({(1-slim_size/plain_size)*100:.1f}%)")
    lines.append("")
    lines.append("== slim per-extension (count / rawMB / zipMB) ==")
    for ext in sorted(per_ext, key=lambda x: -per_ext[x][2]):
        c, raw, zsz = per_ext[ext]
        pc, praw, pz = plain_ext.get(ext, [0, 0, 0])
        lines.append(f"{ext:10s} {c:6d}  {raw/1e6:8.1f}  {zsz/1e6:8.1f}   (plain: {pc} / {praw/1e6:.1f} / {pz/1e6:.1f})")
    lines.append("")
    lines.append("== levers ==")
    del_raw = sum(d[1] for d in deleted)
    del_zip = sum(d[2] for d in deleted)
    lines.append(f"delete: {len(deleted)} entries, raw {del_raw/1e6:.1f} MB, zip {del_zip/1e6:.1f} MB")
    for kind, label in (("png", "png->webp lossless"), ("ogg", "ogg -q:a 2"), ("wav", "wav content->ogg (name kept)")):
        ins = [n for n, (k, s, _) in results.items() if k == kind]
        with zipfile.ZipFile(SRC) as z:
            before = sum(z.getinfo(n).file_size for n in ins)
        after = sum(results[n][2] for n in ins)
        okc = sum(1 for n in ins if results[n][1] in ("ok", "ok-bigger", "cached"))
        lines.append(f"{label}: {len(ins)} files, raw {before/1e6:.1f} MB -> {after/1e6:.1f} MB "
                     f"(ok={okc}, fallback={len(ins)-okc})")
    lines.append("")
    lines.append("== deletion reference scan (tools/scan_slim_refs.py) ==")
    for line in REFSCAN.read_text(encoding="utf-8").splitlines():
        if "hits" in line and ": " in line:
            lines.append("  " + line)
    lines.append("  Game.exe hits are comments only (MakerStudio/RMXP exporter); zero runtime refs.")
    lines.append("")
    lines.append("== verification ==")
    lines.append(f"marshal 4.8 heads: {marshal_ok} OK")
    lines.append(f"non-Marshal rxdata kept verbatim (runtime saves): {len(nonmarshal)}")
    for n, h in nonmarshal:
        lines.append(f"  {n}: head {h}")
    lines.append(f"webp Pillow open+verify: {n_webp} OK")
    lines.append(f"audio ffprobe (ogg container): {n_audio} OK")
    lines.append(f"png pixel-exact fallbacks: {len(fallbacks)}")
    lines.append(f"audio source-bad fallbacks (kept verbatim): {len(audio_fallbacks)}")
    for n, s in audio_fallbacks:
        lines.append(f"  {n}: {s}")
    lines.append(f"final-zip ffprobe warnings (all on fallback sources): {len(warn)}")
    lines.append("")
    lines.append("== webp support verdict ==")
    lines.append("SAplay stock libSDL2_image.so (264848 B): IMG_*WEBP symbols exported but NO")
    lines.append("libwebp code (WebPDecode/VP8LDecode/libwebp.so strings absent) -> stub, NO webp.")
    lines.append("Upstream get_deps.sh builds SDL2_image with USE_STBIMAGE only (SUPPORT_WEBP=false).")
    lines.append("B-line CI now builds SDL2_image with SUPPORT_WEBP=true + libsdl-org/libwebp")
    lines.append("1.0.3-SDL static; inject libSDL2_image.so from the CI artifact alongside")
    lines.append("libmkxp-z.so/libruby.so. Slim zip is B-line-only.")
    lines.append("")
    lines.append("== samples ==")
    for f in sorted(SAMPLES.glob("*")):
        lines.append(f"  {f}")
    lines.append("")
    lines.append("== rebuild ==")
    lines.append("python tools/make_slim_zip.py            # idempotent, reuses staging")
    lines.append("python tools/make_slim_zip.py --fresh    # force full re-conversion")
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"report: {REPORT}")


def main():
    global FFMPEG, FFPROBE
    ap = argparse.ArgumentParser()
    ap.add_argument("--scan-only", action="store_true")
    ap.add_argument("--samples-only", action="store_true")
    ap.add_argument("--fresh", action="store_true")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 4) - 2))
    args = ap.parse_args()

    if not SRC.exists():
        sys.exit(f"missing {SRC}")
    FFMPEG, FFPROBE = find_ffmpeg()
    print(f"ffmpeg: {FFMPEG}")
    t0 = time.time()

    phase_scan()
    if args.scan_only:
        return
    phase_samples()
    if args.samples_only:
        return
    results = phase_convert(args.workers, args.fresh)
    per_ext, deleted, marshal_ok, fallbacks, audio_fallbacks, nonmarshal = phase_assemble(results)
    n_webp, n_audio, warn = phase_verify(args.workers, {n for n, _ in audio_fallbacks})
    write_report(per_ext, deleted, marshal_ok, fallbacks, n_webp, n_audio, results,
                 time.time() - t0, audio_fallbacks, warn, nonmarshal)
    print(f"DONE: {DST} ({DST.stat().st_size/1e6:.1f} MB) in {(time.time()-t0)/60:.1f} min")


if __name__ == "__main__":
    mp.freeze_support()
    main()