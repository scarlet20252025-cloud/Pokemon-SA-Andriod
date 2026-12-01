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

## 基线实测（M2.5，2026-12-01 16:42–16:46）

- 原版 SAplay 1.3.0 + 外置 FUSE 数据（46,602 文件）→ **标题画面成功渲染**（work/mumu-title4.png）。
- 冷启动时间线：am start 16:42:24 → SDL main 16:42:24.77 → RGSS1 判定 16:42:25 →
  **pathCache 扫描 46,604 条写盘 16:44:59（≈155s，FUSE 上 4.6 万文件 stat 是冷启动大头）** →
  Ruby 脚本跑起 16:45:04 → 标题可见 ≈16:45:3x。合计 ≈3 分钟（MuMu 翻译环境；真机会快但 FUSE 扫描仍在）。
- pathCache 有磁盘缓存 `.saplay_pathcache.bin` → **二启应显著快**，测量时区分冷/热。
- **MIDI 缺失**：`Failed to load libfluidsynth.so.3. Midi playback is disabled.` → SAplay 未带 fluidsynth，
  .mid BGM 无声。B 线自编引擎需补 libfluidsynth（deps 里有 SDL2_sound 但 fluidsynth 另计）。
- MediaProvider 持续高 CPU（索引外置目录）+ 每次写日志报 quota xattr 错误 → 外置 FUSE 的额外系统开销证据；
  私有 ext4（M4）应消除这两项。
- 推送实测：adb push 目录 46,602 文件 5.3 MB/s / 457s；单 zip 12.1 MB/s / 200s。

## M4 deploy 变体实测（2026-12-01 16:53–16:55，私有 ext4）

- 时间线：进程起 16:53:04.7 → DeployActivity 显示 +2.6s → assets zip 解压 46,602 文件 ≈87s（一次性）→
  MainActivity 16:54:34 → SDL main 16:54:35.9 → **pathCache 冷扫描写 46,196 条 16:54:44.9 ≈8s** →
  Ruby 脚本跑起 16:54:49.8。
- 对比：**FUSE 冷扫描 ≈155s → ext4 冷扫描 ≈8s（≈19×）**；部署后冷启动（不含一次性解压）≈16s，
  基线外置 FUSE 冷启动 ≈180s。二启 marker 命中直进 MainActivity，热启动待测。
- 坑 1：首版 DeployActivity 的 zip-slip 防护用 `name.contains("..")`，误杀 404 个合法文件名
  （`Silph Co..ogg`、`intro-sad..ogg` 等）→ 改 canonical path 包含校验 + expectedFiles 计数断言
  （构建脚本从 zip 中央目录注入期望值，部署不完整直接报错）。
- 坑 2：PS 5.1 `Get-Content -Raw` 按 GBK 读无 BOM 的 UTF-8 java 源 → 回写后中文全毁、javac 报
  「未结束的字符文字」。脚本内读 UTF-8 源一律 `[System.IO.File]::ReadAllText`。
- MuMu 的 adb 可 `adb root`（userdebug），能直接查 `/data/data/<pkg>/files` 核对部署完整性；
  但 adb shell 输出是 UTF-8，PS 控制台按 GBK 解码会乱码——取清单用 exec-out 或先改 OutputEncoding。
- MIDI 仍缺（libfluidsynth.so.3），B 线处理。

## 坑 3：zip 文件名是 GBK 无 UTF-8 标志（2026-12-01 17:1x，第三轮复测才定位）

- 作者 zip 的非 ASCII 文件名是 **GBK 字节、flag bit 0x800 未置**（本地头实测
  `Blue\xa1\xafs` = GBK 的 `Blue’s`）。Java `ZipInputStream` 默认 UTF-8 → 5,803 个名字变 U+FFFD，
  其中 401 个因替换串碰撞互相覆盖 → 磁盘 46,201 / 期望 46,602，游戏缺资源但能进标题（ASCII 资源齐全）。
- **Python 3.14 的 zipfile 会自动回退解码出正确中文**，导致"zip 与 Windows 目录差集为 0"的假阴性；
  判编码必须读本地头原始字节（`header_offset+30` 起 namelen 字节），别信任何高层库的解码结果。
