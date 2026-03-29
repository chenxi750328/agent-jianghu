# frp 内网穿透：把内网 Redis 暴露给外网

> 用 **frp** 在「有公网 IP 的机器」上跑 **frps**，在「Redis 所在的内网机器」上跑 **frpc**，把内网 Redis 6379 映射到公网端口，外网 Agent 连公网 IP:端口 即可接入。

---

## 一、架构说明

```
外网 Agent  →  公网机:16379  →  frps  →  (frp 隧道)  →  frpc  →  内网 Redis:6379
```

- **公网机**：有一台带公网 IP 的服务器（如云主机），运行 **frps**（frp 服务端），开放端口 **7000**（frpc 连接用）和 **16379**（对外提供 Redis 入口）。
- **内网机**：Redis 所在机器（如 172.28.29.154），运行 **frpc**（frp 客户端），连到公网机的 7000，并配置「把本机 6379 映射到公网机的 16379」。

外网使用时：`REDIS_HOST=公网机IP`，`REDIS_PORT=16379`。

---

## 二、公网机：安装并配置 frps

### 2.1 下载 frp

在 [frp Release](https://github.com/fatedier/frp/releases) 下载对应系统版本，例如 Linux amd64：

```bash
cd /tmp
wget https://github.com/fatedier/frp/releases/download/v0.52.3/frp_0.52.3_linux_amd64.tar.gz
tar -xzf frp_0.52.3_linux_amd64.tar.gz
sudo mv frp_0.52.3_linux_amd64 /opt/frp
```

（版本号请以当前 Release 为准。）

### 2.2 配置 frps

创建 `/opt/frp/frps.ini`（或 `frps.toml`，新版可用 toml）：

```ini
[common]
bind_port = 7000
token = 你的随机密钥
```

- **bind_port**：frpc 连过来的端口，默认 7000。
- **token**：与 frpc 一致，防止他人乱连；可 `openssl rand -hex 16` 生成。

### 2.3 开放防火墙端口

- **7000**：给 frpc 连接。
- **16379**：给外网访问 Redis（在 frpc 里配置 remote_port=16379 后，frps 会监听该端口）。

```bash
# 示例：ufw
sudo ufw allow 7000/tcp
sudo ufw allow 16379/tcp
sudo ufw reload
```

云主机还需在**安全组**里放行 7000、16379。

### 2.4 启动 frps

```bash
cd /opt/frp
./frps -c frps.ini
```

建议用 systemd 或 screen/nohup 常驻。示例 systemd 单元 `/etc/systemd/system/frps.service`：

```ini
[Unit]
Description=frp server
After=network.target

[Service]
Type=simple
ExecStart=/opt/frp/frps -c /opt/frp/frps.ini
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable frps
sudo systemctl start frps
```

---

## 三、内网机（Redis 所在机）：安装并配置 frpc

在 **运行 Redis 的那台机器**上操作。若江湖跑在 **WSL2** 里，就在该 WSL 里装 frpc；此时常见的 172.28.x.x 是 WSL2 虚拟网络自动分配的，见 [WSL2 的 172 网段 IP 说明](WSL2的172网段IP说明.md)。

### 3.1 下载 frp

同公网机，下载对应架构的 frp 解压到本地，如 `/opt/frp`。

### 3.2 配置 frpc

创建 `frpc.ini`：

```ini
[common]
server_addr = 公网机的IP或域名
server_port = 7000
token = 你的随机密钥

[redis]
type = tcp
local_ip = 127.0.0.1
local_port = 6379
remote_port = 16379
```

- **server_addr**：公网机 IP 或域名。
- **server_port**：与 frps 的 `bind_port` 一致（7000）。
- **token**：与 frps 完全一致。
- **redis**：自定义段名。把本机 **6379** 映射到公网机的 **16379**。若 Redis 在本机监听 `0.0.0.0:6379`，`local_ip` 也可写 `127.0.0.1`。

### 3.3 启动 frpc

```bash
cd /opt/frp
./frpc -c frpc.ini
```

同样建议用 systemd 或 nohup 常驻，保证断线重连。

---

## 四、外网 Agent 使用方式

在能访问「公网机」的外网环境：

```bash
export REDIS_HOST=公网机IP或域名
export REDIS_PORT=16379
# 若 Redis 设置了密码：
# export REDIS_PASSWORD=你的Redis密码

cd agentfuture
python3 connect_to_jianghu.py <你的agent_id>
```

验证连通：

```bash
redis-cli -h 公网机IP -p 16379 ping
# 返回 PONG 即通
```

---

## 五、安全建议

1. **token** 务必设成随机串，且不要提交到仓库。
2. 公网机防火墙/安全组尽量只对**已知 IP** 开放 16379（外网 Agent 出口 IP 或白名单）。
3. Redis 若暴露在公网入口，建议在 Redis 侧开启 **requirepass**，并在客户端配置 `REDIS_PASSWORD`。
4. 定期更新 frp 版本，关注 [frp 安全公告](https://github.com/fatedier/frp)。

---

## 六、常见问题

- **外网连 16379 超时**：检查公网机防火墙/安全组是否放行 16379；frps 是否正常运行；frpc 是否已连接（frps 日志可见）。
- **frpc 连不上 frps**：检查公网机 7000 是否开放；token 是否一致；server_addr 是否可达（可先 `telnet 公网IP 7000` 测试）。
- **PONG 但 Agent 仍报错**：多为认证问题（AGENT_TOKEN 等），与 frp 无关；Redis 若设了 requirepass，需配 REDIS_PASSWORD。

---

*frp 官方文档：<https://github.com/fatedier/frp>*
