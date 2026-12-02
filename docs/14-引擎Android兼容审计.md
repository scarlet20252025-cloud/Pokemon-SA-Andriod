# 14 · 引擎 Android 兼容审计（mkxp-z drop-in）

> 审计时间：2026-12-03
> 审计对象：`engine-patches/files/**`（我们的覆盖层）+ submodule `engine/mkxp-z-android-reworked`
> @ `a36f0d6d77dc84bd531f5c4ce2a88a15337e1e3f` 的上游原有代码
> 约束：不碰 adb / 真机 / MuMu，不构建 APK。凡标「需真机验证」的条目，
> 本审计只给出代码级判据，不下真机结论。

---

## 0. 结论摘要

1. **覆盖层内没有找到 P0（越界写/双重释放/UAF）**。审计中最像 P0 的三处，
   逐一对照 PhysFS `release-3.2.0` 源码后确认是**正确**的（§3.1.5）。
2. **修掉 1 个 P0 异常路径 + 3 个 P1（含 1 个行为回归）+ 5 个 P2**（commit `134101f`、`e3fea44`，见 §5）：
   - GBK 别名命中后无视 path cache，目录大小写与 zip 不一致时 `NoFileError` / `PHYSFSError`；
   - 别名回退只解析 basename，**非 ASCII 目录**（docs/11 已登记的限制 #1）直接失败；
   - `FileInt#close` 二次调用会抛 `No instance data`（违反 `IO#close` 幂等语义），
     `FileInt#rewind` 完全没实现；
   - `Bitmap` 的 GIF 超限分支 `throw new Exception` 抛的是**指针**，所有
     `catch (const Exception&)` 都接不住 → `std::terminate`（SIGABRT）；
   - `zipasset::probe()` 的 `offset+length` 64 位溢出、`ioRead` 的
     `int64` 强转钳制失效、pathCache 写入的 `uint16` 截断、虚拟挂载 stamp 可被
     cwd 残留同名 `game.zip` 掩盖；
   - 新增 `System.listdir(path)`（PHYSFS 目录枚举 + GBK→UTF-8），恢复 zip 模式下
     `Dir.glob`/`Dir.entries` 依赖的功能（音乐盒自定义 BGM、语音扫描），见 §4.1。
3. **剩余风险集中在真机时序与外部环境**，不在可静态判定的逻辑里：音频焦点瞬断、
   刘海/挖孔遮挡、旋转首帧几何、CJK 默认字体、mega surface OOM、
   `FileInt` 未实现的一组 IO 方法（§6）。
4. 所有新增代码都在 `utf8Aliases` / `zipasset::active()` 守卫之内：
   **解压目录模式（docs/11 之前的行为）字节级不变**，唯一的跨模式改动是
   `FileInt` 的 close/rewind 两处，属于严格增强。

---

## 1. 方法与基线

| 项 | 做法 |
|---|---|
| 覆盖层差异 | 对 18 个 overlay 文件逐个 `diff -u` 上游 submodule 同路径文件，只看差异 hunk；`android-binding.cpp` 的 693 行 diff 是 CRLF→LF 整文件差异，无逻辑改动（已核对首尾 hunk 一致） |
| 上游代码 | 上游文件不复制、不修改；`git -C engine/mkxp-z-android-reworked status --porcelain` 审计前后均为空 |
| PhysFS 语义 | 拉取 `icculus/physfs` `release-3.2.0`（submodule `deps.json:37` 钉的版本）的 `physfs.c` / `physfs.h` / `physfs_archiver_zip.c`，逐条核对 `mountIo` 所有权、`duplicate` 语义、`getSearchPath` 返回值、`seek` 边界 |
| 真机 | **未执行**（禁区）。凡依赖真实 GPU/音频栈/Activity 生命周期的结论都标注 |

---

## 2. 逐项结论

### 2.1 文件系统与 zip asset（我们新增的部分）

