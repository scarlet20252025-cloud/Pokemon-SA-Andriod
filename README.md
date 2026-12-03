# Pokemon-SA-Andriod

把《宝可梦 SA》（Pokémon SA / The Story of Ash，作者：B站 裘老板）2.3.1 做成**独立原生安卓 APK**：
一个安装包直接进游戏，不再需要「SAplay 播放器 + 手动解压 2.5GB 数据 + 手动选目录」的三件套。

> 本仓库只放**代码、脚本、文档与构建配方**。游戏本体素材（2.4GB，版权属作者与任天堂）不入库。
> 产物 APK 含作者素材与（A 线）作者引擎二进制：**仅个人自用/小范围分享**；公开发布前需作者授权 + GPL 合规。

## 最新进展（2026-12-03）

- **fd 免复制挂载落地**：首启约 2.3s，不再复制 1GB 数据包，APK 内 `assets/game.zip` 直读
  （[docs/12](docs/12-免复制挂载.md)）。
- **标题「确认」无反应 / 读档回标题已修复**：根因是引擎 `134101f` 给 FileInt 增加的
  close 幂等与 rewind 改变了游戏控制流；回退后 fd 模式
  「标题 → 存档菜单 → 读档 → 游戏内」全链路通过。二分矩阵与证据见
  [docs/18](docs/18-引擎输入失效根因与修复.md)。
- **fd 模式输入焦点修复**：冷启动后 SDL keyboard focus 为 NULL，壳层在窗口就绪后重新推送焦点。
- **移除「所有文件访问权限」**：deploy 构建不再申请 `MANAGE_EXTERNAL_STORAGE`，
  新装/卸载重装直接进游戏，不再跳系统设置页，也没有返回后的黑屏。
- **读档菜单卡顿优化**：共享 `loadPanels` 位图（原来每个面板重复解码同一张 PNG），
  首次进菜单从约 5s 降到 2–3s。
- 当前验证包：`work/PKSA-opt.apk`（vc10376，963.8MB，fd 模式；数据包为
  `work/game-fd3-opt.zip`）。交接文档见 [docs/17](docs/17-交接文档.md)。

## 现状（2026-12-01，真机 vivo V1824A / Android 11 实测为准）

- 引擎鉴定：RPG Maker XP（RGSS1）+ Pokémon Essentials v20.1，跑 **mkxp-z**（MRI Ruby 3.1），**不是 JoiPlay**。
- **加密已还原**（ppguard = 26B 头 + IETF ChaCha20，**实际加密 46,561/46,602 个条目**，含全部 ogg/png）；
  解密器/密钥/明文仅本地 `work/ppguard/`，不入库 → [docs/05](docs/05-加密方案还原.md)。
- **可装变体**（`work/` 下，不入库；安装与取舍见 [docs/08](docs/08-安装与变体说明.md)）：
  | APK | 引擎 | 数据 | MIDI | 状态 |
  |---|---|---|---|---|
  | `PKSA-direct.apk` | SAplay 原版 | 加密·外置 | 无 | 基线对照（MuMu 标题✔） |
  | `PKSA-deploy.apk` | SAplay 原版 | 加密·内嵌 | 有 | 保护原样（MuMu 标题✔） |
  | `PKSA-deploy-plain.apk` | SAplay 原版 | **全量明文**·内嵌 | 有 | **日常推荐**：真机真标题✔、热启动 22.8–23.9s、新封面✔ |
  | `PKSA-deploy-plain-b9.apk` | 自编 -O2 mkxp-z + fork API + pathCache v2 + **窗口几何修复** | 全量明文·内嵌 | 有 | **B 线正式包**：真机首启居中✔、热启动 23.1/23.4s |
  | `PKSA-deploy-slim-final.apk`（nowebp4） | b9 引擎 | **slim 明文·保留 PNG·GBK 名字正确**（删无用+PNG无损再压+OGG/OGV降码率） | 有 | **体积首选**：1031.9MB（−44%）、真机标题✔NPC✔、走路58fps、存档自动备份✔（docs/09） |
  | ~~slim-webp（1048MB）~~ | b9+webp SDL2_image | slim·PNG→WebP | 有 | **作废**：Ruby 层 `File.exist?`/`Dir.glob("*.png")` 认不到 `.webp` → 标题黑屏；`IMG_INIT_WEBP` 仅必要非充分（docs/09） |
  | ~~b/b2/b3/b4/b5~~ | — | 半明文/缺 fork API | — | **作废**： Marshal 崩溃或鼠标 API 缺口（docs/04、06） |
  | ~~b6/b7/b8~~ | 上游引擎 | 全量明文 | 有 | **作废**：首启渲染区左下（resize_screen 缩 EGL surface；be160d8 修复见 b9） |
