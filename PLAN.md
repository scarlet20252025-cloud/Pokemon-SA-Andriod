# PLAN · 宝可梦SA 独立原生安卓 APK

目标：安装**一个 APK**（数据内嵌、首启自动部署）即可玩 2.3.1，无需 SAplay、无需手动解压/选目录。
用户已确认：**仅自用/小范围分享**；**无真机，用本机安卓模拟器验证**。
约束：复用现成成果；游戏素材不入库；不公开解密产物；公开发布前须作者授权 + GPL 源码义务。

## 性能目标（用户 2026-12-01 补充：SAplay+原版数据性能损耗极大）

SAplay 已是原生引擎，损耗来源与对策：
1. **FUSE 存储**（/storage/emulated/0，4.6万小文件）→ 数据进私有 ext4（M4 deploy 模式即做）；
2. **引擎优化级别未知**（作者 CI 构建）→ B 线自编 -O2/-O3（pif-android 先例：上游 -O0 改 -O2 提升明显）；
3. **Ruby 无 JIT**（3.1 arm64 无 YJIT，MJIT 安卓不可用）→ 评估升级 mkxp-z/ruby 3.2/3.3（arm64 YJIT）；
4. ppguard 解密/Java 桥：开销小。
测量方法：MuMu 上同引擎对比「外置 FUSE 数据 vs 私有 ext4 数据」隔离存储收益；再对比 SAplay .so vs 自编 .so 隔离编译/JIT 收益（MuMu 有 x86 翻译，绝对值仅供参考，相对值有效）。

## 已定事实（详见 docs/01、02、03）

- 游戏 = RMXP + Essentials，PC/安卓均跑 mkxp-z（Ruby 3.1）；SAplay = 作者私有 mkxp-z fork（pksa-android 私有仓，arm64-v8a，符号未 strip）。
- Scripts/PluginScripts.rxdata 被 POKE-PROTECT（ppguard）加密：**ChaCha20**，magic `CRACKERS-ASS-HOLE`+0x02；密钥内嵌引擎（dex DEFAULT_KEYS / native），不在数据包。
- 解密入口 `pokeProtectWrapIfEncrypted` @ libmkxp-z.so 0x65D4D4；`ppguard::startupGate` @ 0x65EAE4（自检/反调试）。
- SAplay.pkg 的 RSA 校验在 **Java 层**，native 不管；数据不动则校验照过。
- SAplay 原生支持 **OBB 挂载** 与外部目录；assets 0 条目。
- 开源安卓移植（reworked/packager/pif/thehatkid）全是 vanilla 引擎，读不了加密脚本。

## 路线

### A 线（主，自用合规）：重打包 SAplay → 独立 APK
保留作者 .so（含解密）不动，只改 Java 壳与数据部署：
1. **M2.5 模拟器基线验证**：原版 SAplay 1.3.0 装进 x86_64 模拟器（API 34 google_apis，arm64 翻译），adb push 数据到 /storage/emulated/0/mkxp-z/，UI 自动化选目录，确认能进标题画面。**这是 arm64-on-x86 翻译可行性的 go/no-go。**
2. **M3 直启补丁**：apktool 反编译（work/saplay-decompiled）+ jadx 读 Java 流程 → 跳过 ShelfActivity 选目录，game_path 固定；重签名安装验证。
3. **M4 数据内嵌**：数据 zip 进 assets（doNotCompress），Java 助手（javac→d8→baksmali→smali_classes2 注入）首启解压到私有目录并自动直启；单 APK ~2.5GB，adb/网盘分发（GitHub Release 2GiB 限制不放）。
   - 备选：OBB（SAplay 原生支持，但 main≤2GB < 2.38GiB 数据，需拆分或减重，暂不首选）。
4. 增量更新：2.3.x 补丁包如何进包（versionCode 标记重解压 / 差量覆盖），M6 处理。

### B 线（并行，全开源升级）：逆向解密 + 开源引擎
1. ✔ **解密已还原并验证**（2026-12-01，docs/05）：26B 头 + IETF ChaCha20，密钥派生自 native 常量表；
   Scripts 467/467、PluginScripts 482/482 zlib 解压成功；明文与 decrypt.py 在 work/ppguard/（不入库）。
2. 基座 = reworked（CI 构建，本机无 Docker/WSL → GitHub Actions）+ packager 的 assets 解压/patches 流水线。
3. **性能首选离线预解密**：明文 rxdata 进包，运行时零解密开销（原引擎 seek 重算密钥流有额外开销）。
4. 自编引擎 -O2/-O3（pif-android 先例）；Ruby arm64 YJIT 无现成移植（mkxp-z/ruby 最高 3.1.7），列远期。

