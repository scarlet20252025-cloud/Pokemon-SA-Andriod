"""Idempotent immersive/fullscreen patch for the SAplay (mkxp-z) Android shell.

Why this exists / what it fixes
-------------------------------
Measured on vivo V1824A / Android 11: on a cold start the status bar stays
visible until the app is backgrounded and resumed.  Root cause is in the
decompiled shell, not in vivo's "is this a game" heuristics:

  SDLActivity.onCreate() calls setWindowStyle(false) at the end.  That method
  only posts a command to the main looper (sendCommand -> Handler.sendMessage),
  so it runs AFTER MainActivity.onCreate() -> applyFullscreen().  The command
  does:
      addFlags(FLAG_FORCE_NOT_FULLSCREEN)   # overrides FLAG_FULLSCREEN
      clearFlags(FLAG_FULLSCREEN)
      decorView.setSystemUiVisibility(LAYOUT_STABLE)  # legacy path
  With FLAG_FORCE_NOT_FULLSCREEN set, the window manager ignores FLAG_FULLSCREEN
  and the status bar comes back -- and it stays, because nothing re-applies
  after that message.  Home -> back calls onResume again, SDL does not post the
  command a second time, so the bar stays hidden.  That matches the symptom
  exactly.

This script makes MainActivity.smali call a small Java helper
(app-shell/src/com/saplay/rpgm/PksaImmersive.java, compiled into classes2.dex
by tools/build-standalone.ps1) that:
  * clears FLAG_FORCE_NOT_FULLSCREEN and sets FLAG_FULLSCREEN,
  * uses setDecorFitsSystemWindows(false) + WindowInsetsController.hide(...)
    on API 30+, legacy SYSTEM_UI_FLAG_IMMERSIVE_STICKY below that,
  * re-applies on the next looper turn (FIFO behind SDL's posted command) and
    again 300 ms / 1200 ms later, i.e. after the launch transition.

Additionally the script adds the AppTheme.Game style (windowFullscreen) so the
window is fullscreen from its very first frame, and the manifest points
DeployActivity/MainActivity at it (see app-shell/manifests/).

smali rules respected here
--------------------------
  * applyFullscreen() is private -> callers use invoke-direct, the helper call
    itself is invoke-static on a public class (no IllegalAccessError).
  * onWindowFocusChanged must call SDLActivity's implementation first; that is
    where SDL's native focus handling lives.
  * No new registers/locals are introduced (all snippets use .locals 0).

Usage
-----
    python tools/patch_immersive.py            # patch (idempotent)
    python tools/patch_immersive.py --check    # verify, no writes
    python tools/patch_immersive.py --revert   # restore pre-patch backups

The first patch run stores a pristine copy under work/patch-backups/ (NOT next to
the patched file: aapt2 refuses unknown files inside res/values/, so an in-tree
styles.xml.pksa-orig backup would break the apktool build).  A guaranteed
rollback is still "re-run apktool d"; --revert restores these backups.
"""
import io
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(ROOT, "work", "saplay-decompiled")
BACKUP_ROOT = os.path.join(ROOT, "work", "patch-backups")
SMALI = os.path.join(WORK, "smali", "com", "saplay", "rpgm", "MainActivity.smali")
STYLES = os.path.join(WORK, "res", "values", "styles.xml")

SMALI_MARK = "PksaImmersive;->apply(Landroid/app/Activity;)V"

TRAMPOLINE = """\
# PKSA: all immersive logic lives in com.saplay.rpgm.PksaImmersive (docs/13).
.method private applyFullscreen()V
    .locals 0

    invoke-static {p0}, Lcom/saplay/rpgm/PksaImmersive;->apply(Landroid/app/Activity;)V

    return-void
.end method
"""

FOCUS_METHOD = """\
# PKSA: author's onWindowFocusChanged (he already re-applies immersive mode and
# pushes the real screen size).  docs/13 documents why this must not be dropped.
.method public onWindowFocusChanged(Z)V
    .locals 0

    invoke-super {p0, p1}, Lorg/libsdl/app/SDLActivity;->onWindowFocusChanged(Z)V

    if-eqz p1, :cond_0

    invoke-direct {p0}, Lcom/saplay/rpgm/MainActivity;->applyFullscreen()V

    :cond_0
    if-eqz p1, :cond_1

    iget-boolean p1, p0, Lcom/saplay/rpgm/MainActivity;->mSizePushedOnFocus:Z

    if-nez p1, :cond_1

    const/4 p1, 0x1

    iput-boolean p1, p0, Lcom/saplay/rpgm/MainActivity;->mSizePushedOnFocus:Z

    invoke-direct {p0}, Lcom/saplay/rpgm/MainActivity;->pushRealScreenSize()V

    :cond_1
    return-void
.end method
"""

