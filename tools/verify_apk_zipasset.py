#!/usr/bin/env python3
"""Verify an APK carries a matching shell/engine pair for docs/12 fd mount.

Why: `build-standalone.ps1` emits an APK with the *decompiled* (old) native
libs; `inject-libs.ps1` then swaps in CI libs. It is easy to sign/install the
pre-injection APK by mistake. That APK has the new classes2.dex (new shell)
but an old libmkxp-z.so: the shell logs `ZIPFD ready`, the old engine ignores
`zipMountIo`, only "." gets mounted, and the game dies with
"Unable to open 'Data/Scripts.rxdata'". This checker makes that mismatch loud.

Checks:
  * classes2.dex contains the shell (DeployActivity) markers — no fallback to
    classes.dex: a deploy APK without classes2 cannot launch DeployActivity at
    all, and the old fallback called that "legacy" and passed.
  * every lib/<abi>/libmkxp-z.so that ships has the zipMountIo contract.
  * assets/game.zip is stored (not deflated), non-empty, and has a plausible
    EOCD/central-directory window (a truncated 993 MB asset would otherwise
    install fine and fail at first launch).

Exit codes: 0 = matching, 1 = mismatch, 2 = usage/IO error.
"""
import hashlib
import os
import re
import sys
import zipfile

SHELL_MARKS = [b"ZIPFD", b".pksa_fd_attempt"]
ENGINE_MARKS = [b"ZIPFD native: fd=", b"zipMountIo"]
LIB_RE = re.compile(r"^lib/([^/]+)/libmkxp-z\.so$")


def read_entry(zf, name):
    try:
        return zf.read(name)
    except KeyError:
        return None


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check_game_zip(zf, info):
    """Cheap integrity: the EOCD must be the last record and the central
    directory must live inside the file. Does not decompress 993 MB."""
    size = info.file_size
    if size < 22:
        return "assets/game.zip is too small"
    tail_len = min(size, 65557)
    with zf.open(info) as fh:
        fh.seek(-tail_len, os.SEEK_END)
        tail = fh.read(tail_len)
    if len(tail) != tail_len:
        return "assets/game.zip short read"
    for i in range(tail_len - 22, -1, -1):
        if tail[i:i + 4] != b"PK\x05\x06":
            continue
        comment_len = int.from_bytes(tail[i + 20:i + 22], "little")
        eocd_abs = size - tail_len + i
        if eocd_abs + 22 + comment_len != size:
            continue  # signature inside a comment
        entries = int.from_bytes(tail[i + 10:i + 12], "little")
        cd_size = int.from_bytes(tail[i + 12:i + 16], "little")
        cd_off = int.from_bytes(tail[i + 16:i + 20], "little")
        if entries == 0xFFFF or cd_size == 0xFFFFFFFF or cd_off == 0xFFFFFFFF:
            return "assets/game.zip is Zip64 (fd mount does not support it)"
        if entries == 0:
            return "assets/game.zip has zero entries"
        if cd_off + cd_size > eocd_abs:
            return "assets/game.zip central directory is out of bounds"
        return None
    return "assets/game.zip has no valid EOCD (truncated?)"


def check_apk(path):
    try:
        zf = zipfile.ZipFile(path)
    except Exception as exc:  # noqa: BLE001 - CLI report
        print(f"ERROR {path}: cannot open APK: {exc}")
        return 2

    problems = []
    dex2 = read_entry(zf, "classes2.dex")
    dex = dex2 or b""
    shell_new = bool(dex2) and all(m in dex for m in SHELL_MARKS)

    lib_names = sorted(n for n in zf.namelist() if LIB_RE.match(n))
    engine_results = {}
    for name in lib_names:
        so = read_entry(zf, name) or b""
        engine_results[name] = bool(so) and all(m in so for m in ENGINE_MARKS)

    print(f"APK   {path}")
    print(f"  sha256 {sha256_file(path)}")
    if not lib_names:
        problems.append("missing any lib/<abi>/libmkxp-z.so")
        print("  engine <missing libmkxp-z.so>")
    for name in lib_names:
        so = read_entry(zf, name) or b""
        ok = engine_results[name]
        print(f"  engine {name}: {len(so)} B "
              f"sha256 {hashlib.sha256(so).hexdigest()[:16]} "
              f"zipMountIo={'yes' if ok else 'no'}")

    asset = None
    try:
        asset = zf.getinfo("assets/game.zip")
        print(f"  assets/game.zip: {asset.file_size} B "
              f"stored={asset.compress_type == 0}")
        if asset.file_size <= 0:
            problems.append("assets/game.zip is empty")
        if asset.compress_type != 0:
            problems.append("assets/game.zip is compressed (openFd/fd mount needs stored)")
        if asset.compress_type == 0 and asset.file_size > 0:
            bad = check_game_zip(zf, asset)
            if bad:
                problems.append(bad)
    except KeyError:
        print("  assets/game.zip: <missing>")

    print(f"  shell (classes2.dex): {'new/fd-aware' if shell_new else 'legacy/missing'}")
    if asset is not None and not shell_new:
        problems.append(
            "assets/game.zip is present but classes2.dex has no DeployActivity "
            "markers: the launcher would be missing (wrong dex injected?)")
    if asset is not None and not all(engine_results.values()):
        for name, ok in engine_results.items():
            if not ok:
                problems.append(
                    f"{name} lacks zipMountIo (deploy shell + old engine = boot failure)")
        problems.append(
            "new shell requires a zipMountIo engine, but this APK has an old "
            "libmkxp-z.so. Install the APK built from inject-libs.ps1 output "
            "(e.g., work/PKSA-full.apk), not the pre-injection one.")

    if problems:
        print("  RESULT: FAIL")
        for p in problems:
            print(f"    - {p}")
        return 1
    print("  RESULT: OK")
    return 0


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    worst = 0
    for apk in argv[1:]:
        rc = check_apk(apk)
        worst = max(worst, rc)
    return worst


if __name__ == "__main__":
    sys.exit(main(sys.argv))