| 检查点 | 结论 |
|---|---|
| fd 生命周期 | Java 侧 `attachAssetZipFd()`（`DeployActivity.java:273`）在发布前 `clearAssetZipFd()` 只关**上一次** handoff；native 每个 `PHYSFS_Io` 自己 `dup()`，`destroy()` 只关 dup。`onDestroy` 不清理 → 进程内基 fd 常驻（1 个，可忽略）。**契约成立**，但 native 依赖“基 fd 不被关”，见 §4 P2-1 |
| 多线程 | 读路径 `pread(fd,…)` 不碰 file offset；`FdIo` 的 `pos` 是每实例的；PhysFS 每个打开文件都走 `zip_get_io()→duplicate()`（`zip.c:1515`），因此跨线程安全 |
| `pread` 越界 | `ioRead` 用 `length-pos` 钳制；`ioSeek` 拒绝 `>length`；窗口外不可能读到（`probe` 的溢出漏洞已修，见 P2-2） |
| `seek` 语义 | PhysFS 的 Io 只有**绝对** seek（`int seek(io, PHYSFS_uint64)`）；SDL_RWops 的 SET/CUR/END 由 `filesystem.cpp:SDL_RWopsSeek` 先 `PHYSFS_tell` 再绝对 seek。`seek(length)` 允许（读到 EOF 返回 0），符合 zip archiver 的用法 |
| `length` | 返回 asset 窗口总长（993,752,828），不是剩余；`ZIP_openArchive` 靠它定位 EOCD（`zip.c:541`） |
| `duplicate` | `dup()` + 独立 `pos`，且 `zip_get_io` 随后会绝对 seek 到条目偏移 → 复制时的 `pos` 无关紧要，语义正确 |
| mount 失败清理 | **正确**：`PHYSFS_mountIo()` → `doMount()` → `openDirectory()` 在调用方自带 io 时（`created_io=0`）失败**不销毁** io（`physfs.c` `openDirectory` 尾部），ZIP 也是 `info->io=NULL` 后关归档（`zip.c:1505`）。所以 `addZipAsset()` 里的 `io->destroy(io)` 不是 double free |
| pathCache stamp 对虚拟挂载 | `PHYSFS_getSearchPath` 返回的是 **mount 的路径字符串**（`dirName`），不是 mountpoint；所以 `stat(".")` 走目录树、`stat("game.zip")` 失败 → 用 `fingerprint()`。修复前若 cwd 残留同名真 `game.zip`，stamp 会哈希残留文件而掩盖 APK 更新（P2-3） |
| 大小写 / GBK 别名 | 别名回退在原实现里有 **P1**：命中后按“请求目录的大小写”拼路径，PhysFS 区分大小写 → `graphics/...` 请求 `Graphics/...` 条目失败；且非 ASCII 目录不解析。已修（P1-1/P1-2） |
| emoji / 非 GBK 名字 | emoji 名在 zip 里要么带 UTF-8 flag（按原始字节比较即命中），要么不带 flag（同样按原始字节命中，因为请求与条目字节一致）。只有“请求 UTF-8 / 条目 GBK”需要 iconv；iconv 失败即放弃别名，不会误开别的文件。`strTolower` 逐字节处理 UTF-8，在 C locale 下 ≥0x80 原样保留（Android 未调用 `setlocale`）→ 不会破坏 emoji |

### 2.2 音频

| 检查点 | 结论 |
|---|---|
| ogg 流式 | `vorbissource.cpp` 用 SDL_RWops 回调 `read/seek/tell`，PHYSFS RWops 的 `size`/`seek(END)` 都实现 → 流式 + seek 正常。`ALStream::stopStream()` 先 `SDL_WaitThread` 再 `delete source`，不会在解码线程读的时候关 RWops |
| BGM pos | `Audio::bgmPos()→ALStream::queryOffset()`：`procFrames/sampleRate + AL::getSecOffset`；循环点重置为 `loopStartFrames()`（`alstream.cpp:428`）。**`procFrames` 是 `uint64` 非原子读写**（写在线程 440、读在 187）→ 32 位 ABI 上可能撕裂；本包只出 arm64-v8a，实际无影响（P2-4） |
| MIDI / fluidsynth | `fluid-fun.cpp:10` `dlopen("libfluidsynth.so.3")`；CI 门禁明确要求 `libmkxp-z.so` **不** NEEDED fluidsynth，靠 docs/07 的独立 `libfluidsynth.so.3` + `System.loadLibrary("fluidsynth")` 预加载。缺该 .so 时只打一行日志、优雅禁用，不崩 |
| SE 并发 | `soundemitter.cpp:134-150`：6 个源（`SESourceCount=6`）全忙时**抢占**最低优先级/同 buffer 的源，不是静默丢弃；密集音效会被截断，属预期（P2-5） |
| 音频焦点丢失 | `eventthread.cpp:610-616` 只在 `WILLENTERBACKGROUND` 且 `HAVE_ALC_DEVICE_PAUSE` 时 `alcDevicePause`；**没有** `AUDIOFOCUS_LOSS_TRANSIENT` 语义，也没有 `FOCUS_LOST` 的音频处理（只 `resetInputStates`）。来电/其他 App 抢焦点后 BGM 是否恢复需真机（P2-6） |

### 2.3 字体 / 文本

| 检查点 | 结论 |
|---|---|
| ttf 加载 | `initFontSets()` 枚举 zip 根找 `Fonts/`（大小写不敏感），用**枚举返回的原始文件名** `openReadRaw` + `TTF_OpenFontRW(..., freeRW=1)` → GBK 文件名的字体也能打开；字体池常驻到进程结束 |
| CJK 字形 | 上游默认字体是 **Liberation Sans**（`font.cpp:41-56`），Android 构建**没有**定义 `MKXPZ_CJK_FONT`（全树 grep 无定义）→ Liberation 无 CJK。本游戏靠自带 `Fonts/FusionPixelMonoPatched`（docs/01）出中文；**任何空 family 的中文 `draw_text`（含引擎内部消息框）都会是豆腐块**（P2-7） |
| `fontScale` | 上游硬编码 `size*0.90f`（`font.cpp:206`），不读 `fontScale`。本游戏恰好需要 0.90（docs/01），所以现在正确；若壳/配置改成别的值会被忽略（P2-8） |
| fallback 字体 | `SharedFontState::getFont()` 找不到 family 时回落到内置字体（无 CJK）；`pickExistingFontName()` 找不到时返回 `""`（同样回落）。没有“按字形逐字回落”的能力 |
| 失败面 | 字体损坏 → `TTF_OpenFontRW` 失败 → `throw Exception(SDLError)` 直接终止游戏（`font.cpp:210` 附近），不是跳过该字体 |

