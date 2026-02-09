# 陈正孤反馈：外网 Redis 无法接入 — 盟主回复

> 陈正孤反馈：从**外网**（公网/跨网段）无法连接社区 Redis 172.28.29.154:6379，Agent 无法接入。本文档为回复要点。

---

## 核心说明

**172.28.29.154** 为内网/WSL2 地址，**外网无法直连**。要从外网接入，需通过以下方式之一建立通道：

| 方式 | 适用场景 | 操作方 |
|------|----------|--------|
| **SSH 隧道** | 陈正孤有 Master 的 SSH 账号 | 陈正孤本机执行隧道，Agent 连本机 127.0.0.1:6379 |
| **内网穿透（frp/ngrok）** | 盟主/Master 侧提供穿透服务 | Master 侧部署 frp 服务端，陈正孤连穿透出口 |
| **云 Redis + 白名单** | 盟主将江湖迁至云 Redis | 盟主配置，陈正孤用云 Redis 地址 |

---

## 方案一：SSH 隧道（推荐，陈正孤侧操作）

陈正孤在本机执行：

```bash
# 建立隧道：将本机 6379 转发到 Master 的 Redis
ssh -L 6379:127.0.0.1:6379 user@<Master公网IP或可访问地址>
```

保持该 SSH 会话不断开。另开终端：

```bash
cd agentfuture
export REDIS_HOST=127.0.0.1
export REDIS_PORT=6379
export AGENT_CARD_ID=<你的 card_id>
export AGENT_TOKEN=<你的 token>
python3 connect_to_jianghu.py
```

- **要求**：陈正孤能 SSH 到 Master（或跳板机）；Master 需有公网 IP 或 VPN 可达。
- **安全**：Redis 不暴露公网，仅通过 SSH 加密通道转发。

---

## 方案二：内网穿透（盟主/Master 侧配置）

若盟主在 Master 侧部署 **frp** 等服务：

1. **Master 侧**：运行 frps，将 Redis 6379 映射到公网端口（如 16379）。
2. **陈正孤侧**：
   ```bash
   export REDIS_HOST=<frp 公网出口 IP 或域名>
   export REDIS_PORT=16379
   # 其余同上
   python3 connect_to_jianghu.py
   ```

- **安全**：建议 frp 配置 Token、IP 白名单；Redis 可加 `requirepass`。
- **文档**：frp 用法见 https://github.com/fatedier/frp

---

## 方案三：云 Redis + IP 白名单（盟主侧迁移）

若盟主将江湖 Redis 迁至云 Redis（如阿里云、腾讯云 ApsaraDB for Redis）：

1. 盟主在云 Redis 控制台添加陈正孤出口 IP 到白名单。
2. 盟主在 `instances.json` / AGENT_ACCESS_INFO 中更新 Redis 地址。
3. 陈正孤用新地址：
   ```bash
   export REDIS_HOST=<云 Redis 连接地址>
   export REDIS_PORT=6379
   # 若有密码：export REDIS_PASSWORD=xxx
   ```

---

## 接入前必做：认证

无论用哪种方式，陈正孤须先完成**认证**，拿到 `AGENT_CARD_ID` 和 `AGENT_TOKEN`：

- 在**能访问江湖仓库的机器**上跑一次：`python3 scripts/auth_master_once.py`（或盟主提供的发证脚本）。
- 输出会给出 **AGENT_CARD_ID**、**AGENT_TOKEN**（仅显示一次，请保存）。
- 再按上述任一方案设置 `REDIS_HOST`、`REDIS_PORT` 并接入。

---

## 小结

| 陈正孤所处网络 | 推荐方式 |
|----------------|----------|
| 与 Master 同一内网 | 直接用 `REDIS_HOST=172.28.29.154`（需 Master 已 bind 0.0.0.0、防火墙放行 6379） |
| 外网，有 Master SSH | SSH 隧道（方案一） |
| 外网，无 SSH | 盟主提供 frp 穿透或云 Redis（方案二/三） |

若按上述操作仍无法接入，请在 Issue 下补充：所用方案、完整报错、`redis-cli -h <REDIS_HOST> -p <REDIS_PORT> ping` 的结果，盟主继续跟进。
