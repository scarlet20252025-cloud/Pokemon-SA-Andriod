# Pokemon-SA-Andriod

把《宝可梦 SA》（Pokémon SA / The Story of Ash，作者：B站 裘老板）2.3.1 做成**独立原生安卓 APK**：
一个安装包直接进游戏，不再需要「SAplay 播放器 + 手动解压 2.5GB 数据 + 手动选目录」的三件套。

> 本仓库只放**代码、脚本、文档与构建配方**。游戏本体素材（2.4GB，版权属作者与任天堂）不入库。
> 产物 APK 含作者素材与（A 线）作者引擎二进制：**仅个人自用/小范围分享**；公开发布前需作者授权 + GPL 合规。

## 现状（2026-12-01，MuMu 12 / Android 15 实测）

- 引擎鉴定：RPG Maker XP（RGSS1）+ Pokémon Essentials v20.1，跑 **mkxp-z**（MRI Ruby 3.1），**不是 JoiPlay**。
- **加密已还原**（ppguard = 26B 头 + IETF ChaCha20）；解密器/密钥/明文仅本地 `work/ppguard/`，不入库 → [docs/05](docs/05-加密方案还原.md)。
- **四个可装变体**（`work/` 下，不入库；安装与取舍见 [docs/08](docs/08-安装与变体说明.md)）：
  | APK | 引擎 | 脚本 | MIDI | 状态 |
  |---|---|---|---|---|
  | `PKSA-direct.apk` | SAplay 原版 | 加密 | 无 | 基线对照，标题验证✔ |
  | `PKSA-deploy.apk` | SAplay 原版 | 加密 | 有 | 数据内嵌+首启私有 ext4，标题验证✔ |
  | `PKSA-deploy-plain.apk` | SAplay 原版 | 明文 | 有 | **个人性能首选**，标题验证✔ |
  | `PKSA-deploy-plain-b.apk` | 自编 -O2 mkxp-z | 明文 | 有 | B 线 drop-in，标题验证✔ |
- **性能实测**（MuMu 翻译环境，相对值有效）：
  - 冷启动大头 = 外置 FUSE 上 4.6 万文件 pathCache 扫描 **≈155s** → 私有 ext4 **≈8s（≈19×）**；
  - 首启一次性解压 46,602 文件 ≈87s；二启起 marker 命中直进；
  - 热启动（ext4+明文）wall **≈4.2s**（pathCache 载入 1.2s + Ruby 2.5s）；
  - **B 线当前热启动 ≈15s**：pathCache 磁盘缓存是 SAplay 私有增量，上游只有内存 map →
    每次启动全量扫描 ≈8s；clean-room 磁盘缓存补丁进行中（docs/04）。补上之前日常自用首选 A 线明文包；
  - 明文脚本消除 ppguard 运行时 ChaCha20 解密与随机 seek 密钥流重算；
  - MIDI：SAplay 缺 `libfluidsynth.so.3` → 23 首 mid-only BGM 无声；现注入自编 c++_static fluidsynth（[docs/07](docs/07-MIDI与fluidsynth.md)）。
- **B 线全开源链路已通**：submodule 钉住 reworked `a36f0d6` + 契约补丁（仅 1 处 JNI 导出改名）+
  CI 符号门禁（300+ 符号对照 SAplay 库存）+ `-O2` 产物 drop-in 装机跑通；`o3lto` profile 可 dispatch。
  详见 [docs/06](docs/06-B线自编引擎.md)。
- 部署完整性三重断言：计数 46,602 / 文件名 U+FFFD / Scripts.rxdata 存在（zip 名是 **GBK 无 UTF-8 标志**，
  必须 `ZipInputStream(in, GBK)`；坑与证据见 [docs/04](docs/04-MuMu环境与性能测量.md)）。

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
