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