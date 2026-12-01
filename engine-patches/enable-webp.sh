#!/usr/bin/env bash
# enable-webp.sh — turn on WebP support in the CI-built SDL2_image (B-line).
#
# Runs AFTER get_deps.sh and BEFORE ndk-build. Touches NO submodule-tracked
# file: app/jni/SDL2_image/ is a get_deps.sh clone (gitignored dependency dir),
# and the libwebp clone lands inside it. Idempotent (safe to re-run).
#
# Why: SAplay's stock libSDL2_image.so (264,848 B) exports IMG_*WEBP names but
# contains zero libwebp code (stb_image-only build, SUPPORT_WEBP=false) — the
# WEBP loaders are stubs. The slim zip (PNG->WebP lossless) therefore needs a
# self-built libSDL2_image.so injected alongside libmkxp-z.so/libruby.so.
# Upstream SDL2_image release-2.8.12 Android.mk gates webp behind
# SUPPORT_WEBP ?= false + external/libwebp; we flip the default and clone the
# exact libwebp fork/tag pinned by SDL_image's own .gitmodules (1.0.3-SDL).
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
ENGINE="${ENGINE_DIR:-$ROOT/engine/mkxp-z-android-reworked}"
IMG="$ENGINE/app/jni/SDL2_image"
WEBP_REPO="https://github.com/libsdl-org/libwebp"
WEBP_TAG="1.0.3-SDL"   # pinned by SDL_image release-2.8.12 .gitmodules

[ -f "$IMG/Android.mk" ] || { echo "SDL2_image missing at $IMG — run get_deps.sh first" >&2; exit 1; }

# 1. libwebp source where SDL2_image/Android.mk expects it (WEBP_LIBRARY_PATH).
if [ ! -d "$IMG/external/libwebp/src" ]; then
  echo "Cloning libwebp $WEBP_TAG ..."
  git clone -q -c advice.detachedHead=false --single-branch --depth 1 \
    -b "$WEBP_TAG" "$WEBP_REPO" "$IMG/external/libwebp"
fi

# 2. SUPPORT_WEBP default false -> true (adds -DLOAD_WEBP, static webp+webpdemux).
sed -i 's/^SUPPORT_WEBP ?= false/SUPPORT_WEBP ?= true/' "$IMG/Android.mk"
grep -q '^SUPPORT_WEBP ?= true' "$IMG/Android.mk"

# 3. libwebp 1.0.3-SDL Android.mk still includes imageio/Android.mk, whose
#    imagedec module #includes <png.h>/<jpeg.h> without those header paths —
#    it exists only for libwebp's example tools and would break ndk-build.
#    Comment it out (examples/Android.mk is already commented out upstream).
sed -i 's|^include $(WEBP_SRC_PATH)/imageio/Android.mk|# disabled by enable-webp.sh: &|' \
  "$IMG/external/libwebp/Android.mk"

echo "webp enabled: SUPPORT_WEBP=true, libwebp $WEBP_TAG at $IMG/external/libwebp"