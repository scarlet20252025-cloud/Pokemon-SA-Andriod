"""Repack Data/Scripts.rxdata with the load-menu bitmap cache (fd first-open lag).

Changes in UI_Load.rb:
  1. PokemonLoadPanel shares one AnimatedBitmap for Graphics/Pictures/loadPanels
     (previously every command panel decoded the same PNG again: 7-8x per open).
  2. dispose() no longer disposes that shared bitmap.
  3. Drop the duplicate pbRefresh() right after construction (ctor already refreshes).

Writes work/game-fd3-opt.zip (or the given output) with GBK entry names preserved.
Run once; the result becomes the build input GameZip.
"""
import io
import os
import sys
import zlib
import zipfile

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

SRC_ZIP = "work/game-fd3.zip"
OUT_ZIP = "work/game-fd3-opt.zip"
OUT_SCRIPT = "work/repack/Data/Scripts.rxdata"
TARGET = "UI_Load"


# ---------------------------------------------------------------- marshal ----
def fixint(n):
    if n == 0:
        return b"\x00"
    if 1 <= n <= 122:
        return bytes([5 + n])
    if 123 <= n <= 255:
        return b"\x01" + bytes([n])
    if 256 <= n <= 65535:
        return b"\x02" + n.to_bytes(2, "little")
    if 65536 <= n <= 0xFFFFFF:
        return b"\x03" + n.to_bytes(3, "little")
    return b"\x04" + n.to_bytes(4, "little")


def dstr(b):
    return b'"' + fixint(len(b)) + b


def darr(items):
    return b"[" + fixint(len(items)) + b"".join(items)


class Marshal:
    def __init__(self, data):
        self.d = data; self.p = 0; self.syms = []; self.objs = []
    def byte(self):
        b = self.d[self.p]; self.p += 1; return b
    def take(self, n):
        r = self.d[self.p:self.p+n]; self.p += n; return r
    def fixint(self):
        b = self.byte()
        if b == 0: return 0
        if 1 <= b <= 4: return int.from_bytes(self.take(b), 'little')
        if b >= 252:  # -4..-1
            n = 256 - b
            return -int.from_bytes(self.take(n), 'little')
        if b >= 6: return b - 5
        return b - 251  # b <= 250 -> signed b-256, +5
    def load(self):
        t = self.byte()
        if t == ord('0'): return None
        if t == ord('T'): return True
        if t == ord('F'): return False
        if t == ord('i'): return self.fixint()
        if t == ord('"'):
            n = self.fixint(); s = self.take(n); self.objs.append(s); return s
        if t == ord('['):
            n = self.fixint(); a = []; self.objs.append(a)
            for _ in range(n): a.append(self.load())
            return a
        if t == ord('{'):
            n = self.fixint(); h = {}; self.objs.append(h)
            for _ in range(n):
                k = self.load(); v = self.load(); h[k] = v
            return h
        if t == ord(':'):
            n = self.fixint(); s = self.take(n); self.syms.append(s); return s
        if t == ord(';'): return self.syms[self.fixint()]
        if t == ord('@'): return self.objs[self.fixint()]
        if t == ord('I'):
            v = self.load()
            n = self.fixint()
            for _ in range(n):
                self.load(); self.load()
            return v
        raise ValueError(f'unsupported Marshal tag {chr(t)!r} at {self.p-1}')


def parse_scripts(data):
    assert data[:2] == b"\x04\x08", "not a Ruby 4.8 marshal"
    m = Marshal(data[2:])
    arr = m.load()
    assert m.p == len(m.d), "trailing bytes"
    assert all(len(e) == 3 for e in arr), "unexpected entry shape"
    return arr


