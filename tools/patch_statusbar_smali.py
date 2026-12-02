"""DEPRECATED shim -> tools/patch_immersive.py.

The old version of this file appended an onWindowFocusChanged() that called the
private applyFullscreen() with invoke-virtual, which fails dex verification
(IllegalAccessError) and was also applied too early to beat SDL's posted
setWindowStyle(false).  It is kept only so old build notes/commands keep
working; the real patch (and its --check/--revert) lives in patch_immersive.py.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from patch_immersive import main  # noqa: E402

if __name__ == "__main__":
    print("patch_statusbar_smali.py is deprecated, forwarding to patch_immersive.py")
    sys.exit(main(sys.argv[1:]))