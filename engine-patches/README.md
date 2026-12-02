# engine-patches — SAplay drop-in 契约补丁集

对 submodule `engine/mkxp-z-android-reworked`（上游 BookerRues9/mkxp-z-android-reworked，
钉住 commit `a36f0d6d77dc84bd531f5c4ce2a88a15337e1e3f`）的**覆盖文件式**补丁。

## 用法

```bash
git submodule update --init --depth 1
engine-patches/apply-patches.sh                 # 默认 o2：只打契约补丁
engine-patches/apply-patches.sh --opt=o3lto     # 追加 -O3 + ThinLTO 的 Application.mk
engine-patches/apply-patches.sh --engine-dir=/path/to/checkout   # 本地实验用
```

**幂等**：覆盖式 cp，重跑任意次结果逐字节相同；不依赖 `patch` 的 fuzz/反向检测。
CI（`.github/workflows/engine.yml`）在 `get_deps.sh` 之后、`make_xxd.sh`/ndk-build 之前调用。
注意：overlay 只加不删——本地从 `o3lto` 切回 `o2` 需先
`git -C engine/mkxp-z-android-reworked checkout -- app/jni/Application.mk`
（CI 每次 fresh checkout，无此问题）。overlay 文件一律 LF 行尾（Linux make 不容 CRLF）。

## 内容

| 覆盖文件 | 作用 |
|---|---|
| `files/app/jni/mkxp-z/binding/android-binding.cpp` | 唯一 JNI 导出 `Java_com_hatkid_mkxpz_MainActivity_nativeRequestQuit` → `Java_com_saplay_rpgm_MainActivity_nativeRequestQuit`（SAplay 壳包名 `com.saplay.rpgm`）。其余逐字节同上游 |
| `files/app/jni/mkxp-z/src/filesystem/filesystem.{cpp,h}`、`src/config.{cpp,h}`、`src/sharedstate.cpp`、`src/main.cpp`、`src/zipassetio.h`（新增） | **磁盘持久化 pathCache**（clean-room，非 SAplay 私有格式）：首启全量扫描后把 lower→mixed 映射写到游戏目录**父目录**的 `.mkxp_pathcache.bin`（magic+version+stamp+length-prefixed 条目），热启动校验 stamp（挂载序 + 各目录**排序后条目名列表**摘要 + 文件数 + 归档 mtime/size，readdir d_type 读取、不依赖目录 mtime）命中即跳过 4.6 万文件全量 stat。**运行时数据排除**（v2，MuMu 实测修复）：`Save/`、`截图/` 目录与 `errorlog*.txt`、`*.log` 文件不计入 stamp/文件数（仍进缓存映射）——RPG Maker 每靴写存档/截图/日志，若计入会永久 stale；游戏数据增删改名仍失效。配置项 `pathCacheDisk`（默认 true，mkxp.json 可关，与 `pathCache` 独立）；父目录不可写/损坏/stale 自动回退全量重建；`allowSymlinks` 时禁用磁盘缓存。logcat tag `mkxp`：`pathCache: loaded N entries from disk` / `pathCache: disk cache stale or missing, rescanning`。**docs/12 追加**：`zipMountIo`（默认 false）经 `zipassetio.h` 的 `PHYSFS_Io` 用 `pread(fd, …, offset+pos)` 直读 APK 内 `assets/game.zip`，不再复制 993MB；虚拟 mount 的 pathCache stamp 用 APK size+mtime 指纹；mount 失败/初始化前崩溃会把 `files/game/.pksa_fd_attempt` 留在盘上，供壳下次回退复制；引擎在 `SharedState` 初始化结束才删除该标记（详见 docs/12） |
| `files-o3lto/app/jni/Application.mk` | 仅 `--opt=o3lto` 应用：`-O2`→`-O3`，`APP_CFLAGS`/`APP_LDFLAGS` 加 `-flto=thin`；其余（release/c++_static/16KB 对齐）保持上游 |

另有 **`enable-webp.sh`**（非 overlay 文件，CI 在 `get_deps.sh` 之后单独调用）：
把 get_deps 克隆出来的 `SDL2_image/Android.mk` 的 `SUPPORT_WEBP ?= false` 翻成
`true`，并按 SDL_image release-2.8.12 `.gitmodules` 钉住的 fork/tag
（`libsdl-org/libwebp` `1.0.3-SDL`）克隆 libwebp 到 `SDL2_image/external/libwebp`，
再注释掉 libwebp `Android.mk` 里会缺 png/jpeg 头文件的 `imageio` include。
只动 get_deps 克隆目录（gitignored 依赖），**不碰 submodule 跟踪文件**。
原因与取证见 `docs/10-体积压缩.md`：SAplay 库存 `libSDL2_image.so` 的
`IMG_*WEBP` 导出是 stub（stb_image-only，264,848 B，无 libwebp 代码），
slim 包的 WebP 素材必须靠自编 `libSDL2_image.so`（CI artifact 已含）解码。

## 为什么契约补丁只有这一处

取证与脚本扫描结论（详见 `docs/06-B线自编引擎.md`）：

- SAplay 壳 `MainActivity` **没有任何自有 native 声明**；Java→native 全走
  `libSDL2.so` 的 `Java_org_libsdl_app_SDLActivity_*`（保留 SAplay 原版 libSDL2.so）。
  SAplay 的 `libmkxp-z.so` 本身**零 `Java_*` 导出、无 JNI_OnLoad/RegisterNatives**。
- native→Java 回调（`getSystemLanguage`/`hasVibrator`/`vibrate`/`vibrateStop`/
  `inMultiWindow`/静态 `GAME_PATH`）上游与 SAplay 壳**签名逐一对上**，无需改。
- `httpFetch(String)` 是 SAplay 引擎 HTTPLite 的**内部实现**；上游 HTTPLite 为 native
  实现（socket+OpenSSL），Ruby 层 API 与返回结构（`{status,body,headers}` Hash）与
  游戏脚本用法（`ret[:status]`/`ret[:body]`）一致 → 不需要接 Java httpFetch。
- `Android.bridge(String,byte[])` 仅 OneShot 兼容层使用；宝可梦SA 脚本里的 `.bridge`
  全是 `tile.bridge`/`$PokemonGlobal.bridge` 游戏逻辑，与 JNI 无关 → 保留上游实现
  （SAplay 壳无 bridge 方法时上游已走 mID==NULL 安全分支）。
- `saplayOpenUrl` / `pressex?` / `FileInt` / `WIRED`：脚本未调用引擎侧对应 API
  （`pressex?` 为脚本自定义谓词）→ 不加绑定。

## 上游 bump 后如何再生成 overlay

```bash
git -C engine/mkxp-z-android-reworked fetch --depth 1 origin <new-commit>
git -C engine/mkxp-z-android-reworked checkout --detach <new-commit>
# 契约 overlay：对新上游文件重放唯一改名
sed 's/Java_com_hatkid_mkxpz_MainActivity_nativeRequestQuit/Java_com_saplay_rpgm_MainActivity_nativeRequestQuit/' \
  engine/mkxp-z-android-reworked/app/jni/mkxp-z/binding/android-binding.cpp \
  > engine-patches/files/app/jni/mkxp-z/binding/android-binding.cpp
# o3lto overlay：对新的 Application.mk 重放 -O3/-flto=thin 两处编辑
# 然后更新 apply-patches.sh 的 BASE_COMMIT 与 .gitmodules 钉住的 commit
```
