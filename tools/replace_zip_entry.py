"""Replace/insert one file inside a game zip (GBK-name preserving)."""
import io, os, sys, zipfile


class GZipInfo(zipfile.ZipInfo):
    def _encodeFilenameFlags(self):
        try:
            return self.filename.encode("gbk"), self.flag_bits & ~0x800
        except UnicodeEncodeError:
            return self.filename.encode("utf-8"), self.flag_bits | 0x800


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    src, name, path, out = sys.argv[1:5]
    blob = open(path, "rb").read()
    zin = zipfile.ZipFile(src, metadata_encoding="gbk")
    found = False
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zo:
        for i in zin.infolist():
            if i.is_dir():
                continue
            name_i = i.filename
            if name_i == name:
                data, found = blob, True
            else:
                data = zin.read(i)
            ni = GZipInfo(name_i, date_time=i.date_time)
            ni.compress_type = zipfile.ZIP_DEFLATED
            ni.external_attr = i.external_attr
            zo.writestr(ni, data)
        if not found:
            ni = GZipInfo(name)
            ni.compress_type = zipfile.ZIP_DEFLATED
            zo.writestr(ni, blob)
    print("replaced" if found else "inserted", name, "->", out)


if __name__ == "__main__":
    main()