RESUME_METHOD = """\
# PKSA: re-apply immersive mode on every resume (docs/13).
.method protected onResume()V
    .locals 0

    invoke-super {p0}, Lorg/libsdl/app/SDLActivity;->onResume()V

    invoke-direct {p0}, Lcom/saplay/rpgm/MainActivity;->applyFullscreen()V

    return-void
.end method
"""

CONFIG_CALL = "    invoke-direct {p0}, Lcom/saplay/rpgm/MainActivity;->applyFullscreen()V"

CONFIG_METHOD = """\
# PKSA: kept alive by android:configChanges; re-apply immersive mode and push
# the new surface size after a rotation / split-screen resize (docs/13).
.method public onConfigurationChanged(Landroid/content/res/Configuration;)V
    .locals 0

    invoke-super {p0, p1}, Lorg/libsdl/app/SDLActivity;->onConfigurationChanged(Landroid/content/res/Configuration;)V

    invoke-direct {p0}, Lcom/saplay/rpgm/MainActivity;->applyFullscreen()V

%s    return-void
.end method
"""

# Accept whatever access/static flags the decompiler emitted. The old fixed
# "private onResume" style regex silently missed public/protected variants and
# then appended a duplicate method, which fails assembly.
APPLY_FULLSCREEN_RE = r"\.method[ \t]+(?:[a-z]+[ \t]+)*applyFullscreen\(\)V"
FOCUS_RE = r"\.method[ \t]+(?:[a-z]+[ \t]+)*onWindowFocusChanged\(Z\)V"
RESUME_RE = r"\.method[ \t]+(?:[a-z]+[ \t]+)*onResume\(\)V"
CONFIG_RE = (r"\.method[ \t]+(?:[a-z]+[ \t]+)*"
             r"onConfigurationChanged\(Landroid/content/res/Configuration;\)V")
SCHEDULE_RE = (r"\.method[ \t]+(?:[a-z]+[ \t]+)*"
               r"scheduleScreenSizePush\(\)V")
ONCREATE_RE = r"\.method[ \t]+(?:[a-z]+[ \t]+)*onCreate\(Landroid/os/Bundle;\)V"
MARK_CALL = ("    invoke-static {p0}, Lcom/saplay/rpgm/PksaImmersive;->"
             "markEngineStart(Landroid/app/Activity;)V")

GAME_STYLE = """\
    <style name="AppTheme.Game" parent="@android:style/Theme.Material.NoActionBar">
        <item name="android:windowFullscreen">true</item>
        <item name="android:windowNoTitle">true</item>
        <item name="android:windowBackground">#000000</item>
        <item name="android:colorBackground">#000000</item>
        <item name="android:windowLayoutInDisplayCutoutMode">shortEdges</item>
    </style>
"""


def read_text(path):
    with io.open(path, encoding="utf-8", newline="") as f:
        return f.read()


def write_text(path, text):
    with io.open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def newline_of(text):
    return "\r\n" if "\r\n" in text else "\n"


def backup_path(path):
    return os.path.join(BACKUP_ROOT, os.path.relpath(path, WORK))


def backup(path):
    """Keep a pristine copy outside the apktool tree (see module docstring)."""
    dst = backup_path(path)
    if not os.path.exists(dst):
        parent = os.path.dirname(dst)
        if parent and not os.path.isdir(parent):
            os.makedirs(parent)
        shutil.copy2(path, dst)
    # Clean up the in-tree backup written by the first version of this script:
    # aapt2 fails with "invalid file path" for any extra file in res/values/.
    legacy = path + ".pksa-orig"
    if os.path.exists(legacy):
        os.remove(legacy)


def find_method(text, signature_regex):
    """Return (start, end) offsets of a .method ... .end method block."""
    m = re.search(r"(?ms)^[ \t]*" + signature_regex + r"[ \t]*\r?\n.*?^[ \t]*\.end method[ \t]*\r?\n?",
                  text)
    return (m.start(), m.end()) if m else None


def method_body(text, signature_regex):
    span = find_method(text, signature_regex)
    return text[span[0]:span[1]] if span else ""


