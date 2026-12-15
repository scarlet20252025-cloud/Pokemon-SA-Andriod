# 宝可梦MAB（Pokémon Mind & Body 0.2.10）安卓移植包

- 文件：`PKSA-mindbody-vc10506.apk`（782 MB）
- 包名：`com.saplay.mindbody` · 应用名：宝可梦MAB
- versionCode：10506 · versionName：0.2.10
- SHA-256：见本目录 `PKSA-mindbody-vc10506.apk.sha256`
- 存储方式：Git LFS（`release-artifacts/**/*.apk`），克隆后 `git lfs pull` 取实体

## 包含内容

- 汉化：消息表 6376 条（图鉴正文 / 宝可梦名 / 招式 / 道具 / 训练家名）、
  插件 `_INTL` 1128 条 + 插件提示 120 条 + 任务数据与 UI 143 处；
  `Data/PluginScripts.rxdata` 已按翻译后的 `Plugins/**/*.rb` 重新编译
- 键位（本作 RGSS1）：使用 C / 返回 X / 行动 Z / 跳跃上 A / 跳跃下 S / 特殊 D /
  AUX1 Q / AUX2 W
- 崩溃修复：`Settings::RIPPLE_ANIMATION_ID` 未定义（常磐森林 NameError）已加保护；
  12 个缺失 `Settings::` 常量由 `PKSA Compat Defaults` 插件兜底
- 引擎：作者原版 mkxp-z（提取式部署，首次启动解压约 30–40 秒）

## 安装

- `adb install -r PKSA-mindbody-vc10506.apk`，或传到手机直接安装
- 与「宝可梦SA」`com.saplay.rpgm` 并存，不冲突
- 存档位置：`/data/user/0/com.saplay.mindbody/files/File A.rxdata`（覆盖安装不丢）

## 分支

本分支（`release/mindbody-vc10506`）只放发布产物，代码在 `port/xinling-yu-shenti`。
