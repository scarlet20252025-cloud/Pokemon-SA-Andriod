"""Find map events whose graphic/name mentions bridge/boat/plank words.

rxdata stores Ruby strings as UTF-8 (and event @character_name is one), so we
scan raw bytes for keywords and print the printable UTF-8 runs around each hit.
"""
import os, re, sys, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLAIN = os.path.join(ROOT, "work", "game-plain.zip")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

KEYS = ["桥", "船", "板", "bridge", "Bridge", "pier", "Pier", "dock", "Dock",
        "gangway", "plank", "Plank", "栈", "码头"]
NEEDLES = [(k, k.encode("utf-8")) for k in KEYS]


def strings(buf, lo, hi):
    seg = buf[lo:hi]
    out = []
    for m in re.finditer(rb"[\x20-\x7e\xc2-\xf4][\x20-\x7e\x80-\xbf]{2,40}", seg):
        try:
            t = m.group().decode("utf-8")
        except Exception:
            continue
        out.append(t)
    return out


def main():
    z = zipfile.ZipFile(PLAIN)
    for info in z.infolist():
        n = info.filename
        if not (n.startswith("Data/Map") and n.lower().endswith(".rxdata")):
            continue
        buf = z.read(info)
        hits = []
        for k, nb in NEEDLES:
            start = 0
            while True:
                i = buf.find(nb, start)
                if i < 0:
                    break
                hits.append((i, k))
                start = i + 1
        if not hits:
            continue
        print(f"=== {n} ({len(hits)} hits)")
        shown = set()
        for off, k in hits[:6]:
            ctx = [s for s in strings(buf, max(0, off - 160), off + 160)]
            key = tuple(ctx)
            if key in shown:
                continue
            shown.add(key)
            print(f"  @{off} hit={k} ctx={ctx}")


if __name__ == "__main__":
    main()