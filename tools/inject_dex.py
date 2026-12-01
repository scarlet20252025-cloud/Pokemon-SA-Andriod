import sys
import zipfile

apk, dex = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(apk, "a") as z:
    if "classes2.dex" in z.namelist():
        print("classes2.dex already present")
    else:
        z.write(dex, "classes2.dex", compress_type=zipfile.ZIP_STORED)
        print("injected classes2.dex")
print("dex inject ok")