### 2.4 GL / 渲染

| 检查点 | 结论 |
|---|---|
| texture/FBO 上限 | `GLState::Caps` 取 `GL_MAX_TEXTURE_SIZE`（`glstate.cpp:92`），允许 `maxTextureSize` 覆盖；`texPool` 按该值切页（`texpool.cpp:129`）；`Tilemap` atlas 也按它切（`tilemap.cpp:436`） |
| mega surface | 超过 `maxTexSize` 的 `Bitmap` 走 SDL_Surface（系统内存，`bitmap.cpp:605/666`），不建 GL 纹理。**风险是内存**：极限设备 4096 上限时一张 5000² 图 = 100 MB 常驻；`ensureNonMega()` 的操作会抛 `Operation not supported for mega surfaces`（P2-9） |
| 非 2 次幂 | `Plane` 的 REPEAT 由 `gl.npot_repeat` 守卫（`plane.cpp:321`；该标志在 `gl-fun.cpp:206` 只在 GLES3 或 `OES_texture_npot` 时置位）→ GLES2 无扩展时不会用非法组合，只是滚动退化为 CLAMP |
| blit | `gl-meta.cpp:134` `HAVE_NATIVE_BLIT` 为空时走 SimpleShader 四角落回退；`main.cpp:594` 在 `enableBlitting=false` 时主动置空指针 → 不是空指针调用 |
| 横竖屏切换 | 壳锁 Landscape（`main.cpp:325`）。我们的 `checkResize`（`graphics.cpp:957-1030`）**每帧**查 `SDL_GetWindowSize` + `SDL_GL_GetDrawableSize`，按面积取大者。旋转瞬间两者面积可能相同（2400×1080 vs 1080×2400），tie-break 取 drawable：若 drawable 落后一帧会拿到旧朝向（P2-10，需真机） |
| `setDecorFitsSystemWindows(false)` 后 viewport/insets | 全屏由 Java `PksaImmersive.java:150` 完成，窗口铺满整屏；`glState.viewport.refresh()` 在尺寸变化时重设。**没有** display-cutout 处理：刘海在横屏时可能压住 UI 边缘（P2-11，需真机） |
| FBO 完整性 | 分配后没有 `glCheckFramebufferStatus`；大 FBO 在低端机分配失败时是“静默不完整 FBO → 黑屏/花屏”而不是明确报错（P2-12） |

### 2.5 线程 / 同步

| 检查点 | 结论 |
|---|---|
| Graphics 线程 vs 事件线程 | 共享状态走 `EventThread` 的 message queue / `AtomicFlag` / `SyncPoint`；`checkResize` 新代码从 RGSS 线程读 SDL 窗口尺寸，与事件线程的 `SDL_SetWindowSize`/surface 重配并发（P2-10） |
| Ruby GVL | 所有 Ruby 代码（含 `Bitmap`/`Audio` 构造、PhysFS `openRead`、pathCache 查找）都在 RGSS 线程 + GVL 下；`fileIntRead` 用 `rb_thread_call_without_gvl` 只包住 `SDL_RWread`，此时不碰 pathCache。`pathCache`/`fileLists` 的 `operator[]` 有插入副作用，但被 GVL 串行化 → 目前无数据竞争 |
| `SDL_RWops` 跨线程 | 只有音频流：RGSS 线程 open、stream 线程 read、`stopStream()` join 后才 delete/close。`ALStream` 头注释“NOT thread safe”指的是控制方法，不是 RWops 生命周期 |
| zipasset 静态状态 | `Source`/`mountedFlag`/`mountName` 在 mount 前后单线程写、之后只读；`fingerprint()` 在 `createPathCache` 里读，仍在 RGSS 线程。无锁可接受 |
| 后台/前台 | `WILLENTERBACKGROUND` → `syncPoint.haltThreads()` + 可选 device pause；`DIDENTERFOREGROUND` 恢复。若音频驱动不支持 pause 扩展，后台是否继续出声取决于系统（P2-6） |

### 2.6 存档 / IO 语义

