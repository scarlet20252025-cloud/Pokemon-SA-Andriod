# mkxp-z Android - ndk-build application settings
# SAplay drop-in variant: -O3 + ThinLTO (opt-in via apply-patches.sh --opt=o3lto).
# Base: upstream a36f0d6 Application.mk (already -O2 / release / c++_static).
#
# All four Android ABIs are built. 32-bit ABIs target Android 4.4 (API 19),
# 64-bit ABIs are automatically raised to API 21 by the NDK (first release
# with 64-bit support). CI overrides APP_ABI=arm64-v8a on the ndk-build line.
APP_ABI      := armeabi-v7a arm64-v8a x86 x86_64
APP_PLATFORM := android-19

# Release optimizations (was "debug" before, which disabled all optimizations)
APP_OPTIM := release

# Static libc++: every .so we ship is built by us, so all of them are
# 16 KB aligned. (The prebuilt libc++_shared.so of NDK r25 is not.)
APP_STL      := c++_static
APP_CPPFLAGS := -std=c++14 -frtti -fexceptions
APP_CFLAGS   := -O3 -fno-strict-aliasing -ffunction-sections -fdata-sections -flto=thin

# 16 KB page size support (Android 15+ devices with 16 KB pages).
# NDK r25 does not do this by default, so force 16 KB ELF segment alignment.
# -flto=thin must also reach the link step (ndk-build links with clang).
APP_LDFLAGS := -Wl,-z,max-page-size=16384 -Wl,--gc-sections -flto=thin
