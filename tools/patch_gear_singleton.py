"""Keep exactly one floating gear when the pad is rebuilt.

After the gear is reparented to the activity root (patch_gear_overlay.py) it is
no longer removed together with the gamepad layout. Gamepad.reload() inflates a
new pad and a new gear, so the previous gear stayed on screen at its old spot -
two floating balls, one of them frozen.

This patch tags the gear and, at the start of every attachTo(), removes any
tagged gear left from the previous attach before the new one is added. Both
operations live in tiny helper methods so attachTo's registers keep their
original types (inline const-string/setTag made ART's verifier reject the whole
method with a register-type Conflict).

Idempotent; `--check` / `--revert` supported.
"""
import io
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, "work", "saplay-decompiled", "smali", "com", "saplay",
                 "rpgm", "gamepad", "Gamepad.smali")
BACKUP = os.path.join(ROOT, "work", "patch-backups", "gear-singleton",
                      "Gamepad.smali")

MARK = "PKSA: single gear"

ANCHOR_CLEAN = """\
    move-object/from16 v3, p2

    .line 202
    invoke-virtual {v1, v2, v3}, Landroid/view/LayoutInflater;->inflate(ILandroid/view/ViewGroup;)Landroid/view/View;"""

NEW_CLEAN = """\
    move-object/from16 v3, p2

    # PKSA: single gear - drop the one left by a previous attach/reload.
    invoke-direct {v0, v3}, Lcom/saplay/rpgm/gamepad/Gamepad;->pksaDropStaleGear(Landroid/view/ViewGroup;)V

    .line 202
    invoke-virtual {v1, v2, v3}, Landroid/view/LayoutInflater;->inflate(ILandroid/view/ViewGroup;)Landroid/view/View;"""

ANCHOR_TAG = """\
    invoke-virtual {v6, v1, v3}, Landroid/view/ViewGroup;->addView(Landroid/view/View;Landroid/view/ViewGroup$LayoutParams;)V

    # PKSA: gear reparented to root (marker)"""

NEW_TAG = """\
    invoke-virtual {v6, v1, v3}, Landroid/view/ViewGroup;->addView(Landroid/view/View;Landroid/view/ViewGroup$LayoutParams;)V

    invoke-direct {v0, v1}, Lcom/saplay/rpgm/gamepad/Gamepad;->pksaTagGear(Landroid/view/View;)V

    # PKSA: gear reparented to root (marker)"""

HELPERS = """\
.method private pksaDropStaleGear(Landroid/view/ViewGroup;)V
    .locals 3

    const-string v0, "pksa_gear"

    invoke-virtual {p1, v0}, Landroid/view/ViewGroup;->findViewWithTag(Ljava/lang/Object;)Landroid/view/View;

    move-result-object v0

    if-eqz v0, :cond_0

    invoke-virtual {v0}, Landroid/view/View;->getParent()Landroid/view/ViewParent;

    move-result-object v1

    if-eqz v1, :cond_0

    check-cast v1, Landroid/view/ViewGroup;

    invoke-virtual {v1, v0}, Landroid/view/ViewGroup;->removeView(Landroid/view/View;)V

    :cond_0
    return-void
.end method

.method private pksaTagGear(Landroid/view/View;)V
    .locals 1

    const-string v0, "pksa_gear"

    invoke-virtual {p1, v0}, Landroid/view/View;->setTag(Ljava/lang/Object;)V

    return-void
.end method

.method public attachTo(Landroid/content/Context;Landroid/view/ViewGroup;)V"""

ANCHOR_ATTACH = ".method public attachTo(Landroid/content/Context;Landroid/view/ViewGroup;)V"


def read_text(path):
    with io.open(path, encoding="utf-8", newline="") as f:
        return f.read()


def write_text(path, text):
    with io.open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def patch():
    if not os.path.isfile(P):
        raise SystemExit("Gamepad.smali not found: " + P)
    text = read_text(P)
    if MARK in text:
        print("gear singleton: already patched")
        return 0

    if ANCHOR_CLEAN not in text:
        raise SystemExit("attachTo inflate anchor not found")
    if ANCHOR_TAG not in text:
        raise SystemExit("gear reparent anchor not found (run patch_gear_overlay.py first)")
    if ANCHOR_ATTACH not in text:
        raise SystemExit("attachTo anchor not found")

    text = text.replace(ANCHOR_CLEAN, NEW_CLEAN, 1)
    text = text.replace(ANCHOR_TAG, NEW_TAG, 1)
    text = text.replace(ANCHOR_ATTACH, HELPERS, 1)

    if not os.path.exists(BACKUP):
        parent = os.path.dirname(BACKUP)
        if parent and not os.path.isdir(parent):
            os.makedirs(parent)
        shutil.copy2(P, BACKUP)
    write_text(P, text)
    print("gear singleton: stale gear removed on re-attach, new gear tagged")
    return 0


def check():
    if not os.path.isfile(P):
        print("CHECK FAIL: missing " + P)
        return 1
    text = read_text(P)
    if "pksaDropStaleGear" not in text or "pksaTagGear" not in text:
        print("CHECK FAIL: single-gear helpers missing")
        return 1
    print("CHECK OK: single-gear helpers present")
    return 0


def revert():
    if not os.path.exists(BACKUP):
        print("no backup: " + os.path.relpath(BACKUP, ROOT))
        return 1
    shutil.copy2(BACKUP, P)
    print("reverted: " + os.path.relpath(P, ROOT))
    return 0


def main(argv):
    if "--check" in argv:
        return check()
    if "--revert" in argv:
        return revert()
    return patch()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))