#!/usr/bin/env python3
"""Route the in-game gear button to the re-themed settings sheet.

The gear calls MainActivity.openGamepadSettings(), which used to build the
stock grey SAplay dialog. This patch rewrites that method body so it opens
PksaSettingsDialog instead, while keeping releaseStick() and mSettingsOpen.

Idempotent: running it twice is a no-op. The decompiled tree under
work/saplay-decompiled is not tracked by git, so this script is the source of
truth for the smali side of the change - run it (or let build-standalone.ps1
call it) before a full build.

Usage:  python tools/patch-settings-entry.py
"""
import io
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SMALI = os.path.join(REPO, "work", "saplay-decompiled", "smali",
                     "com", "saplay", "rpgm", "MainActivity.smali")

HEAD = ".method private openGamepadSettings()V"
CALL = "PksaSettingsDialog;->show"

NEW_METHOD = """.method private openGamepadSettings()V
    .locals 7

    .line 404
    iget-object v0, p0, Lcom/saplay/rpgm/MainActivity;->mGamepadConfig:Lcom/saplay/rpgm/gamepad/GamepadConfig;

    if-nez v0, :cond_0

    return-void

    .line 407
    :cond_0
    invoke-direct {p0}, Lcom/saplay/rpgm/MainActivity;->releaseStick()V

    const/4 v0, 0x1

    .line 408
    iput-boolean v0, p0, Lcom/saplay/rpgm/MainActivity;->mSettingsOpen:Z

    # PKSA: gear opens the re-themed settings sheet (docs/20, docs/21).
    # mSettingsOpen stays true until its dismiss listener clears it.
    invoke-static {p0}, Lcom/saplay/rpgm/PksaSettingsDialog;->show(Landroid/app/Activity;)V

    return-void
.end method"""


def main():
    if not os.path.exists(SMALI):
        sys.exit("missing %s (decompile the APK into work/saplay-decompiled first)" % SMALI)

    text = io.open(SMALI, encoding="utf-8").read()
    i = text.find(HEAD)
    if i < 0:
        sys.exit("method header not found - already renamed?")

    end = text.find("\n.end method", i)
    if end < 0:
        sys.exit("method terminator not found")

    body = text[i:end]
    if CALL in body:
        print("already patched, nothing to do")
        return

    out = text[:i] + NEW_METHOD + text[end + len("\n.end method"):]
    io.open(SMALI, "w", encoding="utf-8", newline="\n").write(out)
    print("patched openGamepadSettings -> PksaSettingsDialog (%d -> %d bytes)"
          % (len(text), len(out)))


if __name__ == "__main__":
    main()