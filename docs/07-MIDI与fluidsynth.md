# 07 — MIDI 与 fluidsynth（2026-12-01）

## 问题

SAplay 的 `libmkxp-z.so` 启动时 `dlopen("libfluidsynth.so.3")` 失败 →
`Failed to load libfluidsynth.so.3. Midi playback is disabled.` → 所有 .mid BGM 无声。

普查（work/game.zip 中央目录）：`Audio/BGM` 263 条，其中 **23 条 .mid 且无同名 ogg/mp3/wav**
（Battle Champion / Battle Elite / Battle Frontier / Battle Gym Leader / Cedolan City 等战斗与城市曲）→
缺口是真实可闻的，不是边角。`Audio/SE` 无 mid。

## 引擎侧事实（reworked 源码取证）

- `src/audio/sharedmidistate.h`：只设 gain/sample-rate/chorus/reverb，**不设 audio-driver**；
  `fluid_synth_sfload` 加载 `mkxp.json` 的 soundFont（游戏自带 soundfont.sf2）。
- mkxp-z 音频扩展名序 **mid 优先于 ogg**（B 线取证）→ 若走 mid→ogg 离线转换必须删原 .mid，否则不生效。
  本方案选择原生 fluidsynth，数据零改动，加密/明文两变体都受益。

## 官方预编译包评估（否决原因留档）

FluidSynth v2.6.3 release 有 `fluidsynth-v2.6.3-android24.zip`（含 arm64-v8a 全套 .so）。
- SONAME 为 **libfluidsynth.so（无版本后缀）**；Android dlopen 按文件名找库 → 需把文件改名为
  `libfluidsynth.so.3` 再进 APK（`tools/prep-fluidsynth-libs.py` 按 SONAME staging）。
- 依赖链：libsndfile/libogg/libvorbis*/libFLAC/libopus/liboboe + **libc++_shared.so**。
- 符号核对：libfluidsynth 的 C++ UND 74 个，对 SAplay 自带 libc++_shared 缺 **1 个真缺口**
  `std::__ndk1::basic_stringbuf<...>::str() const`（LLVM 18+ 新增）；`__cxa_atexit/__cxa_finalize`
  由 Bionic libc 提供，不算缺口。换更新 libc++_shared 又涉及与 SAplay 旧库混用的兼容性赌注 → 否决。

## 选定方案：CI 自编 c++_static fluidsynth

`.github/workflows/fluidsynth.yml`：ubuntu + runner 自带 NDK（`ANDROID_NDK_LATEST_HOME`）cmake 交叉：
`ANDROID_STL=c++_static`、`enable-libsndfile=off`（SF2 加载是 fluidsynth 内置，游戏只有 .sf2）、
`enable-opensles=on`、`enable-oboe=off`、其余驱动 off。fluidsynth 2.6 的 CMake **无 glib 依赖**
（子代理原先"glib 交叉链太重"的判断针对的是旧版/ meson 假设，CMake 路线不存在该问题）。
产物门禁：`llvm-readelf -d` 不得出现 `libc++_shared` NEEDED。artifact 文件名即 `libfluidsynth.so.3`。
依赖只剩系统库（libOpenSLES/libandroid/liblog/libm/libc/libdl）→ 与 SAplay 的 libc++ 零冲突。

## 注入方式

- 已构建 APK 免重建：`tools/inject-libs.ps1 -Apk … -LibDir <含 lib/arm64-v8a 的目录> -Out …`
  （jar --update 单一写者重写 → zipalign → apksigner；.NET Update/python append 会毁大 zip，见 docs/04）。
- 全新构建：`build-standalone.ps1 -ExtraLibDir <同上>`（[5c] 步 jar 注入）。

## 本机网络坑

curl.exe（schannel）下载 GitHub release 资产报 `curl: (35) SSL/TLS handshake failed`；
`Invoke-WebRequest -UseBasicParsing` 同 URL 成功。git 仍需 `-c http.version=HTTP/1.1`。

## 坑：Android 安装器只解压 `.so` 后缀（2026-12-01 17:3x 实测）

`lib/arm64-v8a/libfluidsynth.so.3` 进 APK 后**不会被 PackageManager 解压**（NativeLibraryHelper
只认 `.so` 结尾）→ 装机后 nativeLibraryDir 里没有它，dlopen 仍失败（logcat 照旧报 disabled）。
解法（不改引擎二进制、不改引擎源码）：
- 文件名叫 `libfluidsynth.so`（可被解压）；
- CI 链接旗标 `-Wl,-soname,libfluidsynth.so.3` 把 **SONAME** 设成引擎 dlopen 的名字；
- `DeployActivity` static 块 `System.loadLibrary("fluidsynth")` 预加载 →
  linker 的 dlopen("libfluidsynth.so.3") 按 **已加载库的 SONAME** 命中 → 成功。
门禁同时验 SONAME 与无 libc++_shared NEEDED。

### 第二、三跑补坑（CI 46617808827 失败 → 46618438788 绿）

- `CMAKE_SHARED_LINKER_FLAGS` 的 `-Wl,-soname` 被 fluidsynth 自己的 target 属性覆盖 → 改用
  **patchelf --set-soname**（apt 装，CI +20s）。
- 默认 `enable-openmp=on` 引入 **libomp.so**（Android 系统/SAplay 壳都没有）→ `-Denable-openmp=off`；
  门禁加「NEEDED 只允许系统库」黑名单（libomp/libsndfile/liboboe/libogg/libvorbis/libFLAC/libopus）。
- 最终 NEEDED：libm/liblog/libOpenSLES/libdl/libc，SONAME=libfluidsynth.so.3，10.3MB（c++_static）。

## 验收标准

MuMu 装机后 logcat **不再出现** `Failed to load libfluidsynth.so.3`；进游戏后 mid 曲目可闻
（自动化只验到加载层；听感验收留给人工）。
