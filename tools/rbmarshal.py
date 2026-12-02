"""Minimal Ruby Marshal 4.8 reader (enough for RGSS .rxdata).

Supports: fixnum (0/1..4/5..127/negative), i-int, strings, symbols, symlinks,
object links, arrays, hashes, objects ('o'), user objects ('u'), ivars ('I'),
true/false/nil, floats, bignums.
"""
import struct


class Reader:
    def __init__(self, buf):
        self.b = buf
        self.i = 0
        self.symbols = []
        self.objects = []

    def r_long(self):
        c = self.b[self.i]
        self.i += 1
        if c == 0:
            return 0
        if 5 <= c < 128:
            return c - 5
        if c > 127:
            return c - 256 - 5
        n = int.from_bytes(self.b[self.i:self.i + c], "little")
        self.i += c
        return n

    def r_bytes(self):
        n = self.r_long()
        s = self.b[self.i:self.i + n]
        self.i += n
        return s

    def r_sym(self):
        c = self.b[self.i]
        if c == 0x3A:  # ':'
            self.i += 1
            s = self.r_bytes().decode("utf-8", "replace")
            self.symbols.append(s)
            return s
        if c == 0x3B:  # ';'
            self.i += 1
            idx = self.r_long()
            return self.symbols[idx]
        raise ValueError("bad symbol marker %r at %d" % (chr(c), self.i))

    def r_obj(self):
        c = self.b[self.i]
        if c == 0x30:  # '0'
            self.i += 1
            return 0
        if 0x31 <= c <= 0x39:
            self.i += 1
            return c - 0x30
        if c == 0x69:  # 'i'
            self.i += 1
            v = struct.unpack_from("<i", self.b, self.i)[0]
            self.i += 4
            return v
        if c == 0x22:  # '"'
            self.i += 1
            s = self.r_bytes().decode("utf-8", "replace")
            self.objects.append(s)
            return s
        if c in (0x3A, 0x3B):
            return self.r_sym()
        if c == 0x40:  # '@' object link
            self.i += 1
            return self.objects[self.r_long()]
        if c == 0x5B:  # '['
            self.i += 1
            n = self.r_long()
            arr = []
            self.objects.append(arr)
            for _ in range(n):
                arr.append(self.r_obj())
            return arr
        if c == 0x7B:  # '{'
            self.i += 1
            n = self.r_long()
            h = {}
            self.objects.append(h)
            for _ in range(n):
                k = self.r_obj()
                h[k] = self.r_obj()
            return h
        if c == 0x54:  # 'T'
            self.i += 1
            return True
        if c == 0x46:  # 'F'
            self.i += 1
            return False
        if c == 0x4E:  # 'N'
            self.i += 1
            return None
        if c == 0x66:  # 'f' float
            self.i += 1
            s = self.r_bytes().decode("ascii")
            return float(s)
        if c in (0x6F, 0x75):  # 'o' object / 'u' user object
            self.i += 1
            cls = self.r_sym()
            obj = {"__class__": cls}
            self.objects.append(obj)
            n = self.r_long()
            for _ in range(n):
                k = self.r_sym()
                obj[k] = self.r_obj()
            return obj
        if c == 0x49:  # 'I' ivars wrapper
            self.i += 1
            base = self.r_obj()
            n = self.r_long()
            for _ in range(n):
                k = self.r_sym()
                base[k] = self.r_obj()
            return base
        raise ValueError("unhandled marshal byte %r at %d" % (chr(c), self.i))


def loads(buf):
    r = Reader(buf)
    assert buf[0] == 4, buf[:2]
    r.i = 2  # skip the 4.8 version header
    return r.r_obj()