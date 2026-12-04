# PKSA 云存档服务端

零依赖（Python 3 标准库 + SQLite）。文件：`pksa_cloud_server.py`。

## 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/register` | `{"user","pass"}` → `{"token","user"}` |
| POST | `/login` | `{"user","pass"}` → `{"token","user"}` |
| POST | `/upload` | `{"token","slot","data"}`，data 为 base64，单档 ≤16MB |
| GET | `/download?token=..&slot=..` | 原始字节 |
| GET | `/list?token=..` | `{"slots":[{slot,size,updated}]}` |
| GET | `/health` | `{"ok":true}` |

密码用 PBKDF2-HMAC-SHA256（12 万次）+ 每用户随机盐；token 为 32 字节随机 hex。
数据库为同目录 `saves.db`（WAL），无需额外安装。

## 部署（Windows，当前 pcs 主机）

```powershell
# 目录
New-Item -ItemType Directory -Force C:\PKSA-cloud
# 复制 pksa_cloud_server.py 到 C:\PKSA-cloud\
# 前台测试
python C:\PKSA-cloud\server.py          # 默认 0.0.0.0:18087
curl http://127.0.0.1:18087/health

# 后台常驻（计划任务，登录时启动）
schtasks /Create /TN "PKSA-Cloud" /SC ONLOGON /TR "pythonw C:\PKSA-cloud\server.py" /F
# 防火墙放行
netsh advfirewall firewall add rule name="PKSA-Cloud-18087" dir=in action=allow protocol=TCP localport=18087
```

- 默认端口 **18087**（pcs 的 8787/8788 已被其它服务占用），可用环境变量 `PKSA_PORT` 覆盖。
- **不要**重复启动：服务端已设置 `allow_reuse_address=False`，端口被占时启动会直接失败，
  不会出现"看起来在监听、实际连不上"的多实例状态。
- 日志：用 `Start-Process ... -RedirectStandardOutput out.log -RedirectStandardError err.log`
  （后台无控制台时 stdout 写失败会让进程退出，脚本已做保护，但重定向更稳）。

## 部署（Linux）

```bash
mkdir -p /opt/pksa-cloud && cp pksa_cloud_server.py /opt/pksa-cloud/
cd /opt/pksa-cloud && python3 server.py   # 或 systemd unit / nohup
```

## 客户端配置

- 默认地址 `http://10.13.24.1:18087`（`PksaCloud.DEFAULT_BASE`）；
- 运行时可在 `SharedPreferences("pksa_cloud").base` 覆盖，未做界面，改代码或写 prefs 均可。

## 安全提示

- 这是内网 HTTP 服务，**不要直接暴露到公网**；公网部署请加 HTTPS 反向代理（Caddy/Nginx）。