# ------------------------------------------------------------ ui_load patch ---
def patch_ui_load(src):
    def sub(old, new):
        nonlocal src
        assert old in src, "anchor not found: %r" % old[:60]
        src = src.replace(old, new, 1)

    sub(
        "class PokemonLoadPanel < Sprite\n  attr_reader :selected\n",
        "class PokemonLoadPanel < Sprite\n  attr_reader :selected\n\n"
        "  # PKSA: share one decoded loadPanels bitmap across every command\n"
        "  # panel; the ctor runs 7-8 times per menu open and each instance\n"
        "  # used to decode the same PNG again.\n"
        "  @@load_panels_bitmap = nil\n"
        "  def self.load_panels_bitmap\n"
        "    @@load_panels_bitmap ||= AnimatedBitmap.new(\"Graphics/Pictures/loadPanels\")\n"
        "  end\n",
    )
    sub(
        "    @bgbitmap = AnimatedBitmap.new(\"Graphics/Pictures/loadPanels\")",
        "    @bgbitmap = PokemonLoadPanel.load_panels_bitmap",
    )
    sub(
        "  def dispose\n    @bgbitmap.dispose\n    self.bitmap.dispose\n    super\n  end",
        "  def dispose\n    # PKSA: @bgbitmap is shared; only the panel's own bitmap is ours.\n"
        "    self.bitmap.dispose if self.bitmap && !self.bitmap.disposed?\n    super\n  end",
    )
    sub(
        "      @sprites[\"panel#{i}\"].y = y\n      @sprites[\"panel#{i}\"].pbRefresh\n",
        "      @sprites[\"panel#{i}\"].y = y\n",
    )
    # Diagnostic timing (see pksa_timing.log in files/game).
    sub(
        "  def pbStartScene(commands, show_continue, trainer, frame_count, stats, map_id)\n    @commands = commands",
        "  def pbStartScene(commands, show_continue, trainer, frame_count, stats, map_id)\n    pksa_t0 = Time.now\n    @commands = commands",
    )
    sub(
        '    @sprites["cmdwindow"].visible  = false\n  end',
        '    @sprites["cmdwindow"].visible  = false\n'
        '    begin\n'
        '      File.open("pksa_timing.log", "a") { |f| f.puts("pbStartScene #{((Time.now - pksa_t0) * 1000).round}ms") }\n'
        '    rescue Exception\n'
        '    end\n'
        '  end',
    )
    sub(
        '    addBackgroundOrColoredPlane(@sprites, "background", "loadbg#{id+1}", Color.new(248, 248, 248), @viewport)',
        '    addBackgroundOrColoredPlane(@sprites, "background", "loadbg#{id+1}", Color.new(248, 248, 248), @viewport)\n'
        '    begin; File.open("pksa_timing.log","a"){|f| f.puts("  bg #{((Time.now-pksa_t0)*1000).round}ms")}; rescue Exception; end',
    )
    sub(
        '    @sprites["cmdwindow"] = Window_CommandPokemon.new([])',
        '    begin; File.open("pksa_timing.log","a"){|f| f.puts("  panels #{((Time.now-pksa_t0)*1000).round}ms")}; rescue Exception; end\n'
        '    @sprites["cmdwindow"] = Window_CommandPokemon.new([])',
    )
    return src


def main():
    src_zip = sys.argv[1] if len(sys.argv) > 1 else SRC_ZIP
    out_zip = sys.argv[2] if len(sys.argv) > 2 else OUT_ZIP
    zin = zipfile.ZipFile(src_zip)
    names = zin.namelist()
    target_name = next(n for n in names if n.lower() == "data/scripts.rxdata")
    raw = zin.read(target_name)
    arr = parse_scripts(raw)
    hit = [e for e in arr if e[1] == TARGET.encode()]
    assert len(hit) == 1, "UI_Load entry not unique: %d" % len(hit)
    src = zlib.decompress(hit[0][2]).decode("utf-8")
    old_len = len(src)
    src = patch_ui_load(src)
    assert len(src) != old_len, "patch did not apply"
    hit[0][2] = zlib.compress(src.encode("utf-8"), 9)

    payload = b"\x04\x08" + darr([darr([b"i" + fixint(e[0]), dstr(e[1]), dstr(e[2])]) for e in arr])
    # sanity: parse our own output back
    re = parse_scripts(payload)
    assert len(re) == len(arr) and re[0][1] == arr[0][1]

    # Write the payload as a loose file; the caller replaces the archive entry
    # with Bandizip (`bz a`), which keeps the archive's GBK name bytes intact.
    # Python's zipfile cannot round-trip those names (cp437 decode + UTF-8 flag).
    os.makedirs(os.path.dirname(OUT_SCRIPT), exist_ok=True)
    with open(OUT_SCRIPT, "wb") as f:
        f.write(payload)

    print("scripts entries:", len(arr), "payload:", len(raw), "->", len(payload))
    print("ui_load source:", old_len, "->", len(src))
    print("wrote", OUT_SCRIPT)


if __name__ == "__main__":
    main()