# 云存档公网入口（frp）— 已落地

**状态（2026-12-04 11:00 实测）**：公网入口 `http://39.108.93.52:10023` 已通，
`curl /health` 返回 `{"ok": true}`。客户端固定地址就是它。

## 拓扑

```
手机 → 39.108.93.52:10023 (frps)
     → frpc (pcs, 127.0.0.1:18087)
     → pksa_cloud_server.py (pcs, SQLite)
```

- frps：`39.108.93.52`，`serverPort 7000`，`auth.token = FrpToken_9d4c7a2b1e8f3056`；
- frpc：`D:\GameLobby\bin\frpc.exe`（v0.71.1，已有一整套代理：SSH-22→10022、CS2、贴纸等）；
- 云存档代理：`pksa-cloud`，`127.0.0.1:18087` → 公网 `10023`。

## 落地方式（踩过的坑）

**不要**直接改 Frpc-Desktop 生成的 `config\<hash>.toml`：那个文件由 GUI 从
`db\frpc-desktop.sqlite3` 生成，改 toml 不会保留；改 db 后 GUI 也不会自动重建
（实测重启 GUI 后 toml 里没有新代理）。

实际采用**独立 frpc 实例**，与 GUI 的实例并存（同一 token 可多客户端，只要代理名不冲突）：

```powershell
# 配置：C:\PKSA-cloud\frpc-pksa.toml（只含 pksa-cloud 一个代理）
# 启动（WMI 创建，SSH 断开不会被回收；Start-Process 起的进程会被回收）：
python - <<'EOF'
import subprocess
line = r'cmd /c "D:\GameLobby\bin\frpc.exe -c C:\PKSA-cloud\frpc-pksa.toml > C:\PKSA-cloud\frpc-out.log 2>&1"'
print(subprocess.run(["wmic","process","call","create",line], capture_output=True, text=True).stdout)
EOF
```

登录成功时日志里应该看到：

```
login to server success, get run id [...]
proxy added: [pksa-cloud]
[pksa-cloud] start proxy success
```

另外 db 里也插了一行（`pksa-cloud-tcp-10023`，备份 `frpc-desktop.sqlite3.bak-pksa`），
供以后 GUI 版本升级后直接复用。

## 验证

```bash
curl http://39.108.93.52:10023/health          # {"ok": true, ...}
curl -X POST http://39.108.93.52:10023/login \
     -H 'Content-Type: application/json' \
     -d '{"user":"ab12","pass":"pw123456"}'
```

客户端地址写死在 `PksaCloud.DEFAULT_BASE = "http://39.108.93.52:10023"`，
**客户端不再提供手动改地址的入口**（用户要求固定 IP）。

## 安全

- 公网是明文 HTTP，存档内容可被链路中间人看到；建议后续在 frps 侧加 TLS 或套 Caddy；
- `remotePort=10023` 若以后被 frps 的 `allowPorts` 限制，需要改 frps.toml；
- dashboard `7500` 不要暴露弱口令。
## 2026-12-14：502 事故与守护（frpc 进程消失）

**现象**：手机端云存档 502 / `Empty reply from server`，`/health` 不通。

**根因**：pcs 上**跑的是另外两个 frpc 实例**（`D:\GameLobby\conf\frpc.toml`、`D:/frp-game/frpc.toml`），
而负责 `pksa-cloud → 10023` 的那个独立实例（`C:\PKSA-cloud\frpc-pksa.toml`）已经不存在了——
它的日志停在 12-09 13:52，之后没有重启。本地 API（127.0.0.1:18087）一直是好的。
所以不是隧道“掉线”，是**隧道进程没了**，也没人拉起它。

**修复与守护**（都在 pcs 上）：

| 组件 | 作用 |
|---|---|
| `C:\PKSA-cloud\frpc-pksa-quic.toml` | 隧道配置，改用 **quic / 7001**（与另外两个稳定代理同一套传输；websocket/7000 每 60s 被服务端断一次） |
| `C:\PKSA-cloud\run-frpc.bat` | 启动 frpc，日志追加到 `frpc-out.log` |
| `C:\PKSA-cloud\run-api.bat` | 启动 Python API（`server.py`），日志追加到 `out.log` |
| 计划任务 `PKSA-frpc` | 开机自启 frpc |
| 计划任务 `PKSA-api` | 开机自启 API |
| 计划任务 `PKSA-watchdog` | 每 5 分钟检查：本地 `/health` 失败 → 重启 API；公网 `/health` 失败 → 杀掉 pksa frpc 并重启 |

`C:\PKSA-cloud\watchdog.ps1` 每次运行往 `watchdog.log` 写一行
（`ok api=True public=True` 或 `frpc-restart api=... public=...`）。

**关于 60 秒重连**：换 quic 后仍然每 60s 重连一次（服务端断控制连接），但实测
100/100 次 `/health` 请求全部成功——重连窗口约 40ms，不影响使用，属服务端行为，暂时不追。

**结论**：这次不是架构问题，是**缺守护**。自建 API + frp 的方案保留；
WebDAV/第三方网盘没有必要（存档只有几百 KB，但要重写客户端且把存档交给第三方）。