- **性能实测**：
  - 真机（Snapdragon 710）A 线热启动 **22.8–23.9s**、B 线 b6 **22.1 / 24.2s** → **同设备 A/B 持平**：
    弱 CPU 上热启动大头是 Ruby/Essentials 初始化（两引擎都有磁盘 pathCache，扫描已不是瓶颈）；
    B 线价值在全开源引擎与 GPL 合规路径，不在速度；图像法墙钟，干净标题参考图 + logo 裁剪框；
  - 真机局内渲染 **≈54–57fps**（b6：标题 56.6 / 局内 idle 57.1 / 走路 54.3，免 root SurfaceFlinger
    present 时间戳法，`tools/measure-fps.ps1`）；偶发 ~300ms 单帧停顿待查；
  - MuMu（宿主 CPU 翻译 arm64）：外置 FUSE 冷扫描 **≈155s** → 私有 ext4 **≈8s（≈19×）**；暖机热启动 ≈4.2s；
    首启一次性解压 46,602 文件 ≈87s；**跨设备不比绝对值，只比同设备 A/B 差值**；
  - B 线弱 CPU 收益来源：pathCache v2 磁盘缓存命中跳过 4.6 万文件扫描（上游原本只有内存 map）+
    全量明文消除运行时 ChaCha20 解密；b6 真机对照见 docs/04；
  - MIDI：SAplay 缺 `libfluidsynth.so.3` → 23 首 mid-only BGM 无声；现注入自编 c++_static fluidsynth（[docs/07](docs/07-MIDI与fluidsynth.md)）。
- **B 线全开源链路**：submodule 钉住 reworked `a36f0d6` + 契约补丁（1 处 JNI 导出改名）+
  **SAplay fork Ruby API 补齐**（`System.mouse_in_window/mouse_x/mouse_y/scroll_v`、`Marshal.neverload`，
  扫 949 个脚本体确认无其余缺口）+ **clean-room 磁盘 pathCache（stamp v2）** +
  CI 符号门禁（300+ 符号对照 SAplay 库存）；`-O2` 与 `o3lto` 均 CI 绿。详见 [docs/06](docs/06-B线自编引擎.md)。
- 部署完整性三重断言：计数 46,602（`expectedFiles>0` 才生效）/ 文件名 U+FFFD / Scripts.rxdata 存在
  （zip 名是 **GBK 无 UTF-8 标志**，必须 `ZipInputStream(in, GBK)`；坑与证据见 [docs/04](docs/04-MuMu环境与性能测量.md)）。
- **验收纪律**：运行验收以**截图目视/图像比对**为准（logcat 只作辅助；vivo 仅放行 E 级日志）；
  首启截图须排除系统弹窗（Android 11 通知授权曾遮挡标题造成误判）。

## 路线（详见 PLAN.md）

- **A 线（主，自用合规）**：复用作者 SAplay 原生引擎，重打包成数据内嵌/自管理独立 APK。
- **B 线（性能主线）**：明文脚本 + 自编优化 mkxp-z drop-in；全开源构建配方在仓库。
- **C 线（兜底）**：联系作者获取引擎源码/授权（mkxp-z GPLv2，SAplay 未开源属许可证违规）。

