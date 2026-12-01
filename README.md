# Pokemon-SA-Andriod

把《宝可梦 SA》（Pokémon SA / The Story of Ash，作者：B站 裘老板）2.3.1 做成**独立原生安卓 APK**：
一个安装包直接进游戏，不再需要「SAplay 播放器 + 手动解压 2.5GB 数据 + 手动选目录」的三件套。

> 本仓库只放**代码、脚本、文档与构建配方**。游戏本体素材（2.4GB，版权属作者与任天堂）不入库。

## 现状（2026-12-01）

- 引擎鉴定完成：RPG Maker XP（RGSS1）+ Pokémon Essentials v20.1，PC/安卓均已跑在 **mkxp-z**（MRI Ruby 3.1）上，**不是 JoiPlay**。
- **加密已还原**（ppguard = 26B 头 + IETF ChaCha20；解密器与明文仅本地 `work/ppguard/`，不入库）→ 见 [docs/05](docs/05-加密方案还原.md)。
- **MuMu 基线验证通过**：原版 SAplay + 外置数据在 Android 15 模拟器进标题画面；冷启动大头 = FUSE 上 4.6 万文件 pathCache 扫描（≈155s）。
- A 线产物：`PKSA-direct.apk`（直启免选目录）、`PKSA-deploy.apk`（2.4GB 数据内嵌 + 首启解压到私有 ext4）、`PKSA-deploy-plain.apk`（明文脚本零解密开销，构建中）。
- B 线（性能主线）：自编 -O2 mkxp-z 替换引擎 .so + 补 fluidsynth（SAplay 缺 MIDI）；JNI 契约已摸清（native 用方法名回调，无硬编码类路径）。
- 详见 [docs/01-事实鉴定](docs/01-事实鉴定.md)、[docs/02-生态调研](docs/02-生态调研.md)、[docs/03-SAplay取证](docs/03-SAplay取证.md)、[docs/04-MuMu环境与性能测量](docs/04-MuMu环境与性能测量.md)、[PLAN](PLAN.md)。

## 路线（详见 PLAN.md）

- **A 线（主）**：复用作者已编译的 SAplay 原生引擎，重打包成数据内嵌/自管理的独立 APK。
- **B 线（并行）**：逆向 POKE-PROTECT 解密 → 在开源 mkxp-z 安卓移植上复刻，走全开源构建。
- **C 线（兜底）**：联系作者获取引擎源码或官方独立包合作。

## 目录

- `docs/` 调研与鉴定文档（结论带证据）
- `tools/` 环境安装与打包脚本
- `app/` （待建）安卓壳工程
- `engine/` （待建）引擎源码/补丁
