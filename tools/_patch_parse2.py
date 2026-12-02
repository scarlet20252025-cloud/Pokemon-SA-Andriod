import pathlib

OLD = '''def parse_table(buf):
    i = buf.find(b"Table")
    if i < 0:
        return None
    p = i + 5
    if buf[p:p + 3] != b"\\x02\\x1c\\x07":
        return None
    p += 3'''
NEW = '''def parse_table(buf):
    # user-marshalled Table: 'u' ':' len(10) 'Table' 02 1c 07 <dims...>
    i = buf.find(b"u:\\nTable")
    if i < 0:
        return None
    p = i + 9
    if buf[p:p + 3] != b"\\x02\\x1c\\x07":
        return None
    p += 3'''

for f in ("tools/find_pier2.py", "tools/find_pier3.py", "tools/_verify_parse.py"):
    p = pathlib.Path(f)
    s = p.read_text(encoding="utf-8")
    if OLD in s:
        p.write_text(s.replace(OLD, NEW), encoding="utf-8")
        print("patched", f)
    else:
        print("no match", f)