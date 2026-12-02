import pathlib

OLD = """    if w * h * d * 2 != nbytes or p + nbytes > len(buf):
        return None
    return w, h, d, p, nbytes"""
NEW = """    if w * h * d != nbytes or p + nbytes * 2 > len(buf):
        return None
    return w, h, d, p, nbytes * 2"""

for f in ("tools/find_pier2.py", "tools/find_pier3.py", "tools/_verify_parse.py"):
    p = pathlib.Path(f)
    s = p.read_text(encoding="utf-8")
    if OLD in s:
        p.write_text(s.replace(OLD, NEW), encoding="utf-8")
        print("patched", f)
    else:
        print("no match", f)