### C 线（兜底）：作者合作
mkxp-z GPLv2 → SAplay 未开源属许可证违规，可据此向裘老板索要 ppguard 源码/未加密脚本/重打包授权。不阻塞 A/B。

## 工具链状态

- ✔ Android SDK：E:\Android\Sdk（platform-tools r37 / android-35 / build-tools 35.0.0）
- ✔ apktool 3.0.3（tools/apktool.jar）
- ✔ reworked 源码（engine/，浅克隆）+ 1.0.2 release APK（vendor/apk/）
- ⏳ jadx + emulator + system-images;android-34;google_apis;x86_64（后台安装）
- 待办：AVD 创建（userdata ≥8GB，放 E 盘）、签名密钥（keytool）、（B 线）NDK r25c 走 CI 不本地装
- 环境：JDK 21（JAVA_HOME）、Gradle 8.8（D:\MC\GitHub）、git 必须 HTTP/1.1、E 盘 102GB  free

## 里程碑

- [x] M0 引擎鉴定 + 加密障碍确认
- [x] M1 调研定稿 + SAplay 取证（docs/02、03）
- [x] M2 工具链就绪（SDK/apktool/jadx/MuMu；B 线 NDK 走 CI）
- [x] M2.5 模拟器基线：原版 SAplay 进标题画面（MuMu 12 Android 15，docs/04）
- [x] M3 直启补丁 APK（PKSA-direct，标题验证通过）
- [x] M4 数据内嵌单 APK（deploy/明文两变体；ext4 冷扫描 8s vs FUSE 155s；GBK 名修复后 46,602 完整）
- [x] M5 B 线：解密✔ + 自编 -O2 引擎 CI 绿✔ + drop-in 符号契约✔（o3lto CI 亦绿）。
      **更正**：MuMu 期「进标题✔」为误判（截图实为 Marshal 错误弹窗）；真机进标题见 M8。
- [x] M6 收尾：README/docs/08✔；MuMu 三变体终验（MIDI✔/完整性✔）；增量更新未做（自用暂不需要）
- [x] M7：clean-room 磁盘 pathCache（dac8769 → stamp v2 92ac7aa，CI 46627590187 绿；11 项冒烟）
- [x] M8：全量明文（46,561 条目）+ SAplay fork Ruby API 补齐（53740f4/d96f4af，CI 46645710377 绿）→
      **b6 真机真标题✔**（2026-12-01 20:44，shot-real-b6.png）；A 线真机真标题✔ + 热启动 22.8–23.9s
- [x] M9（收尾）：b6 真机热启动 **22.1 / 24.2s**（logo 裁剪图像法）vs A 线 22.8–23.9s → **同设备 A/B 持平**；
      弱 CPU 上热启动大头是 Ruby/Essentials 初始化而非文件扫描（两引擎都有磁盘 pathCache）。
      B 线价值 = 全开源引擎 + GPL 合规路径，而非速度；README/PLAN/docs 定稿✔、present 最终包✔
- [x] M10：首启左下根因修复 `be160d8`（Android 忽略 RGSS 窗口几何请求；MKXPDBG 实证 resize_screen
      缩 EGL surface 到 1024x768）→ b9 真机首启居中✔、热启动 23.1/23.4s；新封面✔（用户确认）
- [x] M11：体积压缩 slim（删无用 312 + WebP 无损 36,048 + OGG -q:a 2 + wav 内容重编码）→
      **slim-final 1048.1MB（−41%）**，真机居中✔/webp✔/零 E 错误/热启动 23.6s/局内 57.1/55.7fps；
      仅 B 线（webp）；FUSE 基线冷 53.2s/局内 56–57fps 入库（docs/09）
- [x] M12：slim 黑屏根因链定位（WEBP init→openRead→Ruby File.exist?/Dir.glob）；
      决策 slim 保留 PNG（nowebp 1218.7MB −34%），真机标题✔居中✔；webp 变体作废（docs/09）
- [x] M13：NPC消失/贴图错误根因=nowebp v1 GBK名字乱码；v2 以plain正确名字重打+manifest vc10319；
      真机NO MATCH=0、NPC可见、57.1/59.0fps，用户确认正常（docs/09）
- [x] M14：全杠杆压缩落地 1031.9MB(−44%)；存档自动备份✔；桥梁复核=原始素材固有(plain-ref 对照)；
      zip直挂/iseq  deferred（docs/09）
