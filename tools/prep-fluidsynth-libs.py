"""Stage fluidsynth Android arm64 libs for APK injection, named by ELF SONAME.

Usage: python tools/prep-fluidsynth-libs.py [zip] [outdir]
Defaults: work/vendor/fluidsynth-android24.zip -> work/extra-libs/lib/arm64-v8a/
mkxp-z dlopens "libfluidsynth.so.3"; Android resolves dlopen-by-name against
file names in the app lib dir, so each file must carry its SONAME as file name.
"""
import struct
import sys
import zipfile
import os


def soname_and_needed(data):
    if data[:4] != b'\x7fELF':
        raise ValueError('not ELF')
    is64 = data[4] == 2
    if is64:
        e_phoff = struct.unpack_from('<Q', data, 0x20)[0]
        e_phentsize = struct.unpack_from('<H', data, 0x36)[0]
        e_phnum = struct.unpack_from('<H', data, 0x38)[0]
    else:
        e_phoff = struct.unpack_from('<I', data, 0x1C)[0]
        e_phentsize = struct.unpack_from('<H', data, 0x2A)[0]
        e_phnum = struct.unpack_from('<H', data, 0x2C)[0]
    dyn = None
    for i in range(e_phnum):
        off = e_phoff + i * e_phentsize
        p_type = struct.unpack_from('<I', data, off)[0]
        if p_type == 2:  # PT_DYNAMIC
            if is64:
                dyn = (struct.unpack_from('<Q', data, off + 0x10)[0],
                       struct.unpack_from('<Q', data, off + 0x28)[0])
            else:
                dyn = (struct.unpack_from('<I', data, off + 0x08)[0],
                       struct.unpack_from('<I', data, off + 0x14)[0])
    if dyn is None:
        return None, []
    daddr, dsize = dyn
    # find DT_STRTAB via section headers is overkill; dynamic addr is a vaddr:
    # map through PT_LOAD segments
    loads = []
    for i in range(e_phnum):
        off = e_phoff + i * e_phentsize
        p_type = struct.unpack_from('<I', data, off)[0]
        if p_type == 1:
            if is64:
                loads.append((struct.unpack_from('<Q', data, off + 0x10)[0],
                              struct.unpack_from('<Q', data, off + 0x08)[0],
                              struct.unpack_from('<Q', data, off + 0x20)[0]))
            else:
                loads.append((struct.unpack_from('<I', data, off + 0x08)[0],
                              struct.unpack_from('<I', data, off + 0x04)[0],
                              struct.unpack_from('<I', data, off + 0x10)[0]))

    def v2o(vaddr):
        for va, fo, fsz in loads:
            if va <= vaddr < va + fsz:
                return fo + (vaddr - va)
        raise ValueError('vaddr not mapped %x' % vaddr)

    strtab = None
    entries = []
    pos = v2o(daddr)
    while True:
        if is64:
            tag, val = struct.unpack_from('<qQ', data, pos)
            pos += 16
        else:
            tag, val = struct.unpack_from('<iI', data, pos)
            pos += 8
        if tag == 0:
            break
        if tag == 5:
            strtab = v2o(val)
        entries.append((tag, val))
    son = None
    needed = []
    for tag, val in entries:
        if tag in (1, 14):
            end = data.index(b'\0', strtab + val)
            s = data[strtab + val:end].decode()
            if tag == 14:
                son = s
            else:
                needed.append(s)
    return son, needed


def main():
    zp = sys.argv[1] if len(sys.argv) > 1 else 'work/vendor/fluidsynth-android24.zip'
    out = sys.argv[2] if len(sys.argv) > 2 else 'work/extra-libs/lib/arm64-v8a'
    os.makedirs(out, exist_ok=True)
    z = zipfile.ZipFile(zp)
    for i in z.infolist():
        n = i.filename
        if not n.startswith('lib/arm64-v8a/') or not n.endswith('.so'):
            continue
        data = z.read(i)
        son, needed = soname_and_needed(data)
        name = son or os.path.basename(n)
        with open(os.path.join(out, name), 'wb') as f:
            f.write(data)
        print(f'{name}  (soname={son}) needed={needed}')


if __name__ == '__main__':
    main()
