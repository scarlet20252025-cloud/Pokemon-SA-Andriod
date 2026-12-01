# SAplay APK 取证报告

证据目录：`E:\Games\宝可梦SA2.3\_probe\saplay-apk\`（提取的 .so/dex/manifest/arsc、public_key_b64.txt、probe*.ps1）

## 1. 引擎判定：mkxp-z 私有 fork，非 JoiPlay
- lib/ 仅 **arm64-v8a**，8 个 .so：libmkxp-z.so 13,528,816 / libruby.so 12,202,608 / libSDL2.so 2,060,488 / libSDL2_ttf.so 4,341,584 / libSDL2_sound.so 703,744 / libSDL2_image.so 264,848 / libopenal.so 1,667,216 / libc++_shared.so 1,014,704。
- 构建路径泄漏：`/home/runner/work/pksa-android/pksa-android/app/jni/{mkxp-z,physfs,build-arm64-v8a}/…` → GitHub **私有仓 pksa-android**，Actions CI，NDK clang 12.0.9 (r416183c2)。源码树含 binding/android-binding.cpp、binding/miniffi.cpp、src/net/httplib.h、src/config.cpp、src/main.cpp。
- Ruby 3.1.x：libruby 版本串 `ruby 3.1.0p0 (2021-12-25 revision a2d396ea42) [aarch64-linux-android-android] +MJIT`；_zlib.txt 实测 RUBY_VERSION=3.1.3。
- Android 静态链 OpenSSL 1.1（engines-1.1）；PC Game.exe 链 OpenSSL 3.6.4（`../openssl-3.6.4/ssl/ssl_asn1.c`），版本串 **`2.4.2/7b3b8b8`**（mkxp-z 2.4.2 + git commit）。

## 2. assets/ 与数据加载
- **assets/ 0 条目**，无内嵌数据/配置/脚本。数据全在外部。
- dex：getExternalStorageDirectory、`/mkxp-z`、chooseFolder、game_path；android_zlib.rb / pk_launch_compat.rb 写日志到 `/storage/emulated/0/mkxp-z/`。
- **支持 OBB**：OBB_MAIN_FILENAME、StorageManager / getMountedObbPath / OnObbStateChangeListener、"Main OBB file found…mount"。
- Game.ini：Library=RGSS103J.dll（**RGSS1 / RPG Maker XP**）、Scripts=Data\Scripts.rxdata、Title=The Story of Ash。
- mkxp.json preloadScript = [android_zlib, win32_wrap, mkxp_wrap, ruby_classic_wrap, pk_plugins_compat, pk_launch_compat].rb（前 4 个 mkxp-z 社区 CC0 标准件，后 2 个作者自写）。
- dex 有 boot.rb（运行时生成，zip/assets 里都没有）、SCRIPTS_REL=Data/Scripts.rxdata。

## 3. Manifest / Java 层
- package=**com.saplay.rpgm**；主 Activity=MainActivity（LAUNCHER）；ShelfActivity（游戏书架/选目录）；MainDebugActivity（alias mkxp_debug）；label="SAplay (Debug)"（调试包）。
- 权限：INTERNET、ACCESS_NETWORK_STATE、READ/WRITE_EXTERNAL_STORAGE、**MANAGE_EXTERNAL_STORAGE**、VIBRATE；requestLegacyExternalStorage=true；extractNativeLibs；leanback（TV）。
- dex 221KB / 164 类：com.saplay.rpgm.{MainActivity, ShelfActivity, GameLibrary, HttpBridge, SaplayPackage$Info, AsciiPathShim, NomediaSeeder, ScreenConfig, gamepad.*} + org.libsdl.app.* + com.intuit.sdp。
- JNI：nativeSetupJNI / nativeSetenv / nativeSetScreenResolution（SDL 标准）。HttpBridge + mkxp_net::HTTPRequest/HTTPResponse（.so @0x5E1444 等）= Ruby↔Java HTTP 桥。

## 4. 加密保护 POKE-PROTECT / ppguard（核心）
- **magic**：Scripts.rxdata 与 Data_PluginScripts.rxdata 头 17B 均 ASCII `CRACKERS-ASS-HOLE`，第 18 字节 `0x02`，随后高熵密文（非 Marshal 04 08）。
- dex 加密检测常量：ENC_MAGIC / ENC_VER / ENC_DIRS / ENC_MAX_DEPTH / ENC_READ_LEN / ENC_SAMPLE_BUDGET / ENC_SKIP_EXT / ENC_SKIP_NAMES；isEncrypted / isEncryptable / dirHasEncryptedFile / NOT_ENCRYPTED / firstPlainSample。
- **native 解密函数（libmkxp-z.so，符号未 strip，dynsym 15263 / definedFUNC 13224）**：
  - `pokeProtectWrapIfEncrypted(PHYSFS_File*, SDL_RWops&, bool)` @ **0x65D4D4** ← 解密入口，把加密 PHYSFS 文件包成 SDL_RWops
  - `ppguard::checkStartup()` @ **0x65E950**
  - `ppguard::startupGate()` @ **0x65EAE4** ← 启动自检/反调试门
  - 调用链：FileSystem::openRead @0x5CCEAC → openReadRaw @0x5CD770 → PHYSFS → pokeProtectWrapIfEncrypted；RGSS_entryHandle @0x65C5F8；filesystemImpl::getDefaultGameRoot @0x5D4AD8。
- **算法 = ChaCha20(-Poly1305)**：.so 有 EVP_chacha20×2、chacha20×6、ChaCha20×4、poly1305×13、nonce×23；"expand 32-byte k"（ChaCha sigma）@0xAB31C0 = OpenSSL "ChaCha20 for ARMv8, CRYPTOGAMS"。Game.exe 同串 2 次：0xEF3740（OpenSSL x86_64 汇编区）与 0xF233A1（紧邻 CRACKERS/PPGUARD 字符串簇）→ ppguard 自带/引用 ChaCha20。
- **反调试**：PC IsDebuggerPresent / CheckRemoteDebuggerPresent / NtQueryInformationProcess / OutputDebugString；`[ppguard] selfcheck hits=%u`、pp.log、PPGUARD_SAFE。
- **密钥**：dex 有 DEFAULT_KEYS、ess_master_key.bin、master_key.bin、key.dat、mKey、setKey；但游戏 zip（46854 条目）里**没有任何 key 文件**，dex 字符串池也无 hex/base64 对称密钥 → DEFAULT_KEYS 很可能是 dex encoded_array 里的内嵌 byte[]（字符串扫描看不到），或经 nativeSetenv/文件传给 native。**需 jadx/baksmali 反编译 SaplayPackage/GameLibrary 确认**（本环境无 jadx）。注意：.so/exe 里 "master_key" 命中均为 OpenSSL SSL_SESSION 字段，非密钥本体。
- **pkg 签名（Java 层）**：SAplay.pkg = `SAplayPKG/1` + id=pksa/name/version/issued/scripts_sha256 + `----` + base64 签名块（344 字符≈256B = **RSA-2048**）。dex：SAplayPKG/1、scripts_sha256、verifySignature/initVerify、**SHA256withRSA**、X509EncodedKeySpec、BAD_SIGNATURE、PUBLIC_KEY_B64。公钥已提取存 **public_key_b64.txt**（392 字符，MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8A…IDAQAB）。scripts_sha256=脚本集 SHA256（防篡改），签名校验在 Java，native 不管 pkg。

## 5. 版本对比（仅 libmkxp-z 迭代，其余 7 个 .so 四版同大小）
libmkxp-z.so：1-0-0=13,481,656 → 1-1-0=13,494,432 → 1-2-0=13,528,296 → 1-3-0=13,528,816（+47KB）。libruby 恒 12,202,608。APK 13.09→13.11MB，entries 49→50，assets 恒 0。

## 6. 开源状态
pksa-android 私有仓，.so/dex/exe 内无该仓公开 URL（只有上游依赖：gabomdq/SDL_GameControllerDB、jamieowen/glsl-blend、Sentmoraap/doing-sdl-right、bsnes-emu xBRZ、frabert、dot-asm CRYPTOGAMS）。mkxp-z 上游 **GPLv2** → SAplay 整体应开源但未公开，属许可证违规，可据此向作者索要 ppguard 源码。

## 7. 解密方案可行性（高）
- (a) 静态：Ghidra 载 libmkxp-z.so (ARM64) → 0x65D4D4 看 magic 比较、key/nonce 派生、EVP_chacha20(_poly1305) 调用；0x65EAE4 startupGate 看自检/反调试以便 bypass。PC Game.exe (2.4.2/7b3b8b8, MinGW, OpenSSL 3.6.4) 含同一 ppguard，符号/字符串更全，可交叉对照。
- (b) 动态：跑 SAplay + Frida hook pokeProtectWrapIfEncrypted 输出的 SDL_RWops，或在 Ruby Marshal.load 处 dump 解密后 Scripts.rxdata；先 nop startupGate。比纯静态快。
- (c) 密钥：jadx 反编译 classes.dex 看 DEFAULT_KEYS 定义与 key 传递（nativeSetenv?）及 boot.rb 生成逻辑。key 不在数据 zip，必在引擎内。
- (d) 复刻：在自编 mkxp-z 2.4.2 的 filesystem.cpp openReadRaw 加同款 ChaCha20 解密（key 来自 a/b/c）；或先解密数据再打明文包（最省事，ENC_MAGIC 不触发则 ppguard 可能不介入）。

## 8. 对独立 APK 方案的启示
1. **技术栈可复现**：mkxp-z + SDL2 + Ruby 3.1.3 + OpenSSL + PHYSFS 全可用 NDK 重编；独立 APK = 自编 mkxp-z Android fork + 单 Activity 直启（砍掉 ShelfActivity/书架/HTTP 桥）。
2. **数据内嵌走 OBB 或首启解压**：SAplay 原生支持 OBB 挂载与 /storage/emulated/0/mkxp-z/ 外部目录；2.5GB 数据放 main.<ver>.com.<pkg>.obb 或 assets 首启解压到内部存储，mkxp.json gameFolder 指向该目录。仅 arm64-v8a 即可。
3. **解密是必过关卡**：Scripts/PluginScripts.rxdata 为 ChaCha20 加密、密钥内嵌引擎不在数据包；先按 7(a/b/c) 拿到 key+算法，再决定"引擎内解密"还是"离线解密成明文重打包"。符号未 strip + 算法明确 + PC/安卓双样本对照，可行性高。
4. **去掉保护层**：独立 APK 不加载 SAplay.pkg 即可绕过 Java RSA 签名/scripts_sha256 校验；native ppguard::startupGate 自检需 bypass/移除；用明文数据时 ENC 检测不触发可天然规避。
5. **许可证杠杆**：mkxp-z GPLv2，SAplay 未公开 pksa-android 源码 → 可要求作者提供 ppguard 实现（直接拿解密代码），或基于上游 mkxp-z 自建 fork 避免复用其私有二进制。