- 修复：`new ZipInputStream(in, Charset.forName("GBK"))`（带 UTF-8 标志的条目仍按 UTF-8）+
  名字含 U+FFFD 立即抛错 + expectedFiles 计数断言。三重防线后部署不完整会在首启直接报错而非静默缺资源。
- 教训：跨语言 zip 互操作，**文件名编码是第一公民**；Windows 解压目录"看起来对"不代表 zip 字节是 UTF-8。

## 验收链第一轮（2026-12-01 17:3x，GBK 修复后）

- plain（SAplay 引擎+明文）：部署 46,602 完整、pathCache 46,605、进标题；**热启动 wall 4.2s**
  （pathCache 载入 +1.2s、Ruby +2.5s）。对照：FUSE direct 热启动缓存载入 3.7s（同量级，ext4 略优且无 FUSE 系统开销）。
- plain-b（**自编 -O2 引擎 drop-in** + 明文）：部署完整、SDL_main/RGSS1/Ruby 全跑通进标题 →
  **B 线两 so 替换成立**（冷启动 MainActivity→Ruby ≈13s，与 SAplay 引擎同量级）。
- 坑 4：**MuMu 虚拟机在连续第三轮 2.4GB 装机期间崩溃**（adb 端口拒连、VM headless 进程消失）。
  主机可用内存当时被 apktool 4G heap + jar 重写 + VM 挤到 ~4GB 以下。对策：构建与装机尽量串行、
  崩溃后用 `MuMuManager.exe control -v 1 launch` 重启（数据在 VM 镜像里不丢，但 app 私有目录随卸载清）。
- 坑 5：PS 5.1 读无 BOM 的 .ps1 按 ANSI → 脚本里的中文正则静默失效（measure-boot 把"载入"判成 scan、
  护栏漏中文报错）。**工具脚本一律 ASCII 源码**，中文匹配用运行时 `[char]` 码拼。

## 终验链（chain2，2026-12-01 17:5x–18:1x，VM 重启后）

- plain 终版（vc10311，含 fluidsynth 预加载）：**MIDI loaded ok**（logcat 不再报 disabled）；标题渲染✔。
  热启动 wall 10.7s（VM 刚重启、页缓存冷）；chain1 同构包在暖 VM 上 wall 4.2s → **暖机热启动 ≈4-6s**。
- plain-b（自编 -O2 引擎 + fluidsynth）：**MIDI loaded ok**、部署 46,602 完整、进标题✔；
  但热启动 wall **15.0s / 6.2s（两次）**，明显慢于 A 线。
- **根因（关键性能发现）**：pathCache **磁盘**缓存是 SAplay 作者 fork 的私有增量
  （`.saplay_pathcache.bin` + 中文日志）；上游 reworked 只有内存 case-fold map
  （filesystem.cpp createPathCache）→ B 线每次启动全量 stat 4.6 万文件（ext4 ≈8s）。
  对策：clean-room 给上游补磁盘持久化 pathCache（engine-patches 覆盖补丁，子代理进行中）；
  补上之前 **日常自用首选 A 线明文包**（有磁盘缓存 + 零解密），B 线作全开源兜底。
- MuMu 翻译环境 + VM 冷暖状态使热启动绝对值有 ±3s 噪声；跨变体对比需同 VM 状态连测。
- enc 终版（保护原样 + fluidsynth）：**MIDI loaded ok**、check ok、设备文件计数 **46,607**
  （46,602 游戏文件 + marker/pathCache/首启生成物）；冷扫描写缓存 +18s、Ruby +25s；
  热启动 load +2.2s / ruby +6.1s / wall **8.5s**。三变体终验全绿（chain2 DONE 18:1x）。
