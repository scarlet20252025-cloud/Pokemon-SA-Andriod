import pathlib

p = pathlib.Path("tools/rbmarshal.py")
s = p.read_text(encoding="utf-8")
old = "def loads(buf):\n    r = Reader(buf)\n    return r.r_obj()"
new = ("def loads(buf):\n"
       "    r = Reader(buf)\n"
       "    assert buf[0] == 4, buf[:2]\n"
       "    r.i = 2  # skip the 4.8 version header\n"
       "    return r.r_obj()")
if old in s:
    p.write_text(s.replace(old, new), encoding="utf-8")
    print("patched")
else:
    print("pattern not found")