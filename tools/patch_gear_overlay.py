"""Make the floating gear a first-class overlay instead of a pad sibling.

Why: the gear used to live inside the gamepad RelativeLayout together with the
on-screen keys. Two problems followed:

* Hiding every key ("hide all keys") left the gear paging in and out of the
  window damage region; dragging it painted nothing until some other window
  (the settings sheet) forced a full redraw.
* A software layer had been forced on the gear as a workaround. A software
  layer caches the whole view into a bitmap, and on this ROM the cached layer
  was not repositioned when the gear was translated, so the gear vanished
  outside the rectangle it was last drawn in.

This patch:
  1. drops the forced LAYER_TYPE_SOFTWARE (keep the normal hardware path),
  2. reparents the gear from the pad RelativeLayout to the activity root
     (mLayout), so pad visibility / hide-all can never clip or hide it.

Idempotent; `--check` verifies, `--revert` restores the pre-patch file.
"""
import io
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, "work", "saplay-decompiled", "smali", "com", "saplay",
                 "rpgm", "gamepad", "Gamepad.smali")
BACKUP = os.path.join(ROOT, "work", "patch-backups", "gear-overlay",
                      "Gamepad.smali")

MARK_LAYER = "PKSA: gear layer removed"
MARK_REPARENT = "PKSA: gear reparented to root"

OLD_LAYER = """\
    # PKSA: the gear stopped painting once moved away from its slot - a stale
    # hardware layer. Force software rendering so every frame redraws.
    const/4 v2, 0x1

    const/4 v3, 0x0

    invoke-virtual {v1, v2, v3}, Landroid/view/View;->setLayerType(ILandroid/graphics/Paint;)V
"""

NEW_LAYER = """\
    # PKSA: gear layer removed - a software layer caches the view into a
    # bitmap and the cache is not repositioned by setX/setY on this ROM.
    # PKSA: gear layer removed (marker)
"""

OLD_REPARENT = """\
    # PKSA: the gear stopped painting once dragged away from its original slot.
    # Let the layout paint outside its bounds and keep the gear on top.
    iget-object v1, v0, Lcom/saplay/rpgm/gamepad/Gamepad;->mGamepadLayout:Landroid/widget/RelativeLayout;

    const/4 v3, 0x0

    invoke-virtual {v1, v3}, Landroid/view/ViewGroup;->setClipChildren(Z)V

    invoke-virtual {v1, v3}, Landroid/view/ViewGroup;->setClipToPadding(Z)V

    iget-object v1, v0, Lcom/saplay/rpgm/gamepad/Gamepad;->mGear:Landroid/view/View;

    invoke-virtual {v1}, Landroid/view/View;->bringToFront()V
"""

NEW_REPARENT = """\
    # PKSA: gear reparented to root - it must not be a sibling of the pad
    # keys, otherwise hiding the pad changes what the window repaints.
    iget-object v1, v0, Lcom/saplay/rpgm/gamepad/Gamepad;->mGamepadLayout:Landroid/widget/RelativeLayout;

    const/4 v3, 0x0

    invoke-virtual {v1, v3}, Landroid/view/ViewGroup;->setClipChildren(Z)V

    invoke-virtual {v1, v3}, Landroid/view/ViewGroup;->setClipToPadding(Z)V

    iget-object v1, v0, Lcom/saplay/rpgm/gamepad/Gamepad;->mGear:Landroid/view/View;

    invoke-virtual {v1}, Landroid/view/View;->getLayoutParams()Landroid/view/ViewGroup$LayoutParams;

    move-result-object v3

    iget v4, v3, Landroid/view/ViewGroup$LayoutParams;->width:I

    iget v5, v3, Landroid/view/ViewGroup$LayoutParams;->height:I

    invoke-virtual {v1}, Landroid/view/View;->getParent()Landroid/view/ViewParent;

    move-result-object v3

    if-eqz v3, :cond_pksa_gear_unparent

    check-cast v3, Landroid/view/ViewGroup;

    invoke-virtual {v3, v1}, Landroid/view/ViewGroup;->removeView(Landroid/view/View;)V

    :cond_pksa_gear_unparent
    new-instance v3, Landroid/widget/RelativeLayout$LayoutParams;

    invoke-direct {v3, v4, v5}, Landroid/widget/RelativeLayout$LayoutParams;-><init>(II)V

    move-object/from16 v6, p2

    invoke-virtual {v6, v1, v3}, Landroid/view/ViewGroup;->addView(Landroid/view/View;Landroid/view/ViewGroup$LayoutParams;)V

    # PKSA: gear reparented to root (marker)
    invoke-virtual {v1}, Landroid/view/View;->bringToFront()V
"""

