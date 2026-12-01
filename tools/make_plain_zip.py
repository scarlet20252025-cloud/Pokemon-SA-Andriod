"""Rewrite game zip replacing encrypted Scripts/PluginScripts with plaintext (personal use)."""
import sys
import zipfile

SRC = r"E:\Games\Pokemon-SA-Andriod\work\game.zip"
DST = r"E:\Games\Pokemon-SA-Andriod\work\game-plain.zip"
PLAIN = {
    "Data/Scripts.rxdata": r"E:\Games\Pokemon-SA-Andriod\work\ppguard\Scripts.plain.rxdata",
    "Data/PluginScripts.rxdata": r"E:\Games\Pokemon-SA-Andriod\work\ppguard\Data_PluginScripts.plain.rxdata",
}

replaced = []
with zipfile.ZipFile(SRC) as zin, zipfile.ZipFile(DST, "w", allowZip64=True) as zout:
    for info in zin.infolist():
        if info.filename in PLAIN:
            with open(PLAIN[info.filename], "rb") as f:
                data = f.read()
            ni = zipfile.ZipInfo(info.filename, date_time=info.date_time)
            ni.compress_type = zipfile.ZIP_DEFLATED
            ni.external_attr = info.external_attr
            zout.writestr(ni, data)
            replaced.append((info.filename, info.file_size, len(data)))
        else:
            zout.writestr(info, zin.read(info.filename))
print("replaced:", replaced)
print("done:", DST)
