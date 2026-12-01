# Pokemon-SA-Andriod

把《宝可梦 SA》（Pokémon SA / The Story of Ash，作者：B站 裘老板）2.3.1 做成**独立原生安卓 APK**：
一个安装包直接进游戏，不再需要「SAplay 播放器 + 手动解压 2.5GB 数据 + 手动选目录」的三件套。

> 本仓库只放**代码、脚本、文档与构建配方**。游戏本体素材（2.4GB，版权属作者与任天堂）不入库。

## 现状（2026-12-01）

- 引擎鉴定完成：RPG Maker XP（RGSS1）+ Pokémon Essentials v21 系，PC/安卓均已跑在 **mkxp-z**（MRI Ruby 3.1）上，**不是 JoiPlay**。
- 关键障碍：`Data/Scripts.rxdata` 与 `Data/PluginScripts.rxdata` 被作者自定义加密（POKE-PROTECT，magic `CRACKERS-ASS-HOLE`），只有作者的引擎（PC Game.exe / SAplay 的 .so）能解密。
- 详见 [docs/01-事实鉴定.md](docs/01-事实鉴定.md) 与 [PLAN.md](PLAN.md)。

## 路线（详见 PLAN.md）

- **A 线（主）**：复用作者已编译的 SAplay 原生引擎，重打包成数据内嵌/自管理的独立 APK。
- **B 线（并行）**：逆向 POKE-PROTECT 解密 → 在开源 mkxp-z 安卓移植上复刻，走全开源构建。
- **C 线（兜底）**：联系作者获取引擎源码或官方独立包合作。

## 目录

- `docs/` 调研与鉴定文档（结论带证据）
- `tools/` 环境安装与打包脚本
- `app/` （待建）安卓壳工程
- `engine/` （待建）引擎源码/补丁