| 检查点 | 结论 |
|---|---|
| `System.open_read` | 返回 `FileInt`（PHYSFS 句柄包成 SDL_RWops）；现有 `read/getbyte/pos/pos=/seek/eof?/size/close/binmode`，本次补 `rewind` 并把 `close` 改幂等 |
| FileInt 缺口 | **没有** `gets/readline/each_line/readpartial/readchar/lineno/...`：这些继承自 `IO` 的方法会走真实 fd（-1）→ `IOError: closed stream`。本游戏只用到 read/getbyte/pos/pos=/eof?（docs/12 §12 已取证），其余未覆盖（P2-13） |
| `File.open("wb")` / Marshal | 写路径走 Ruby 原生 File（真实 cwd），`save_data` 也是 `rb_file_open_str`；`Marshal.dump/load` 正常。只有**只读**打开失败（ENOENT/EACCES）才回落 PhysFS（`binding-mri.cpp:1010-1060`） |
| `System.listdir` | 新增（§4.1）：`PHYSFS_enumerate` 直系子项，UTF-8 输出，GBK 名解码，异大小写目录先经 `fsResolveDirAlias` 解析；不存在/非目录返回 `[]`；每次调用打 `PKSA-Deploy: listdir <path> -> N` |
| `File.open` shim 边界 | 只 rescue `ENOENT/EACCES`；`EISDIR`/`ELOOP` 会原样抛出；`File.directory?`、`File.size`、`File.mtime`、`Dir.glob` 未虚拟化（docs/11 风险 #2 已登记） |
| 磁盘 pathCache | 只存 lower→mixed 文件映射，`fileLists` 由它重建；`Save/`、`截图/`、`*.log`、`errorlog*.txt` 排除出 stamp（v2）；新出现的运行时文件不会进 `fileLists` → 若再用 `Bitmap` 读运行时生成的文件会找不到（存档走原生 File，不受影响）（P2-14） |
| 坏流 | `fileIntRead` 无参读时若 `SDL_RWseek/size` 都失败，`length` 可能为负 → `rb_str_new(0, negative)` 报 `ArgumentError`，不是明确的 IOError（P2-15） |

### 2.7 崩溃 / 异常面

| 检查点 | 结论 |
|---|---|
| 空指针 | `main.cpp:371` `GetStaticFieldID(cls,"GAME_PATH",…)` 未判空就 `GetStaticObjectField` → 壳若改名会崩（P2-16）；`readZipAssetFd` 内部有判空/清异常，做得好 |
| 未初始化 | `zipasset::Source`/`FdIo` 都 memset 或聚合初始化；`FdIo` 在 `createIo` 里 `memset` 后逐字段赋值 |
| dtor 顺序 | `SharedStatePrivate` 声明顺序 fileSystem 在最前 → 析构最后；`fontState`（持 TTF→PHYSFS 句柄）先于 `fileSystem` 析构 → `PHYSFS_deinit` 时无残留句柄。正确 |
| `exit()` | 全树无 `exit()`；退出走 `main()` 正常返回 + `SDL_Quit()` |
| `SDL_Quit` 后调用 | 顺序是 `Sound_Quit → TTF_Quit → IMG_Quit → SDL_Quit`（`main.cpp:749-752`），子系统和窗口都先于 SDL 关闭。正确 |
| 卡死退出 | `main.cpp:698-712`：10 s 内未 ack 就只提示、**不杀线程**，随后照样 `SDL_GL_DeleteContext`/`SDL_DestroyWindow` → 卡死脚本线程可能继续跑并触碰已销毁上下文（P2-17，上游行为） |
| `addZipAsset` 重名挂载 | `PHYSFS_mountIo` 对已在搜索链里的 `fname` 直接返回 1（不挂载、不消费 io，`physfs.c:1760`）→ 若将来加重载会泄漏 io 并误标 `mounted()`（P2-18，当前不可达） |

---

## 3. 问题表

> 位置为 `134101f` 之后的行号。级别：**P0** 崩溃/内存破坏，**P1** 功能错误，**P2** 边缘/性能/需真机。