def append_method(text, method, nl):
    """Insert before `.end class` when present, else at EOF (smali usually has
    no `.end class`; appending after the last method is valid)."""
    block = method.replace("\n", nl)
    marker = re.search(r"(?m)^[ \t]*\.end class[ \t]*\r?\n?", text)
    if marker:
        return text[:marker.start()] + block + nl + text[marker.start():]
    return text.rstrip() + nl + nl + block


def patch_styles():
    if not os.path.isfile(STYLES):
        raise SystemExit("styles.xml not found: " + STYLES)
    text = read_text(STYLES)
    if 'name="AppTheme.Game"' in text:
        return ["styles: already patched"]
    backup(STYLES)
    nl = newline_of(text)
    block = GAME_STYLE.replace("\n", nl)
    if "</resources>" not in text:
        raise SystemExit("styles.xml has no </resources>: " + STYLES)
    text = text.replace("</resources>", block + "</resources>", 1)
    write_text(STYLES, text)
    return ["styles: added AppTheme.Game"]


def patch_smali():
    if not os.path.isfile(SMALI):
        raise SystemExit("MainActivity.smali not found: " + SMALI)
    text = read_text(SMALI)
    orig = text
    nl = newline_of(text)
    notes = []

    # 1) applyFullscreen -> trampoline (replace whole method, keep it private).
    span = find_method(text, APPLY_FULLSCREEN_RE)
    if not span:
        raise SystemExit("applyFullscreen() not found in " + SMALI)
    body = text[span[0]:span[1]]
    if SMALI_MARK in body:
        notes.append("applyFullscreen: already trampolined")
    else:
        text = text[:span[0]] + TRAMPOLINE.replace("\n", nl) + text[span[1]:]
        notes.append("applyFullscreen: -> PksaImmersive.apply()")

    # 1b) MainActivity.onCreate: arm the fd-attempt flag exactly when a real
    #     engine start happens. Doing it in DeployActivity's fast path would
    #     arm a flag that an already-running engine never clears (launcher icon
    #     while the game is in the background -> next cold start copies 1 GB).
    span = find_method(text, ONCREATE_RE)
    if not span:
        notes.append("onCreate: NOT FOUND (fd arm stays on the deploy path)")
    else:
        body = text[span[0]:span[1]]
        if "markEngineStart" in body:
            notes.append("onCreate: fd arm already present")
        else:
            m = re.search(r"(?m)^[ \t]*\.locals[ \t]+\d+[ \t]*\r?\n", body)
            if not m:
                raise SystemExit("onCreate has no .locals line; refusing to patch")
            at = span[0] + m.end()
            text = text[:at] + MARK_CALL.replace("\n", nl) + nl + text[at:]
            notes.append("onCreate: arm fd attempt before engine start")

    # 2) onWindowFocusChanged: the author's version already re-applies immersive
    #    mode; make sure it is present and keep its mSizePushedOnFocus logic.
    sig = FOCUS_RE
    body = method_body(text, sig)
    if not body:
        text = append_method(text, FOCUS_METHOD, nl)
        notes.append("onWindowFocusChanged: restored (author version)")
    elif "mSizePushedOnFocus" not in body:
        span = find_method(text, sig)
        text = text[:span[0]] + FOCUS_METHOD.replace("\n", nl) + text[span[1]:]
        notes.append("onWindowFocusChanged: replaced by author version")
    elif "applyFullscreen" not in body:
        anchor = ("invoke-super {p0, p1}, Lorg/libsdl/app/SDLActivity;->"
                  "onWindowFocusChanged(Z)V")
        if anchor not in body:
            raise SystemExit("onWindowFocusChanged has no super call; refusing to patch")
        patched = body.replace(
            anchor,
            anchor + nl + nl +
            "    if-eqz p1, :pksa_focus_skip" + nl + nl +
            "    invoke-direct {p0}, Lcom/saplay/rpgm/MainActivity;->applyFullscreen()V" +
            nl + nl + "    :pksa_focus_skip", 1)
        span = find_method(text, sig)
        text = text[:span[0]] + patched + text[span[1]:]
        notes.append("onWindowFocusChanged: added applyFullscreen call")
    else:
        notes.append("onWindowFocusChanged: already patched")

    # 3) onResume: create if missing, repair invoke-virtual, or add the call.
    sig = RESUME_RE
    body = method_body(text, sig)
    if not body:
        text = append_method(text, RESUME_METHOD, nl)
        notes.append("onResume: added")
    else:
        fixed = body.replace(
            "invoke-virtual {p0}, Lcom/saplay/rpgm/MainActivity;->applyFullscreen()V",
            "invoke-direct {p0}, Lcom/saplay/rpgm/MainActivity;->applyFullscreen()V")
        if "applyFullscreen" not in fixed:
            # Insert right before the closing return-void of this method.
            idx = fixed.rfind("    return-void")
            if idx < 0:
                raise SystemExit("onResume has no return-void; refusing to patch")
            fixed = fixed[:idx] + CONFIG_CALL + nl + nl + fixed[idx:]
            notes.append("onResume: added applyFullscreen call")
        elif fixed != body:
            notes.append("onResume: invoke-virtual -> invoke-direct")
        else:
            notes.append("onResume: already patched")
        if fixed != body:
            span = find_method(text, sig)
            text = text[:span[0]] + fixed + text[span[1]:]

    # 4) onConfigurationChanged: re-apply after rotation (configChanges keeps the
    #    activity alive, so onResume/onCreate do not run again).
    sig = CONFIG_RE
    body = method_body(text, sig)
    if not body:
        schedule = ""
        if find_method(text, SCHEDULE_RE):
            schedule = ("    invoke-direct {p0}, Lcom/saplay/rpgm/MainActivity;->"
                        "scheduleScreenSizePush()V" + nl + nl)
        text = append_method(text, CONFIG_METHOD % schedule, nl)
        notes.append("onConfigurationChanged: added (rotation/split-screen re-hide)")
    elif "applyFullscreen" in body:
        notes.append("onConfigurationChanged: already patched")
    else:
        anchor = ("invoke-super {p0, p1}, Lorg/libsdl/app/SDLActivity;->"
                  "onConfigurationChanged(Landroid/content/res/Configuration;)V")
        if anchor not in body:
            notes.append("onConfigurationChanged: super call not found (skipped)")
        else:
            patched = body.replace(anchor, anchor + nl + nl + CONFIG_CALL, 1)
            span = find_method(text, sig)
            text = text[:span[0]] + patched + text[span[1]:]
            notes.append("onConfigurationChanged: added applyFullscreen call")

    if text != orig:
        backup(SMALI)
        write_text(SMALI, text)
    return notes


