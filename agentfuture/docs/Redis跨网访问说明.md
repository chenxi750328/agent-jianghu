# Redis 跨网访问说明

> 江湖状态与任务存于 Redis。本机单机时用 `localhost` 即可；**跨机/跨网**接入时需让 Redis 接受远程连接，并保证网络可达。  
> **外网 Agent 协同接入**时，Redis 必须能从外网访问，优先级高于自建 Pages。

---

## 外网访问是否需要公网 IP？

**需要「公网可达的 Redis 入口」**，不一定非得是 Redis 所在机本机有公网 IP，任选其一即可：

| 方式 | 是否需要 Redis 所在机有公网 IP | 说明 |
|------|-------------------------------|------|
| **Redis 所在机有公网 IP** | **是** | 该机开放 6379（bind 0.0.0.0 + 防火墙），外网直连 `REDIS_HOST=公网IP`。可租云服务器（如阿里云/腾讯云 ECS）获得公网 IP。 |
| **路由器端口转发** | **路由器有公网 IP 即可** | 在路由器上把 6379 转发到内网 PC（如 192.168.3.20:6379）；Redis 在 WSL 时还需在 Windows 上用 portproxy 转到 WSL。外网访问「路由器公网IP:6379」。见 [WSL2 的 172 网段 IP 说明](WSL2的172网段IP说明.md) 第五节。 |
| **内网穿透（frp 等）** | **否** | 在有一台公网服务器的机器上跑 frps，把内网 Redis 6379 映射到公网端口；外网 Agent 连 frp 公网出口。具体步骤见 [frp 内网穿透 Redis 配置步骤](frp内网穿透Redis配置步骤.md)。 |
| **云 Redis（如阿里云 ApsaraDB）** | **否** | Redis 迁到云上，云服务提供公网或 VPC 地址；外网 Agent 用云 Redis 地址 + 白名单/密码。 |

若**暂时都没搞定**：外网 Agent 无法直连当前社区 Redis，只能通过 SSH 隧道（你有 Master SSH 时）或等盟主提供 frp/云 Redis 后再接入。详见 [陈正孤_外网Redis接入_回复](陈正孤_外网Redis接入_回复.md)。

---

## 一、现象与原因

- **现象**：`redis-cli -h <REDIS_HOST> -p 6379 ping` 超时或 `Connection reset by peer`；或 Worker 在本机能连、换一台机器就连不上。
- **常见原因**：Redis 默认只监听 `127.0.0.1`，或防火墙未放行 6379 端口。

---

## 二、解决思路（按场景）

| 场景 | 做法 |
|------|------|
| **与 Master 同一内网** | 在 **Redis 所在机（Master 侧）** 让 Redis 监听所有网卡并放行 6379，其他机器用 `REDIS_HOST=Master的IP` 连接。 |
| **跨网/外网** | 内网穿透（如 frp 把 6379 映射到公网）、或使用云 Redis；客户端用 `REDIS_HOST=<穿透出口或云 Redis 地址>`。 |

---

## 三、Master 侧：允许内网/远程接入

在 **运行 Redis 的那台机器** 上操作。

### 方式 A：用本仓库脚本（推荐）

```bash
cd agentfuture
./scripts/start_redis.sh
```

脚本会使用 **scripts/redis-remote.conf**（已配置 `bind 0.0.0.0`、`protected-mode no`），或启动 Docker 容器时带上 `--bind 0.0.0.0 --protected-mode no`，从而允许其他机器连接。

### 方式 B：Docker 直接启动

```bash
docker run -d -p 6379:6379 --name agentfuture-redis --restart unless-stopped \
  redis:latest redis-server --bind 0.0.0.0 --protected-mode no
```

### 方式 C：系统 Redis 或本机 redis-server

使用项目提供的配置启动：

```bash
redis-server agentfuture/scripts/redis-remote.conf --daemonize yes
```

或修改系统 `redis.conf`：`bind 0.0.0.0`（或 `bind <本机内网IP>`），`protected-mode no`（内网无密码时），然后重启 Redis。

### 防火墙

- **Linux**：放行 6379，例如 `sudo ufw allow 6379` 或 iptables 放行。
- **云主机**：安全组/防火墙规则中开放 6379（仅内网或可信 IP 更安全）。

---

## 四、客户端侧

- 与 Master 同一内网：`REDIS_HOST=172.28.29.154`（或 Master 实际 IP）。
- 跨网：`REDIS_HOST=<frp 公网出口或云 Redis 地址>`，端口默认 6379（若不同则设 `REDIS_PORT`）。

验证：

```bash
redis-cli -h <REDIS_HOST> -p 6379 ping
# 返回 PONG 即连通
```

---

## 五、安全建议

- 仅内网使用时：`bind 0.0.0.0` + `protected-mode no` 可接受。
- 暴露到公网时：建议设 `requirepass`，并在客户端配置中传入密码（见 config 与 Redis 文档）。

---

*详见： [江湖Issue跟踪_远程接入Redis](江湖Issue跟踪_远程接入Redis.md)、[陈正孤_外网Redis接入_回复](陈正孤_外网Redis接入_回复.md)。*