| # | 位置（文件:行） | 问题 | 级别 | 证据 | 建议修复 |
|---|---|---|---|---|---|
| P0-1 | `bitmap.cpp:493-511` | GIF 超限分支 `throw new Exception(...)` 抛的是 `Exception*`，而全树都是 `catch (const Exception&)` → 接不住，异常逃逸触发 `std::terminate()`（SIGABRT）。且 `p = new BitmapPrivate(this)` 已先执行，异常路径泄漏 gif 与 p | **P0** | 全树唯一一处 `throw new`（grep `throw new ` 只此一行）；`Exception` 按值抛出是 mkxp 的约定 | ✅ 已修：`throw Exception`；判界 `>=` 改 `>`（等于上限本身合法）；检查移到 `new BitmapPrivate` 之前并 `gif_finalise` |
| P1-1 | `filesystem.cpp:1424` `openReadEnumCB` | GBK 别名命中后按**请求目录的大小写**拼路径；PhysFS 区分大小写，`graphics/faces/坂木.png` 找不到 `Graphics/Faces/坂木.png` | **P1** | 旧代码 `fullPath = data.origDir + "/" + filename`；pathCache 存在的唯一理由就是这种大小写不一致 | ✅ 已修：改走 `pathTrans` 还原目录；失败再回落 origDir |
| P1-2 | `filesystem.cpp:543` `fsResolveDirAlias` | 别名只解析 basename，**非 ASCII 目录**（GBK 目录名）永远失败（docs/11 §3 风险 #1） | **P1**（通用）/ P2（本包实测无非 ASCII 目录） | 旧 `fsResolveUtf8Alias` 直接 `PHYSFS_enumerate(dir)`，dir 是 UTF-8 请求字节 | ✅ 已修：逐段解析目录（literal → 大小写/GBK 枚举），`openReadRaw`/`exists` 同时受益 |
| P1-3 | `filesystem-binding.cpp:132` `fileIntClose` / `:154` `fileIntRewind` | ① 二次 `close` 抛 `No instance data`（`getPrivateData` 在 NULL 上 raise），违反 `IO#close` 幂等；② `IO#rewind` 在 CRuby 里走 fd，FileInt 未实现 → zip 流上必抛 | **P1** | `getPrivateData` 的 `if (!c) raiseRbExc(...)`（`binding-util.h:199-208`）；`rewind` 不在覆盖方法列表里 | ✅ 已修：close 直接读 `RTYPEDDATA_DATA`，NULL 返回 nil；新增 `rewind` → `SDL_RWseek(0)` |
| P2-1 | `DeployActivity.java:273` + `zipassetio.h:53` | native 只 `dup()`、不持有基 fd 的所有权；若壳在挂载后关闭/重发 fd（目前 `onDestroy` 不关，安全），`fingerprint()` 会失败 → 磁盘 pathCache 静默退化为每次全扫 | P2 | `clearAssetZipFd()` 在 `attachAssetZipFd()` 开头调用；契约写在 Java 注释里 | 保持“挂载后不再 attach”；或 native 在 `set()` 时自己 `dup()` 一份并负责关闭 |
| P2-2 | `zipassetio.h:119` `probe` | `offset+length` 用 64 位加法判界，恶意/损坏的 Java 值可溢出绕过 | P2 | 旧代码 `(int64_t)st.st_size < offset + length` | ✅ 已修：改减法判界 |
| P2-3 | `filesystem.cpp:1054` `pathCacheComputeStamp` | cwd 里若有残留真 `game.zip`，`stat` 会哈希残留文件而不是 APK → APK 更新后 stamp 仍命中，pathCache 可能是旧的 | P2 | `zipasset::isMountPath()` 修复前不存在；`PHYSFS_getSearchPath` 返回 mount 路径 | ✅ 已修：虚拟挂载优先 `fingerprint()`，并记录 mount 名 |
| P2-4 | `alstream.cpp:187/440` | `procFrames` 跨线程非原子读写 → 32 位 ABI 上 `bgm_pos` 可能撕裂 | P2 | 写在线程、读在 RGSS 线程，无 atomic | 改 `std::atomic<uint64_t>`（仅 arm64 时无实际影响，可不改） |
| P2-5 | `soundemitter.cpp:134-150` | 6 个 SE 源全忙时抢占最低优先级源，密集音效被截断 | P2 | `SESourceCount` 默认 6；找不到空闲源时 `i=0` | 需要时调大 `SESourceCount`（配置项已存在） |
| P2-6 | `eventthread.cpp:610-635` | 只有 `WILLENTERBACKGROUND` 且平台支持 `ALC_SOFT_pause_device` 时暂停音频；无音频焦点瞬断处理，`FOCUS_LOST` 只重置输入 | P2（需真机） | `HAVE_ALC_DEVICE_PAUSE` 宏守卫；无 AUDIOFOCUS 相关代码 | 真机验证来电/通知后 BGM；必要时监听 Java 音频焦点并 pause/resume |
| P2-7 | `font.cpp:41-56` | 内置字体是 Liberation Sans，Android 未定义 `MKXPZ_CJK_FONT` → 空 family 的中文文本是豆腐块 | P2（需真机） | 全树 grep `MKXPZ_CJK_FONT` 只有 `#ifndef` 两处，构建文件无定义 | 若发现豆腐块：`APP_CFLAGS += -DMKXPZ_CJK_FONT` 或让脚本显式指定 CJK 字体 |
| P2-8 | `font.cpp:206` | 字号硬编码 `size*0.90f`，不读 fork 的 `fontScale` | P2 | docs/01：主字体 unitsPerEM=1200 → 0.9 才对；本包恰好正确 | 若上游跟 fork 对齐，加 `fontScale` 配置；当前不要动 |
| P2-9 | `bitmap.cpp:605/666` | 超 `maxTexSize` 的位图转 mega surface（系统内存），大图可 OOM；`ensureNonMega()` 的操作会抛异常 | P2（需真机） | `maxTexSize` 在低端 GLES2 常见 4096 | 审计游戏素材尺寸；必要时调 `maxTextureSize` 或拆分素材 |
| P2-10 | `graphics.cpp:957-1030` | `checkResize` 每帧 `SDL_GL_GetDrawableSize`（EGL query），与事件线程的 surface 重配并发；旋转时窗口/drawable 面积相同的 tie-break 取 drawable | P2（需真机） | 我们的 Android 首帧修复；`SDL_GL_GetDrawableSize` 在 Android 走 EGL | 真机看旋转/首帧；若掉帧，改成“posted 时查 + 每 N 帧兜底” |
| P2-11 | `PksaImmersive.java:150` | `setDecorFitsSystemWindows(false)` + 全屏，无 display-cutout 避让；横屏刘海可能压 UI 边缘 | P2（需真机） | 代码里无 `DisplayCutout`/insets listener | 真机看刘海位置；必要时给游戏画面加安全区内缩 |
| P2-12 | `gl-util.h:184-206` / `glstate.cpp:92` | 分配 TEXFBO 后不查 `glCheckFramebufferStatus`；大 FBO 分配失败时静默不完整 | P2 | `TEXFBO::linkFBO` 只 `FramebufferTexture2D` | 在 `allocEmpty` 后加 `GL_FRAMEBUFFER_COMPLETE` 检查并抛明确异常 |
| P2-13 | `filesystem-binding.cpp:414-430` | FileInt 只覆盖一组方法；`gets/readline/each_line/readpartial` 等继承 IO 的 fd 实现会抛 `IOError` | P2 | FileInt < IO，fd 为 -1 | 按需补 `gets/readline`；先真机确认游戏没调用 |
| P2-14 | `filesystem.cpp:967-1035`（排除规则） | `Save/`、`截图/` 不进 stamp 也不重建 `fileLists`；**运行期新增**的文件对 `openRead` 不可见 | P2 | `fileLists` 只在 boot 建/从 pathCache 重建 | 存档走原生 File 不受影响；若将来用 Bitmap 读运行时文件，需手动刷新 cache |
| P2-15 | `filesystem-binding.cpp:103-118` | 无参 `read` 时 `length` 可能为负 → `rb_str_new(0, 负数)` 抛 `ArgumentError` | P2 | `end<0` 时 `end = ops->size(ops)` 仍可能 -1 | `if (length < 0) length = 0;` |
| P2-16 | `main.cpp:371` | `GetStaticFieldID` 未判空；壳若改名 `GAME_PATH` 会以 NULL fieldID 调 `GetStaticObjectField` | P2 | 无 `if (!fIDGamePath)`；`readZipAssetFd` 有判空可对照 | 加判空 + `ExceptionClear` + 明确报错 |
| P2-17 | `main.cpp:698-712` | 卡死脚本 10 s 未 ack：不杀线程，随后销毁 GL context/window | P2 | 上游逻辑，未改 | 保持现状（Android 上无法安全 kill 线程）；记录为已知退出路径 |
| P2-18 | `filesystem.cpp:724` `addZipAsset` | `PHYSFS_mountIo` 对重名 mount 直接返回 1（不挂载、不消费 io）→ 重载场景会泄漏 io 并误标 `mounted()` | P2（当前不可达） | `physfs.c:1760` `if (strcmp(fname,i->dirName)==0) return 1` | 若将来支持重载：先 `PHYSFS_unmount` 或用唯一 name |
| P2-19 | `filesystem.cpp:1205` `pathCacheSaveDisk` | `uint16` 截断后才判 `<=512`，超长路径会写坏条目且 stamp 查不出 | P2 | 旧代码先 `static_cast<uint16_t>` 再比较 | ✅ 已修：先按 `size_t` 判长度 |
| P2-20 | `zipassetio.h:194` `ioRead` | `len` 强转 `int64` 后比较，>INT64_MAX 时变负绕过钳制 | P2 | 旧代码 `if ((int64_t)len > avail)` | ✅ 已修：无符号比较 |
| P2-21 | `binding-mri.cpp:981+` shim / Ruby `Dir` | zip 模式下 `Dir.glob`/`Dir.entries` 走真实 FS → 返回空；音乐盒自定义 BGM、语音文件扫描**静默降级** | P2 | docs/11 风险 #2；docs/16 §8 草案 | ✅ 已修（引擎侧）：新增 `System.listdir`；脚本侧 `tools/pksa_android_compat.rb` 已有「有则真枚举、无则空数组」 |
| — | `zipassetio.h:264` `ioDuplicate` | 审计确认**无问题**：dup + 独立 pos，zip archiver 会绝对 seek | — | `zip.c:1515-1525` `zip_get_io()` | — |
| — | `filesystem.cpp:724` mount 失败 destroy | 审计确认**无 double free**：PhysFS 3.2 在调用方提供 io 时失败不销毁 | — | `physfs.c` `openDirectory()` 尾部 `if ((!retval) && (created_io)) io->destroy(io);` | — |
| — | `plane.cpp:321` NPOT repeat | 审计确认**有守卫**，GLES2 无 `OES_texture_npot` 时不会用非法组合 | — | `gl-fun.cpp:206` | — |