def check():
    problems = []
    if not os.path.isfile(STYLES) or 'name="AppTheme.Game"' not in read_text(STYLES):
        problems.append("styles.xml: AppTheme.Game missing")
    if not os.path.isfile(SMALI):
        problems.append("MainActivity.smali missing")
    else:
        text = read_text(SMALI)
        if SMALI_MARK not in method_body(text, APPLY_FULLSCREEN_RE):
            problems.append("applyFullscreen is not trampolined to PksaImmersive")
        if "applyFullscreen" not in method_body(text, FOCUS_RE):
            problems.append("onWindowFocusChanged does not re-apply")
        if "mSizePushedOnFocus" not in method_body(text, FOCUS_RE):
            problems.append("onWindowFocusChanged lost the author's mSizePushedOnFocus logic")
        if "markEngineStart" not in method_body(text, ONCREATE_RE):
            problems.append("onCreate does not arm the fd attempt")
        if "applyFullscreen" not in method_body(text, RESUME_RE):
            problems.append("onResume does not re-apply")
        if "applyFullscreen" not in method_body(text, CONFIG_RE):
            problems.append("onConfigurationChanged does not re-apply")
        if re.search(r"invoke-virtual \{p0\}, Lcom/saplay/rpgm/MainActivity;->applyFullscreen", text):
            problems.append("applyFullscreen called with invoke-virtual (private method)")
    for p in problems:
        print("CHECK FAIL: " + p)
    if not problems:
        print("CHECK OK: immersive patch in place")
    return 0 if not problems else 1


def revert():
    restored = []
    for path in (SMALI, STYLES):
        bak = backup_path(path)
        if os.path.exists(bak):
            shutil.copy2(bak, path)
            restored.append(os.path.relpath(path, ROOT))
        else:
            print("no backup: " + os.path.relpath(path, ROOT)
                  + " (re-run apktool d for a pristine tree)")
    print("reverted: " + (", ".join(restored) if restored else "nothing"))


def main(argv):
    if "--check" in argv:
        return check()
    if "--revert" in argv:
        revert()
        return 0
    for line in patch_styles():
        print(line)
    for line in patch_smali():
        print(line)
    if check() != 0:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))