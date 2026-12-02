"""Append an onWindowFocusChanged() re-hide to the decompiled MainActivity.smali.

The SAplay SDL activity applies immersive flags once in onCreate; on Android 11
the first launch can keep the status bar visible until a resume round-trip.
This adds a focus callback that re-applies applyFullscreen().

Run after `apktool d` and before `build-standalone.ps1`.
"""
import io, os, sys

ROOT = r"E:\Games\Pokemon-SA-Andriod"
SMALI = os.path.join(ROOT, "work", "saplay-decompiled", "smali",
                     "com", "saplay", "rpgm", "MainActivity.smali")

BLOCK = """
.method public onWindowFocusChanged(Z)V
    .locals 0

    invoke-super {p0, p1}, Lorg/libsdl/app/SDLActivity;->onWindowFocusChanged(Z)V

    if-eqz p1, :pksa_skip

    invoke-virtual {p0}, Lcom/saplay/rpgm/MainActivity;->applyFullscreen()V

    :pksa_skip
    return-void
.end method
"""


def main():
    if not os.path.exists(SMALI):
        sys.exit("MainActivity.smali not found: " + SMALI)
    s = io.open(SMALI, encoding="utf-8", newline="").read()
    if "onWindowFocusChanged" in s:
        print("already patched")
        return
    nl = "\r\n" if "\r\n" in s else "\n"
    s = s.rstrip() + nl + BLOCK.replace("\n", nl)
    io.open(SMALI, "w", encoding="utf-8", newline="").write(s)
    print("patched:", SMALI)


if __name__ == "__main__":
    main()