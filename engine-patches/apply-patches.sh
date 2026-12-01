#!/usr/bin/env bash
# apply-patches.sh — idempotent overlay applier for the SAplay drop-in engine.
#
#   engine-patches/apply-patches.sh [--opt=o2|o3lto] [--engine-dir=PATH]
#
# Form: full-file overlays (not unified diffs), so re-running is always safe:
# every run copies the same bytes over the same targets. Default engine dir is
# <repo>/engine/mkxp-z-android-reworked (the git submodule pinned in .gitmodules).
#
#   --opt=o2     (default) contract overlay only; upstream Application.mk already
#                ships -O2 / APP_OPTIM=release / c++_static / 16 KB alignment.
#   --opt=o3lto  additionally overlays Application.mk with -O3 + ThinLTO.
#
# Overlay base commit: a36f0d6d77dc84bd531f5c4ce2a88a15337e1e3f (upstream main,
# 2026-11-29). If the submodule HEAD differs, the script warns but proceeds —
# re-diff the overlays before trusting the result (see README.md).
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
ENGINE="$ROOT/engine/mkxp-z-android-reworked"
BASE_COMMIT=a36f0d6d77dc84bd531f5c4ce2a88a15337e1e3f
OPT=o2

for arg in "$@"; do
  case "$arg" in
    --opt=*)        OPT="${arg#--opt=}" ;;
    --engine-dir=*) ENGINE="${arg#--engine-dir=}" ;;
    *) echo "unknown argument: $arg" >&2; exit 2 ;;
  esac
done
case "$OPT" in o2|o3lto) ;; *) echo "--opt must be o2 or o3lto" >&2; exit 2 ;; esac

if [ ! -f "$ENGINE/app/jni/Android.mk" ]; then
  echo "engine checkout missing at $ENGINE — run: git submodule update --init --depth 1" >&2
  exit 1
fi
head_commit="$(git -C "$ENGINE" rev-parse HEAD 2>/dev/null || echo unknown)"
if [ "$head_commit" != "$BASE_COMMIT" ]; then
  echo "WARNING: engine HEAD $head_commit != overlay base $BASE_COMMIT; re-diff overlays (README.md)" >&2
fi

apply_dir() { # <overlay root>
  local src="$1"
  [ -d "$src" ] || return 0
  while IFS= read -r -d '' f; do
    local rel="${f#./}"
    mkdir -p "$ENGINE/$(dirname "$rel")"
    cp "$src/$rel" "$ENGINE/$rel"
    echo "overlay: $rel"
  done < <(cd "$src" && find . -type f -print0)
}

apply_dir "$HERE/files"
if [ "$OPT" = o3lto ]; then
  apply_dir "$HERE/files-o3lto"
fi

# Contract sanity: the JNI export must carry the SAplay shell package name.
grep -q 'Java_com_saplay_rpgm_MainActivity_nativeRequestQuit' \
  "$ENGINE/app/jni/mkxp-z/binding/android-binding.cpp"
echo "patches applied (opt=$OPT, engine=$ENGINE)"