MARK_REGION = "PKSA: overlay region sync"

ANCHOR_MOVE = """\
    invoke-virtual {p1, p2}, Landroid/view/View;->setY(F)V

    :cond_3
    return v2"""

NEW_MOVE = """\
    invoke-virtual {p1, p2}, Landroid/view/View;->setY(F)V

    # PKSA: keep the SurfaceView hole in sync with the translated gear.
    invoke-direct {p0, p1}, Lcom/saplay/rpgm/gamepad/Gamepad;->pksaSyncOverlayRegion(Landroid/view/View;)V

    # PKSA: overlay region sync (marker)
    :cond_3
    return v2"""

ANCHOR_CLAMP = """\
    invoke-virtual {p1, v1}, Landroid/view/View;->setY(F)V

    .line 1363
    invoke-direct {p0, p1}, Lcom/saplay/rpgm/gamepad/Gamepad;->saveGearPosition(Landroid/view/View;)V"""

NEW_CLAMP = """\
    invoke-virtual {p1, v1}, Landroid/view/View;->setY(F)V

    # PKSA: keep the SurfaceView hole in sync with the translated gear.
    invoke-direct {p0, p1}, Lcom/saplay/rpgm/gamepad/Gamepad;->pksaSyncOverlayRegion(Landroid/view/View;)V

    .line 1363
    invoke-direct {p0, p1}, Lcom/saplay/rpgm/gamepad/Gamepad;->saveGearPosition(Landroid/view/View;)V"""

HELPER_METHOD = """\
.method private pksaSyncOverlayRegion(Landroid/view/View;)V
    .locals 2

    # The SDL SurfaceView punches a hole in this window. That hole is only
    # recomputed during a traversal, so a gear moved by translation alone is
    # culled by the compositor until something else forces a relayout. Ask
    # for the recompute on every position change.
    invoke-virtual {p1}, Landroid/view/View;->getParent()Landroid/view/ViewParent;

    move-result-object v0

    if-eqz v0, :cond_0

    check-cast v0, Landroid/view/ViewGroup;

    invoke-virtual {v0, p1}, Landroid/view/ViewGroup;->requestTransparentRegion(Landroid/view/View;)V

    :cond_0
    return-void
.end method

.method private onGearTap(Landroid/view/View;)V"""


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
    changed = False

    if MARK_REPARENT not in text:
        if OLD_REPARENT not in text:
            raise SystemExit("gear reparent anchor not found (already modified?)")
        text = text.replace(OLD_REPARENT, NEW_REPARENT, 1)
        changed = True

    if MARK_LAYER not in text:
        if OLD_LAYER not in text:
            raise SystemExit("software-layer block not found (already modified?)")
        text = text.replace(OLD_LAYER, NEW_LAYER, 1)
        changed = True

    if MARK_REGION not in text:
        if ANCHOR_MOVE not in text or ANCHOR_CLAMP not in text:
            raise SystemExit("overlay-region anchors not found (already modified?)")
        if ".method private onGearTap(Landroid/view/View;)V" not in text:
            raise SystemExit("onGearTap anchor not found (already modified?)")
        text = text.replace(ANCHOR_MOVE, NEW_MOVE, 1)
        text = text.replace(ANCHOR_CLAMP, NEW_CLAMP, 1)
        text = text.replace(".method private onGearTap(Landroid/view/View;)V",
                            HELPER_METHOD, 1)
        changed = True

    if not changed:
        print("gear overlay: already patched")
        return 0

    if not os.path.exists(BACKUP):
        parent = os.path.dirname(BACKUP)
        if parent and not os.path.isdir(parent):
            os.makedirs(parent)
        shutil.copy2(P, BACKUP)
    write_text(P, text)
    print("gear overlay: reparented gear + dropped software layer")
    return 0


def check():
    if not os.path.isfile(P):
        print("CHECK FAIL: missing " + P)
        return 1
    text = read_text(P)
    if MARK_REPARENT not in text:
        print("CHECK FAIL: gear is still inside the pad layout")
        return 1
    if MARK_LAYER not in text:
        print("CHECK FAIL: software layer still forced")
        return 1
    if MARK_REGION not in text:
        print("CHECK FAIL: overlay transparent-region sync missing")
        return 1
    print("CHECK OK: gear is a root overlay, no forced software layer, region synced")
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