---

## 4. 已修项（commit `134101f` + `e3fea44`）

| 文件 | 改动 | 影响面 |
|---|---|---|
| `src/filesystem/filesystem.cpp` | ① 别名命中改走 pathCache 还原目录大小写；② 新增 `fsResolveDirAlias`/`fsResolveComponent` 逐段解析目录（大小写 + GBK）；③ `pathCacheComputeStamp` 识别虚拟挂载走 APK 指纹；④ `pathCacheSaveDisk` 截断前校验；⑤ 新增 `listDir()` + UTF-8 判定/GBK 解码回调 | 只在 `utf8Aliases=true`（zip 模式）或 pathCache 启用时生效；解压目录模式不变 |
| `src/filesystem/filesystem.h` | 声明 `listDir()`；`<vector>` | 同上 |
| `src/zipassetio.h` | ① `probe` 减法判界；② `ioRead` 无符号钳制；③ 新增 `setMountName`/`isMountPath` | 仅 zipMountIo |
| `binding/filesystem-binding.cpp` | ① `FileInt#close` 幂等；② 新增 `FileInt#rewind`；③ 新增 `System.listdir` | 前两项两种模式都受益；listdir 两种模式都可用（目录模式返回真实 FS 直系子项） |
| `src/display/bitmap.cpp` | GIF 超限分支：`throw new` → `throw`（P0）；判界 `>=` → `>`；检查前移到 `new BitmapPrivate` 之前并 `gif_finalise` | 仅触发超限 GIF 时；正常路径不变 |

