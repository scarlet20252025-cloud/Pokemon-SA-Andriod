"""Scan game scripts/data for references that gate the slim-zip deletion list.

Usage:
    python tools/scan_slim_refs.py            # writes work/slim-refscan.txt

Scans (case-insensitive):
  1. work/ppguard/scripts_dump/*.rb          (947 decrypted script files)
  2. work/ppguard/Scripts.plain.rxdata       (Marshal binary, substring scan)
  3. work/ppguard/Data_PluginScripts.plain.rxdata
  4. every *.rxdata / *.dat inside work/game-plain.zip (map events etc.)

For each deletion candidate (Game.exe, RGSS104E.dll, x64-msvcrt-ruby310.dll,
zlib1.dll, Game.rxproj, *.backup, *.psd, *.eps) it reports hit count + sample
contexts. It also collects every explicit '.wav' string reference (these wav
files must be kept verbatim by make_slim_zip.py).

Read-only; never writes into the game zip. Key material in work/ppguard is
only used as already-decrypted plaintext; nothing secret is emitted.
"""
import io
import re
import sys
import zipfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)

ROOT = Path(__file__).resolve().parent.parent
PPGUARD = ROOT / "work" / "ppguard"
PLAIN_ZIP = ROOT / "work" / "game-plain.zip"
OUT = ROOT / "work" / "slim-refscan.txt"

# Deletion candidates: literal names + extension classes.
LITERALS = ["Game.exe", "RGSS104E.dll", "x64-msvcrt-ruby310.dll", "zlib1.dll", "Game.rxproj"]
EXT_CLASSES = [".backup", ".psd", ".eps"]

WAV_RE = re.compile(rb"[A-Za-z0-9_\-./\\ ]{0,120}\.wav", re.IGNORECASE)


def contexts(blob: bytes, needle: bytes, limit=3):
    out = []
    start = 0
    while len(out) < limit:
        i = blob.lower().find(needle.lower(), start)
        if i < 0:
            break
        out.append(blob[max(0, i - 40):i + len(needle) + 40].decode("utf-8", "replace"))
        start = i + len(needle)
    return out


def main():
    sources = []  # (label, bytes)
    dump = PPGUARD / "scripts_dump"
    for f in sorted(dump.glob("*.rb")):
        sources.append((f"scripts_dump/{f.name}", f.read_bytes()))
    for name in ("Scripts.plain.rxdata", "Data_PluginScripts.plain.rxdata"):
        p = PPGUARD / name
        if p.exists():
            sources.append((name, p.read_bytes()))
    with zipfile.ZipFile(PLAIN_ZIP) as z:
        for info in z.infolist():
            if info.filename.lower().endswith((".rxdata", ".dat")):
                sources.append((info.filename, z.read(info)))

    lines = []
    lines.append(f"scanned sources: {len(sources)} "
                 f"(scripts_dump rb + 2 plain.rxdata + zip rxdata/dat)")
    lines.append("")
    lines.append("== deletion-candidate reference scan ==")
    verdicts = {}
    for lit in LITERALS:
        hits = []
        for label, blob in sources:
            n = blob.lower().count(lit.lower().encode())
            if n:
                hits.append((label, n, contexts(blob, lit.encode())))
        total = sum(h[1] for h in hits)
        verdicts[lit] = total
        lines.append(f"{lit}: {total} hits")
        for label, n, ctx in hits[:5]:
            lines.append(f"  {label} x{n}")
            for c in ctx:
                lines.append(f"    ...{c!r}...")
    for ext in EXT_CLASSES:
        # extension class: count occurrences of the literal extension string
        hits = []
        for label, blob in sources:
            n = blob.lower().count(ext.encode())
            if n:
                hits.append((label, n, contexts(blob, ext.encode())))
        total = sum(h[1] for h in hits)
        verdicts[ext] = total
        lines.append(f"*{ext}: {total} hits")
        for label, n, ctx in hits[:5]:
            lines.append(f"  {label} x{n}")
            for c in ctx:
                lines.append(f"    ...{c!r}...")

    lines.append("")
    lines.append("== explicit '.wav' references (keep these wav files) ==")
    wav_refs = {}
    for label, blob in sources:
        for m in WAV_RE.finditer(blob):
            ref = m.group().decode("utf-8", "replace").strip()
            wav_refs.setdefault(ref.lower(), []).append(label)
    for ref in sorted(wav_refs):
        where = wav_refs[ref]
        lines.append(f"{ref}  ({len(where)} sources, e.g. {where[0]})")
    lines.append(f"total distinct .wav refs: {len(wav_refs)}")

    text = "\n".join(lines) + "\n"
    OUT.write_text(text, encoding="utf-8")
    print(text)
    print(f"written: {OUT}")


if __name__ == "__main__":
    main()