## 目录

- `docs/` 鉴定/调研/取证/实测/安装文档（结论带证据与坑）
- `tools/` 构建、注入、CI 产物下载、MuMu 测试与计时脚本
- `app-shell/` DeployActivity 源码 + manifest 变体 + JNI stubs
- `engine/` mkxp-z-android-reworked submodule（钉住 commit）
- `engine-patches/` SAplay 契约覆盖补丁 + apply-patches.sh（o2/o3lto）
- `.github/workflows/` engine.yml（自编引擎+符号门禁）、fluidsynth.yml（MIDI 库+SONAME/依赖门禁）
- `vendor/saplay-exports/` SAplay 库存库导出名列表（符号门禁基线；作者二进制不入库）
- `work/` 本地产物（APK/明文/密钥/CI 下载），gitignore

## 审计结论与最终可用包（2026-12-03 05:0x）

- **可用包**：`work/PKSA-final-oldeng.apk`（vc10368 壳 + 引擎 `403682b` + 无 compat + 免复制 + 全屏 + skipintro + extguard），
  真机验证：冷启动全屏、标题正常、按确认进存档菜单（`work/shots/final-oldeng.png`）。
- **已知问题（已定位，未修完）**：
  1) 引擎 `134101f` 的 `fsResolveDirAlias` 目录别名解析会破坏输入/场景判定 → 暂用 `403682b`；
  2) `tools/pksa_android_compat.rb` 的 `File.exist?`/`Dir.glob` 覆盖会破坏标题交互 → 默认不加载（已从 zip 移除）。
- **审计文档**：docs/14（引擎 25 项，P0 GIF 崩溃等已修）、docs/15（壳/打包 38 项，含触摸/输入定位全过程）、docs/16（脚本 22 项）。

## 审计交付状态（2026-12-03 05:3x）与交接（本会话工具预算耗尽）

### 已完成（可证据追溯）
- 三份审计文档：docs/14（引擎 25 项）/ docs/15（壳与打包 38 项）/ docs/16（脚本 22 项），全部带 文件:行 证据。
- 已修并验证：引擎 P0（GIF 越界抛指针→terminate）、P1（GBK 别名/FileInt 幂等）、`System.listdir`；
  壳层 P0（`.part` 从不 rename、缺 configChanges）、API30 备份恢复、打包契约校验；
  沉浸式全屏（无状态栏/导航栏）；免复制挂载（首启 2.3s、省 1GB）。
- 可用包：`work/PKSA-final-oldeng.apk`（vc10368）：免复制 + 全屏 + 跳过文字过场 + extguard + ext 目录，
  真机已验证**冷启动全屏、标题正常、按确认进存档菜单**（work/shots/final-oldeng.png、work-menu.png）。

### 未完成（已精确定位，附最小复现与修复方向）
1. 引擎 `38f2a64`/`e3fea44` 批次（listdir 绑定 / FileInt pos-seek-close 重写）导致标题菜单确认后无效 →
   从 `403682b` 基线二分：先禁 listdir 绑定，再回退 FileInt 重写。
2. fd 模式下**读档/新游戏后回到标题**（菜单可进、进游戏失败）→ 先验证 copy 模式是否同样；
   再查 `ensureRuntimeDirs` 物化样例存档与 `PHYSFS_setWriteDir` 的写路径是否与游戏 `存档/` 读取一致。
3. `pksa_android_compat.rb` 已移除，仅需把「写模式自动 mkdir -p」做成安全子集单独加载。

### 交接顺序
先修 1（否则所有交互验证都不可靠）→ 再修 2 → 最后重跑 docs/14 V1–V12 与 docs/15 待验项 → 更新 README → 出最终包。
