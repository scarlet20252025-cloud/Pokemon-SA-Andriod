import pathlib

OLD = '    p = i + 9\n'
NEW = '    p = i + 8\n'

for f in ("tools/find_pier2.py", "tools/find_pier3.py", "tools/_verify_parse.py"):
    p = pathlib.Path(f)
    s = p.read_text(encoding="utf-8")
    if OLD in s:
        p.write_text(s.replace(OLD, NEW), encoding="utf-8")
        print("patched", f)
    else:
        print("no match", f)