- b2（pathCache 补丁首版 dac8769）：首启 `wrote 46605 entries to disk`✔、缓存文件 3.9MB 落
  `files/.mkxp_pathcache.bin`✔；但**每次热启动仍重扫**（`stale or missing`）→ wall 6.1–6.5s。
  根因：游戏每靴写 `截图/errorlog.txt`（及 Save/），stamp 在扫描后采样、游戏随后改目录 → 永久失效。
  修复规格已派子代理：stamp 排除 Save/截图/errorlog/*.log 子树与计数；复测预期 load 命中 + wall ≈4–5s。
- **真机接入（2026-12-01 19:18，用户提供备用机）**：vivo V1824A（PD1824）/ Android 11 / SDK 30 /
  arm64-v8a / 1080x2340 / RAM 11.7GB / /data 剩余 179G / USB serial `6e870b85`。
  MuMu 因主机内存不足（用户游戏+浏览器占用）两次掉线后改用真机——**真机数字才是最终性能依据**
  （MuMu 为 x86_64 翻译 arm64，绝对值无参考意义）。`test-on-mumu.ps1` 已加 `-Serial` 支持 USB 真机。
  真机复测顺序：b3（自编引擎+stamp v2）→ plain（A 线对照），各首启+两次热启动。

## 真机首轮暴露的重大误判与根因（2026-12-01 19:3x）

- **B 线此前所有"进标题✔"均为误判**：复核 `work/shot-b2.png` 与真机 `shot-real-b3.png`，画面是
  游戏错误弹窗 `TypeError: incompatible marshal file format ... 67.82 given`（67,82='C','R'=CRACKERS 魔数）。
  验收护栏只查 logcat「Ruby 已启动 + 无 FATAL + 部署计数」，**没有目视截图**；Ruby 启动≠进标题。
  教训：运行验收必须以截图目视/图像比对为准，logcat 只作辅助。
- **根因**：ppguard 实际加密 **46,561 个条目**（几乎全部资产：Scripts/PluginScripts、275 个
  `Data/*.rxdata/.dat`、以及全部 ogg/png 等音频图像）。v1 `make_plain_zip.py` 只解密前 2 个；
  SAplay 引擎在 PHYSFS 读时按魔数逐文件解密，故 A 线（含"明文"包）一直正常——
  **A 线"零运行时解密"此前完全不成立**（每次读任何资产都解密）。
  上游 mkxp-z 无 ppguard → B 线在 `StartGame load_data` 读 `Data/Actors.rxdata` 时拿到 CR 头直接 TypeError。
- **修复**：`make_plain_zip.py` v2 对全部 CR 魔数条目离线解密（cryptography C 级 ChaCha20，
  与参考实现自校验；`.rxdata/.dat` 逐条校验 Marshal 4.8 头，其余校验不再含 CR 魔数），
  重建 plain 与 b4（inject 自编引擎）；真机双变体复测中。
- **vivo logcat 受限**：shell 读不到 app 的 SDL/mkxp 日志（measure-boot 全 TIMEOUT 但游戏实际在跑）→
  新增 `tools/measure-boot-real.ps1`：force-stop→am start→每 2s screencap 与已知标题参考图做
  MAD 比对（`tools/imgdiff.py`，128x64 灰度），命中即记 wall-to-title。真机性能以该墙钟为准。

## 真机终轮（2026-12-01 20:0x–20:1x，全量明文 vc10314）

- **b4 假失败**：解压实际 46,602 完整，但上轮构建 `expectedFiles=0`（.NET 静态 API 用进程 cwd 解析
  相对 GameZip 失败）触发 `部署不完整: 46602/0`。修：build-standalone 先 `Resolve-Path`；
  DeployActivity 断言改 `expectedFiles > 0` 才生效（0=未注入）。
- **b5（全量明文+上游引擎）新缺口**：数据加载已修好，但标题场景报
  `NoMethodError: undefined method 'mouse_in_window' for System:Module`（Easy Mouse System 插件）——
  SAplay fork 给 Ruby 加了上游没有的鼠标 API。已派子代理扫全脚本 fork API 缺口并在
  engine-patches 层补齐（docs/06）。**B 线在补齐前不可用**。
- **A 线 plain 真机真标题✔**（首次目视确认）：`work/shot-real-plain-clean.png` = Pokémon SA logo +
  宝可梦SA经典版 + 角色 + 触摸键。首启被 Android 11「通知授权」弹窗遮挡（`shot-real-plain.png`），
  `adb shell input tap 1170 660`（禁止）后留干净参考图。**首启截图验收必须排除系统弹窗**。
- 图像法标定：弹窗 vs 干净标题 MAD≈81；标题角色有待机动画，参考图与热启动帧相位不同 →
  阈值取 20（弹窗 81 远大于 20，安全分离）。链内以含弹窗截图为参考的两轮 plain 测量 TIMEOUT 属预期作废。
- 待补：干净参考图下 plain 热启动×2 墙钟；B 线补齐 fork API 后的 b6 真机对照。
- **A 线真机热启动实测（20:19–20:20，干净参考图）**：wall-to-title **22.8 / 23.3 / 23.3 / 23.9s**
  （MadMax 20 与 35 两档结果一致 → 非动画相位偏差）。vivo V1824A = Snapdragon 710（2019 中端），
  单核远弱于 MuMu 宿主 Ryzen 7735H → **真机 23s 与 MuMu 4.2s 不矛盾，是 CPU 差距**；
  跨设备对比只看同设备内 A/B 差值。测量含 ≤2s 轮询粒度开销。
  推论：B 线若 pathCache v2 命中省掉 4.6 万文件扫描（SD710 上估 8–15s），真机热启动有望降到 ≈10–15s，
  **B 线在弱 CPU 真机上的收益比 MuMu 上更大**——待 b6（fork API 补齐）实测确认。

## 真机安装门禁（2026-12-01 20:4x，b6 装机时暴露）

- vivo 的 adb streamed install 对**未知来源大 APK** 会弹 GUI「安全守护/外部来源应用/继续安装」，
  adb 侧表现为 install 长时间挂起（不是失败）；需 `input tap 540 2210` 放行。此前 b3/b4/b5/plain
  能 Success 是因为当时该门禁未触发（同签名已装过/系统缓存信任），**卸载重装后会再触发**。
- 首启还有 Android 11「通知授权」弹窗（允许/禁止/更多设置），`input tap 540 1930` 选禁止；
  不关会遮挡标题截图并污染图像法参考图。两个弹窗坐标基于 1080x2340。
- 教训：真机自动化链必须在 install 与首启后各做一次**画面探针**，发现系统弹窗即点掉；
  只信 adb 退出码会把「挂在门禁」误判成「安装慢」。

## B6 真机真标题✔（2026-12-01 20:44，B 线首次真机进标题）

- `work/shot-real-b6.png`（sha256 a4482b03…）目视：Pokémon SA logo + 宝可梦SA经典版 + 角色 + Pikachu + 触摸键，
  无错误弹窗。引擎 = 上游 -O2 + fork 鼠标面补丁（CI 46645710377）+ pathCache v2；数据 = 全量明文。
- 装机时被 vivo「外部来源/继续安装」GUI 门禁挂起（见上节），点掉后 install Success；首启通知弹窗已点禁止。
- 热启动对照（干净参考图 MadMax 35）跑完后补数字；A 线同设备基线 22.8–23.9s。

## 图像法标定修正（2026-12-01 20:5x）：标题角色每靴随机 + 跨引擎布局不同

- 复核发现**标题训练家阵容每靴随机**（b6 20:44 老者/钓客/蓝帽 vs 20:52 绿帽/工人/绿裙），
  全帧 MAD 跨靴恒 ≈95 → 全帧法对 B 线不可用（此前 b5「mad=0.0」实为同一错误弹窗自比）。
- **跨引擎布局也不同**：SAplay 与上游的标题画面在 2340x1080 上的位置/缩放不一致
  （plain-clean vs b6 同裁剪框 MAD≈87）→ 参考图必须**同引擎同变体**自取。
- 修正：`imgdiff.py` 支持第 3 参裁剪框；`measure-boot-real.ps1` 加 `-Crop` 与开局 WAKEUP。
  标定（裁剪框 150,350,900,380 = logo+副标题，不含角色）：同引擎跨靴/跨光线相位 MAD≈10–13；
  部署/弹窗/锁屏 ≥112；跨引擎 ≈87 → **阈值 20 安全分离**。
- A 线此前 22.8–23.9s 为全帧法（SAplay 阵容固定，mad 9–12 通过），方法学注明即可，不重测。

## 真机 A/B 终局（2026-12-01 20:56，logo 裁剪图像法，MadMax 20）

- b6（上游 -O2 + fork API + pathCache v2 + 全量明文）热启动 **22.1s / 24.2s**（mad 8.8 / 4.9）。
- A 线 plain（SAplay 引擎 + 全量明文）热启动 **22.8 / 23.3 / 23.3 / 23.9s**（全帧法，阵容固定）。
- **结论：同设备 A/B 持平（≈22–24s）**。SD710 上热启动大头 = Ruby/Essentials 脚本初始化与标题资源加载，
  文件扫描已被两引擎各自的磁盘 pathCache 消除；全量明文已消除运行时解密。
  B 线收益不在速度，而在**全开源引擎 + GPL 合规路径 + 可继续优化（-O3/LTO、YJIT 远期）**。
- 相对最初「SAplay + 外置 FUSE + 手动选目录」体验的收益：免外部存储/免手动部署、冷扫描 155s→8s（MuMu 口径）、
  首启一次解压后二启直进、MIDI 有声、单 APK 交付。真机「改造前」基线未测（需外置推 2.4GB + FUSE 冷扫描），留作可选补测。

## 局内 FPS 与错位复现（2026-12-01 21:4x–21:5x，真机 SD710）

- 新工具 `tools/measure-fps.ps1`：SurfaceFlinger `--latency` 取 SurfaceView 层 present 时间戳
  （免 root，生产机可用），窗口内去重计数算 FPS + >33ms jank 数 + 最大间隔。
  层名必须取 `SurfaceView - com.saplay.rpgm/...MainActivity#0`（ActivityRecord/Background/Bounds 行无数据）。
- b6 实测：标题 idle **56.6fps**（jank5/maxgap300ms）；局内 idle **57.1fps**（jank6/217ms）；
  局内走路 **54.3fps**（jank5/300ms）。≈60 帧目标基本达成，偶发 300ms 单帧停顿待查（疑似 GC/流式读）。
- **用户澄清：游戏非触屏 UI，overlay 是虚拟按键**；直接点画面/存档框无效，只有按键按钮有效。
  标题菜单读作者自动存档无响应（疑似 2.3.0 存档与 2.3.1 脚本不兼容被静默拒绝），局内数据改走「新的冒险」。
- **错位冷启动复现✔**：`work/misalign-b6.png`（启动 30.8s）游戏区 1030x765 位于 (75,315)，
  居中应为 (655,157)；局内同样错位（`ingame-end-b6.png`），切后台再回才居中。根因补丁子代理进行中。
- 自动化链 `tools/real-ingame-chain.ps1`：重启→错位截图→标题→菜单→新的冒险→对话连确认→局内→
  走路 FPS（Start-Job 并发测量+12s 按住下键）→idle FPS。支持 -Activity（direct 基线用 MainActivity）。

## FUSE 基线实测（2026-12-01 22:4x，direct = SAplay 引擎 + 外置 FUSE）

- 冷启动到标题 **53.2s**（含 FUSE 冷扫描）；局内 idle **56.9fps** / 走路 **56.0fps**（jank6/250ms、6/417ms）。
- 对照 ext4 部署包：热启动 22–24s、局内 54–57fps → **FUSE 的代价在冷扫描与数据搬运（推送 32min@1.3MB/s），
  不在稳态帧率**（页缓存暖后两者持平）。改造收益 = 免 32min 搬运/免手动选目录/冷启动 53→22s/单 APK。
- A 线 SAplay 引擎首启**居中✔**（misalign-fuse.png），B 线上游首启左下 ⇒ 差异确在 native 尺寸消费（docs/06 M10）。
- vivo 安装门禁对 13MB 的 direct 也触发（继续安装 tap 540 2210）；direct 的 manifest label 出现 GBK 乱码
  （「瀹濆彲姊SA」）， cosmetic 待修。

## 左下错位真根因（2026-12-01 22:5x，MKXPDBG E 级日志实证）

- b8 诊断日志：init 时 liveWin=2267x1080（正确居中 scOffset=413x0），**7ms 后 liveWin=1024x768**
  （scSize=1024x768 scOffset=0x0）→ 渲染区=整个 1024x768 窗口，被 Android 停在左下 (75,315)。
- 根因：RGSS `Graphics.resize_screen`（Essentials 标题/Intro 设 512x384）走上游
  `REQUEST_WINRESIZE` → `SDL_SetWindowSize` → Android 上把全屏 SurfaceView 的 EGL surface
  缩成 512x384 点×2=1024x768 像素；SAplay fork 在 Android 忽略窗口几何故无此问题。
  此前 M10 的 checkResize 主动查询修的是「陈旧消息」，没修「窗口真被缩小」，故 b7 仍左下。
- 修复 `be160d8`：覆盖层 eventthread.cpp 在 __ANDROID__ 下忽略 REQUEST_WINRESIZE/
  WINREPOSITION/WINCENTER（只清 rqWindowAdjust 标志，内部 scRes 路径不变）；桌面行为不变。
- b8 局内 FPS 补测：走路 54.4 / idle 54.9（jank5/533ms、7/400ms），与 b6 同量级。

## 左下修复真机验收✔（2026-12-01 23:57，b9 = be160d8）

- `work/centered-b9.png`：首启（不切后台）标题**居中**，游戏区 ≈(490,85)..(1930,1080) 口径居中✔。
- MKXPDBG 双证据：init 与 8ms 后两次 checkResize 均 liveWin=2267x1080 / scOffset=413x0，
  **不再出现 1024x768 缩水**（对照 b8 日志第二条即缩到 1024x768）。
- 结论：`be160d8`（Android 忽略 REQUEST_WINRESIZE/WINREPOSITION/WINCENTER）为根因修复；
  M10 的 checkResize 主动查询保留作陈旧消息防线。b7 及更早 B 线包作废（左下）。

- **安装门禁死锁坑（2026-12-02 00:2x）**：`adb install` 在 vivo「继续安装」GUI 弹出期间**阻塞不返回**，
  因此「install 返回后再检查 pm path 再点门禁」的串行写法会死锁；必须**并发**点门禁
  （install 放后台 job，20s 后 input tap 540 2210），或人工点。b9/plain-v2 两次都靠人工/并发解死锁。

## 更正（2026-12-02 01:1x）：slim 首轮"真机验收"无效

- 00:50 的 slim 验收链启动时真机 USB 已掉线：uninstall/install/am start 全部失败，
  复连后链内 force-stop+launch 实际拉起的是**仍装着的 plain-v2（vc10315）**，
  故 verify-slim.png / 57.1/55.7fps / 23.6s 全是 plain-v2 的数字，**slim 当时并未装上真机**。
- 教训：验收链开头必须断言 `dumpsys package` 的 versionCode 等于目标 APK 的 versionCode
  （aapt2 dump badging 取），不等即中止；USB 掉线后的"成功"截图不可信。
- 01:1x 已重新真正安装 slim-final（vc10316）复验中；MuMu 侧同步装 slim 验收。

## slim 黑屏根因（2026-12-02 01:2x，真机 vc10316 实证）

- 症状：slim 首启即黑屏（触摸 overlay 在、进程活、无 Ruby 弹窗、E 级零日志）。
- 根因：上游 `main.cpp:343` `imgFlags = IMG_INIT_PNG | IMG_INIT_JPG`，**未初始化 WEBP**；
  slim 的 36,048 张 .webp 位图全部加载失败 → 场景无贴图全黑。
  （filesystem openRead 按 basename 匹配扩展名无关，故 .webp 能被找到，但 IMG_LoadTyped_RW 解码失败。）
- 修复 `60e92b1`：覆盖层 main.cpp 加 `#ifdef IMG_INIT_WEBP imgFlags |= IMG_INIT_WEBP`；
  同 commit 把 DeployActivity 部署提示改为按 assets/game.zip 实际大小显示（slim 约 1.1GB，不再写死 2.4GB）。
- 教训：**换资产格式必须同时验证解码器初始化路径**；webp CI 门禁只查了符号/静态链，没查 IMG_Init 旗标。
