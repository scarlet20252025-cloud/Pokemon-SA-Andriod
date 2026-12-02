#!/usr/bin/env python3
"""Verify an APK carries a matching shell/engine pair for docs/12 fd mount.

Why: `build-standalone.ps1` emits an APK with the *decompiled* (old) native
libs; `inject-libs.ps1` then swaps in CI libs. It is easy to sign/install the
pre-injection APK by mistake. That APK has the new classes2.dex (new shell)
but an old libmkxp-z.so: the shell logs `ZIPFD ready`, the old engine ignores
`zipMountIo`, only "." gets mounted, and the game dies with
"Unable to open 'Data/Scripts.rxdata'". This checker makes that mismatch loud.

Contract strings:
  new shell (classes2.dex) : "ZIPFD", ".pksa_fd_attempt"
  new engine (libmkxp-z.so): "ZIPFD native: fd=", "zipMountIo"

Exit codes: 0 = matching, 1 = mismatch, 2 = usage/IO error.
"""
import hashlib
import sys
import zipfile

SHELL_MARKS = [b"ZIPFD", b".pksa_fd_attempt"]
ENGINE_MARKS = [b"ZIPFD native: fd=", b"zipMountIo"]
LIB = "lib/arm64-v8a/libmkxp-z.so"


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


def check_apk(path):
    try:
        zf = zipfile.ZipFile(path)
    except Exception as exc:  # noqa: BLE001 - CLI report
        print(f"ERROR {path}: cannot open APK: {exc}")
        return 2

    problems = []
    so = read_entry(zf, LIB)
    dex = read_entry(zf, "classes2.dex") or read_entry(zf, "classes.dex") or b""

    shell_new = all(m in dex for m in SHELL_MARKS)
    engine_io = bool(so) and all(m in so for m in ENGINE_MARKS)

    print(f"APK   {path}")
    print(f"  sha256 {sha256_file(path)}")
    if so is None:
        problems.append(f"missing {LIB}")
        print(f"  engine <missing {LIB}>")
    else:
        print(f"  engine {LIB}: {len(so)} B sha256 {hashlib.sha256(so).hexdigest()[:16]}"
              f" zipMountIo={'yes' if engine_io else 'no'}")

    try:
        info = zf.getinfo("assets/game.zip")
        print(f"  assets/game.zip: {info.file_size} B stored={info.compress_type == 0}")
        if info.file_size <= 0:
            problems.append("assets/game.zip is empty")
        if info.compress_type != 0:
            problems.append("assets/game.zip is compressed (openFd/fd mount needs stored)")
    except KeyError:
        print("  assets/game.zip: <missing>")
        if shell_new:
            problems.append("new shell but no assets/game.zip")
    print(f"  shell (dex): {'new/fd-aware' if shell_new else 'legacy'}")

    if shell_new and not engine_io:
        problems.append(
            "new shell requires a zipMountIo engine, but this APK has an old "
            "libmkxp-z.so. Install the APK built from inject-libs.ps1 output "
            "(e.g. work/PKSA-full.apk), not the pre-injection one.")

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