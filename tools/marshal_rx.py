"""Decode/encode the compiled Essentials plugin cache (Data/PluginScripts.rxdata).

ruby Marshal layout: array of [name, meta_hash, [[script_file, zlib_deflated_source], ...]]
The game loads plugin scripts from THIS file when not in debug mode (PluginManager.runPlugins),
so edits to Plugins/*.rb only take effect after rebuilding this cache.
"""
import sys
import zlib


class Reader:
    def __init__(self, data):
        self.d = data
        self.p = 2                     # skip \x04\x08
        self.syms = []
        self.objs = []

    def byte(self):
        b = self.d[self.p]
        self.p += 1
        return b

    def fixint(self):
        b = self.byte()
        if b == 0:
            return 0
        if 1 <= b <= 4:
            return int.from_bytes(self.take(b), "little", signed=False)
        if b >= 252:
            return -int.from_bytes(self.take(256 - b), "little", signed=False)
        return b - 5

    def take(self, n):
        r = self.d[self.p:self.p + n]
        self.p += n
        return r

    def load(self):
        t = self.byte()
        c = chr(t)
        if c == '0':
            return None
        if c == 'T':
            return True
        if c == 'F':
            return False
        if c == 'i':
            return self.fixint()
        if c == ':':
            n = self.fixint()
            s = self.take(n)
            self.syms.append(s)
            return Sym(s)
        if c == ';':
            i = self.fixint()
            return Sym(self.syms[i])
        if c == '"':
            n = self.fixint()
            s = self.take(n)
            self.objs.append(('str', s))
            return s
        if c == 'I':
            v = self.load()
            n = self.fixint()
            iv = {}
            for _ in range(n):
                k = self.load()
                val = self.load()
                iv[str(k)] = val
            return v
        if c == '[':
            n = self.fixint()
            a = []
            self.objs.append(('arr', a))
            for _ in range(n):
                a.append(self.load())
            return a
        if c == '{':
            n = self.fixint()
            h = {}
            self.objs.append(('hash', h))
            for _ in range(n):
                k = self.load()
                v = self.load()
                h[k] = v
            return h
        if c == '@':
            i = self.fixint()
            kind, obj = self.objs[i]
            return obj
        raise ValueError("unsupported marshal tag %r at %d" % (c, self.p - 1))


class Sym(bytes):
    """bytes subclass marking a Ruby symbol (to keep it distinct from strings)."""


def fixnum_bytes(n):
    if n == 0:
        return b"\x00"
    if 1 <= n <= 122:
        return bytes([5 + n])
    if 123 <= n <= 255:
        return b"\x01" + n.to_bytes(1, "little")
    if 256 <= n <= 65535:
        return b"\x02" + n.to_bytes(2, "little")
    if 65536 <= n <= 0xFFFFFF:
        return b"\x03" + n.to_bytes(3, "little")
    return b"\x04" + n.to_bytes(4, "little")


def dstr(b):
    if isinstance(b, Sym):
        return b":" + fixnum_bytes(len(b)) + bytes(b)
    return b'"' + fixnum_bytes(len(b)) + bytes(b)


class Writer:
    def __init__(self):
        self.syms = []
        self.out = []

    def write(self, v):
        if v is None:
            self.out.append(b"0")
        elif v is True:
            self.out.append(b"T")
        elif v is False:
            self.out.append(b"F")
        elif isinstance(v, int):
            self.out.append(b"i" + fixnum_bytes(v))
        elif isinstance(v, Sym):
            if v in self.syms:
                self.out.append(b";" + fixnum_bytes(self.syms.index(v)))
            else:
                self.syms.append(v)
                self.out.append(dstr(v))
        elif isinstance(v, (bytes, bytearray)):
            b = bytes(v)
            raw = b'"' + fixnum_bytes(len(b)) + b
            # Ruby Marshal: non-ASCII strings in this cache carry the :E
            # (UTF-8) instance variable; keep it so rules/comparisons behave
            # the same as the original file.
            if any(x >= 0x80 for x in b):
                self.out.append(b"I" + raw + fixnum_bytes(1))
                self.write(Sym(b"E"))
                self.out.append(b"T")
            else:
                self.out.append(raw)
        elif isinstance(v, str):
            b = v.encode("utf-8")
            self.out.append(b'"' + fixnum_bytes(len(b)) + b)
        elif isinstance(v, list):
            self.out.append(b"[" + fixnum_bytes(len(v)))
            for it in v:
                self.write(it)
        elif isinstance(v, dict):
            self.out.append(b"{" + fixnum_bytes(len(v)))
            for k, val in v.items():
                self.write(k)
                self.write(val)
        else:
            raise TypeError(repr(type(v)))

    def dump(self, v):
        self.write(v)
        return b"\x04\x08" + b"".join(self.out)


def decode(path):
    data = open(path, "rb").read()
    assert data[:2] == b"\x04\x08"
    r = Reader(data)
    v = r.load()
    assert r.p == len(data), "trailing bytes"
    return v


def encode(path, v):
    data = Writer().dump(v)
    with open(path, "wb") as f:
        f.write(data)
    return len(data)


if __name__ == "__main__":
    p = r"E:/Games/RPG/心灵与身体/extracted/心灵与身体机翻/Data/PluginScripts.rxdata"
    v = decode(p)
    print("plugins:", len(v))
    # roundtrip self check
    out = Writer().dump(v)
    v2 = Reader(out).load()
    print("roundtrip len:", len(out), "same:", v2 == v)
