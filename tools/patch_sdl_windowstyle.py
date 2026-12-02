"""Neutralise SDLActivity.setWindowStyle(): SDL posts it asynchronously from
onCreate, i.e. AFTER MainActivity.applyFullscreen(); it adds
FLAG_FORCE_NOT_FULLSCREEN and clears FLAG_FULLSCREEN, which brings the status
bar back on the first launch (resume later only hides it again).

Idempotent; writes a backup once.
"""
import io, os, shutil, sys

P = r"E:\Games\Pokemon-SA-Andriod\work\saplay-decompiled\smali\org\libsdl\app\SDLActivity.smali"
BAK = P + ".pksa-bak"
NEW = """.method public static setWindowStyle(Z)V
    .locals 0

    # pksa: disabled on purpose. SDL sends this command asynchronously from
    # onCreate(), so it ran after MainActivity.applyFullscreen() and re-applied
    # FLAG_FORCE_NOT_FULLSCREEN / cleared FLAG_FULLSCREEN (status bar returned
    # on first launch only). The game always runs fullscreen here.
    return-void
.end method"""


def main():
    s = io.open(P, encoding="utf-8", newline="").read()
    if "pksa: disabled on purpose" in s:
        print("already patched")
        return
    i = s.index(".method public static setWindowStyle(Z)V")
    j = s.index(".end method", i) + len(".end method")
    if not os.path.exists(BAK):
        shutil.copy2(P, BAK)
    nl = "\r\n" if "\r\n" in s else "\n"
    s = s[:i] + NEW.replace("\n", nl) + s[j:]
    io.open(P, "w", encoding="utf-8", newline="").write(s)
    print("setWindowStyle neutralised (backup: %s)" % BAK)


if __name__ == "__main__":
    main()