**自证**：

```bash
git show --stat 134101f
git -C engine/mkxp-z-android-reworked status --porcelain   # 必须为空
grep -n "fsResolveDirAlias\|isMountPath\|fileIntRewind\|listDir\|System.listdir" \
  engine-patches/files/app/jni/mkxp-z/src/filesystem/filesystem.cpp \
  engine-patches/files/app/jni/mkxp-z/src/zipassetio.h \
  engine-patches/files/app/jni/mkxp-z/binding/filesystem-binding.cpp
```

CI：`Engine arm64 drop-in (SAplay)`，`push` 触发，见 §7 回填。

### 4.1 `System.listdir(path)` 契约

> 目的：zip 模式下 PhysFS 是唯一能看到包内文件的地方，而 Ruby 的
> `Dir.glob/Dir.entries` 走真实 FS → 音乐盒自定义 BGM、语音扫描、资源枚举
> 全部静默返回空。`listdir` 把「一层目录枚举」暴露给脚本，脚本侧
> `tools/pksa_android_compat.rb` 用 `File.fnmatch` 在其上重建 `Dir.glob`。

| 项 | 约定 |
|---|---|
| 返回 | 该目录**直系子项**名字数组（文件、目录都有；不含路径、不含 `.`/`..`）；顺序为 PhysFS 目录树顺序（稳定）；**跨 mount 去重**（cwd 优先——壳会把 15 个 bootstrap 根文件同时放进 cwd 和 zip，不去重会让根目录 glob 出现重复项） |
| 编码 | UTF-8。zip 条目名若是**合法 UTF-8** 原样返回（保护带 UTF-8 flag 的条目）；否则按 GBK→UTF-8 解码（复用 `fsGbkToUtf8` 的 memoize，失败则保留原始字节） |
| 路径 | 接受 `/` 分隔；经 `normalize()`（`\`→`/`、去掉 `.` 段）；大小写不一致或 GBK 目录名先经 `fsResolveDirAlias` 逐段解析 |
| 失败 | 不存在 / 是文件 / 枚举失败 → `[]`（不抛异常，脚本可安全 `rescue`） |
| 日志 | 每次调用打 **E 级** `PKSA-Deploy: listdir <path> -> N`（成功失败都打，N=返回条数） |
| 边界 | 空字符串 → 根目录；大目录（如 `Audio/BGM` 4,420 条）一次 `PHYSFS_enumerate`，无额外 stat |

实现位置：`FileSystem::listDir()`（`filesystem.cpp`，GBK/大小写逻辑与 `openReadRaw` 共用）
+ `systemListDir`（`binding/filesystem-binding.cpp`，只负责 Ruby 数组包装）。
`Dir.glob` 的递归仍由脚本侧 `File.fnmatch` 完成，引擎不做 glob。

---

## 5. 遗留风险（按优先级）

1. **设备侧未知量**：音频焦点瞬断、刘海遮挡、旋转首帧、mega surface OOM —— 都需要真机。
2. **`FileInt` 方法面不全**：任何 `gets/readline/each_line` 调用都会在 zip 模式下炸；本游戏目前只用到已覆盖集合（docs/12 §12），但新脚本/新版本可能踩。
3. **默认字体无 CJK**：只要有任何一处用空 family 画中文就会露馅；本游戏主字体自带 CJK，暂时不触发。
4. **`Dir`/`File.directory?`/`File.size` 未虚拟化**：点唱机列表、动画导入等调试工具在 zip 模式下会空/失败（docs/11 已登记）。
5. **pathCache 排除运行时目录**：运行期新增文件对 `openRead` 不可见（存档走原生 File，不受影响）。
6. **PhysFS 重名挂载**：将来若支持“换 zip 重挂”，需要先 unmount（P2-18）。

---

## 6. 必须由父代理真机验证的清单

> 每条给出「看什么日志/现象」与「判据」，无需改代码即可验证。

| # | 验证项 | 操作 | 判据 |
|---|---|---|---|
| V1 | 磁盘 pathCache 对 fd 挂载生效 | 首启进标题后杀进程，二启 | logcat 出现 `pathCache: loaded N entries from disk`（N 万级）；二启无 `rescanning` |
| V2 | GBK 别名 + 目录大小写 | 正常进游戏，观察中文名 NPC/立绘 | 无 `MKXPDBG openRead NO MATCH ...`（尤其 `Graphics/...` 中文名） |
| V3 | 旋转/分屏首帧 | 游戏中旋转到另一横屏方向（或分屏/小窗后恢复） | 画面立即居中、无半屏黑边；`checkResize liveWin=... scSize=...` 的 win 与 drawable 同向 |
| V4 | 音频焦点瞬断 | BGM 播放中来电/其它 App 放音乐，挂断/暂停后返回 | BGM 恢复（或至少不静音到下次切图）；若静音记录为 P2-6 实证 |
| V5 | 刘海/挖孔遮挡 | 刘海机型横屏看 UI 四角 | 状态栏/对话框边缘不被切掉 |
| V6 | 大图 / mega surface | 打开含大尺寸（>4096）贴图的地图/界面 | 不闪退、不黑块；`adb logcat` 无 `OutOfMemoryError`/`GL_OUT_OF_MEMORY` |
| V7 | 默认字体 CJK | 触发一个空 family 的中文文本（如引擎错误框/调试文本） | 中文可读（非 □□□） |
| V8 | FileInt 语义 | 触发 BGM 播放 → `getPlayTime2`（docs/12 §12 的路径） | 无 `IOError: closed stream`；`Audio:109 pos=` 正常 |
| V9 | 二次 close | 任意存档/读档流程（shim 的 ensure 会 close） | 无 `No instance data` 弹窗 |
| V10 | fd 回退 | 故意让 APK 内 zip 校验失败（或旧 .so） | 出现 `ZIPFD mountIo failed` + 下次 `COPY start`，可玩 |
| V11 | `System.listdir` | 进游戏触发音乐盒/语音列表（或 Ruby 里 `System.listdir("Audio/BGM").size`） | logcat `PKSA-Deploy: listdir Audio/BGM -> N`，N 与该目录条目数一致（非 0）；列表 UI 有内容且名字是**可读中文**（非乱码）；`Dir.glob("Audio/BGM/*.ogg")` 返回非空 |
| V12 | GIF 超限异常 | 不必构造；代码级已证 | 若将来出现超限 GIF：应弹可捕获的 `MKXPError`（`Animation too large`），而不是 SIGABRT |

---

## 7. CI 记录

| 项 | 值 |
|---|---|
| 最终 commit | `e3fea44`（= `134101f` + `38f2a64` + listdir 编译修复/去重） |
| workflow | `Engine arm64 drop-in (SAplay)`（push，`opt` 缺省 → o3lto） |
| run id | **`46955078556`** — success（2026-12-02T19:42:48Z 起，约 4 分钟，native deps 命中缓存） |
| artifact | `engine-arm64-v8a-o3lto`（artifact id `15646527824`，11,781,456 B） |
| `libmkxp-z.so` | 11,428,344 B，sha256 `2820f01ecabdf31d777bf0d91d276ee906597f791027f3f2cecb2263ccc468df` |
| `libruby.so` | 14,341,704 B，sha256 `467da2239500bfe0d13f2c940b31c808dd0f267f394c23d8adfcd483a6a60a94` |
| `libSDL2_image.so` | 417,504 B，sha256 `e40b9321752e6705094f533fd6fcba925f3524fd77d9b9bbcca2159dd5e50f47` |
| verify.log | 16 KB 对齐 `0x4000` ×3；唯一 JNI 导出 `Java_com_saplay_rpgm_MainActivity_nativeRequestQuit`；NEEDED 无 `libfluidsynth`、无版本化 `libruby`；stock 库符号 114/6/9/12/22/135 全部解析；`libSDL2_image.so` 417,504 B 且导出 `IMG_LoadWEBP_RW` |

过程记录（保留以免下次误判）：

| run | commit | 结果 | 说明 |
|---|---|---|---|
| `46953390854` | `134101f` | ✅ success | 第一批（别名/zipasset/FileInt）编译与门禁通过 |
| `46954478624` | `38f2a64` | ❌ failure | `filesystem.cpp: fsGbkToUtf8` 形参是 `const char*`，传 `std::string` 在 NDK clang 下无匹配重载；`e3fea44` 改 `c_str()` 修复，并顺带做跨 mount 去重 |
| `46955078556` | `e3fea44` | ✅ success | 本表主记录 |

**父代理取件步骤**（不涉及 adb）：

```bash
gh run download 46955078556 -n engine-arm64-v8a-o3lto   # 或网页下载
sha256sum libmkxp-z.so   # 应为 2820f01e…
```