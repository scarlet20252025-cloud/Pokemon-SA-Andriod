# 云存档公网入口（frp）

现状：
- frps 在 `39.108.93.52`（端口 7000/7001，dashboard 7500）；
- pcs（`10.13.24.1`）上已有 frpc（`D:\GameLobby\bin\frpc.exe`），代理了 SSH-22→10022、CS2 等；
- 云存档 API 在 pcs 的 `18087`，还没有公网代理。

## 加一个代理

在 pcs 的 frpc 配置里追加（或合并）`frpc-pksa.toml` 里的 `[[proxies]]`：

```toml
[[proxies]]
name = "pksa-cloud"
type = "tcp"
localIP = "127.0.0.1"
localPort = 18087
remotePort = 10023
```

- `auth.token` 必须与 frps 的 `auth.token` 一致（从 `/etc/frp/frps.toml` 或已有 frpc 配置里抄）；
- `remotePort=10023` 是新的公网端口，需确认 frps 的 `allowPorts` 允许（frps.toml 里没设 allowPorts 则不限）；
- 改完重启 frpc（或 `frpc reload -c <config>`）。

## 验证

```bash
curl http://39.108.93.52:10023/health      # 期望 {"ok": true, ...}
```

然后把客户端 `PksaCloud.DEFAULT_BASE` 改成 `http://39.108.93.52:10023`（或写 `SharedPreferences("pksa_cloud").base`）。

## 安全

- 公网 HTTP 明文，建议 frps 侧加 TLS（vhostHTTPSPort + 证书）或前面套 Caddy/Nginx；
- dashboard 7500 不要暴露弱口令。
