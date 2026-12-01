# 04 · MuMu 测试环境与性能测量（2026-12-01 实测）

## 环境事实

- MuMu Player 12（DisplayVersion 6.8.7.0），安装于 `E:\Program Files\Netease\MuMu Player 12`。
- 实例 1「MuMu安卓设备-1」：**Android 15（SDK 35）**，`ro.product.cpu.abilist = x86_64,arm64-v8a,x86` → **arm64 翻译可用**（SAplay 仅 arm64-v8a，可运行）。
- adb：`127.0.0.1:16416`（端口来自 `vms\MuMuPlayer-15.0-1\configs\vm_config.json` 的 `adb.host_port`）。用 `E:\Android\Sdk\platform-tools\adb.exe`。
- 管理器：`nx_main\MuMuManager.exe info -v 1` / `control -v 1 launch`。
- **坑：nx_main 会自更新**（MuMu-setup-nxmain-* 进程），期间 launch 报 `mainnx connect failed`；等 setup 进程退出再 launch（tools/mumu-relaunch.ps1）。
- 虚拟化：VBox 系（VBox.log），hyperv_enabled=false，AMD Ryzen 7 7735H 上正常运行。
- 存储：/data 125G（thin，114G 可用）；/storage/emulated/0 走 **FUSE**；共享文件夹 `$MuMu12Shared`（宿主 `vms\<inst>\private_shared`）。
- **toybox unzip 解不了游戏 zip**（`Invalid entry name`）→ 改用 adb push 已解压目录（46k 文件）。
- adb push 实测 ~12 MB/s（2.5GB zip 用 200s）。
- **无 su**（桌面有 KernelSU 图标但 shell 未授权，`su` 不在 PATH）→ 不走 root 方案。
- 权限：`appops set com.saplay.rpgm MANAGE_EXTERNAL_STORAGE allow` 已授。
- SAplay 1.3.0 已装；`am start -n com.saplay.rpgm/.MainActivity` 可绕过书架直启（数据在默认路径 /storage/emulated/0/mkxp-z 时）。
- 无数据直启会被 `SaplayPackage.isOfficial` 拒绝并 finishAffinity（回桌面）——符合预期。

## 本机脚本坑（DSH pwsh 工具实为 Windows PowerShell 5.1）

1. 无 BOM 的 UTF-8 .ps1 被按 ANSI 读 → 中文路径/字符串乱码。**脚本一律 ASCII，或加 BOM**。
2. 原生命令 stderr + `2>&1` + `$ErrorActionPreference='Stop'` 会把警告当终止错误 → 脚本用 `Continue` + 显式 `$LASTEXITCODE` 检查。
3. apktool 3.0.3 的 apktool.yml `versionCode` **不能带引号**（NumberFormatException）。

## 性能测量方案（相对值有效，MuMu 有 x86 翻译噪声）

统一条件：同分辨率/同 mkxp.json（可临时开 printFPS 看 logcat）、同存档点、每项跑 3 次取中位。

| 组 | 引擎 | 数据位置 | 隔离变量 |
|---|---|---|---|
| a | SAplay 原版 .so | 外置 FUSE | 基线（用户现状） |
| b | PKSA-direct（同 .so） | 外置 FUSE | 壳改动无回归 |
| c | PKSA-deploy（同 .so） | 私有 ext4 | **存储收益** |
| d | B 线自编 -O2 引擎 | 私有 ext4 | **编译/JIT 收益** |

指标：冷启动到标题画面秒数、菜单/背包打开耗时（input keyevent + screencap 时间戳）、logcat printFPS 平均帧率、进出门加载时间。

## Ruby JIT 现状

mkxp-z/ruby 官方分支最高 **mkxp-z-3.1.7**（无 3.2/3.3）→ arm64 YJIT 无现成移植，升级需自行 port（工作量大，暂列远期）。近期性能杠杆 = 存储 + 编译优化 + mkxp-z 配置。
