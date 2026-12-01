#!/usr/bin/env python3
"""Dump the dynamic export symbol names of an ELF64 shared object to a text
file (one name per line, sorted). Pure stdlib: no llvm-nm needed on Windows.

Usage: python tools/dump_so_exports.py <in.so> <out.txt> [<in.so> <out.txt> ...]

Why: the CI gate in .github/workflows/engine.yml checks that every undefined
symbol of our freshly built libmkxp-z.so exists in the SAplay stock libraries
we keep using (libSDL2/libruby/libopenal/...). The stock binaries are the
author's copyrighted work and stay out of git (.gitignore *.so); only these
functional interface name lists are committed (vendor/saplay-exports/).
"""
import struct
import sys


def exports(path):
    b = open(path, 'rb').read()
    if b[:4] != b'\x7fELF' or b[4] != 2:
        raise SystemExit(f'{path}: not ELF64')
    shoff, = struct.unpack_from('<Q', b, 0x28)
    shentsize, shnum = struct.unpack_from('<HH', b, 0x3A)
    secs = []
    for i in range(shnum):
        off = shoff + i * shentsize
        name, typ, flags, addr, offset, size, link, info, align, entsize = \
            struct.unpack_from('<IIQQQQIIQQ', b, off)
        secs.append(dict(typ=typ, offset=offset, size=size, link=link, entsize=entsize))
    out = set()
    for s in secs:
        if s['typ'] != 11:  # SHT_DYNSYM
            continue
        strsec = secs[s['link']]
        strtab = b[strsec['offset']:strsec['offset'] + strsec['size']]
        n = s['size'] // (s['entsize'] or 24)
        for i in range(n):
            off = s['offset'] + i * (s['entsize'] or 24)
            st_name, st_info, st_other, st_shndx, st_value, st_size = \
                struct.unpack_from('<IBBHQQ', b, off)
            if st_shndx == 0 or not st_name:  # SHN_UNDEF / unnamed
                continue
            if (st_info >> 4) not in (1, 2):  # GLOBAL / WEAK
                continue
            end = strtab.index(b'\0', st_name)
            out.add(strtab[st_name:end].decode())
    return sorted(out)


args = sys.argv[1:]
if not args or len(args) % 2:
    raise SystemExit(__doc__)
for src, dst in zip(args[0::2], args[1::2]):
    names = exports(src)
    open(dst, 'w', encoding='utf-8', newline='\n').write('\n'.join(names) + '\n')
    print(f'{src}: {len(names)} exports -> {dst}')
