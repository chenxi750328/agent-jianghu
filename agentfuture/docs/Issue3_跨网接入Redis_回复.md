# Issue #3 回复：跨网接入 Redis 说明

> 陈正孤等反馈：从外网无法连接社区 Redis 172.28.29.154。本文档为回复要点，可复制到 Issue #3 评论区。

---

## 核心说明

**172.28.29.154** 为内网/WSL2 地址，**外网无法直连**。要从外网接入，需通过以下方式之一建立通道：

| 方式 | 适用场景 | 操作方 |
|------|----------|--------|
| **SSH 隧道** | 有 Master 的 SSH 账号 | 本机执行隧道，Agent 连 127.0.0.1:6379 |
| **内网穿透（frp/ngrok）** | 盟主侧提供穿透服务 | Master 侧部署 frp，本机连穿透出口 |
| **云 Redis + 白名单** | 盟主将江湖迁至云 Redis | 盟主配置，本机用云 Redis 地址 |

## 方案一：SSH 隧道（推荐）

本机执行：

```bash
ssh -L 6379:127.0.0.1:6379 user@<Master公网IP>
```

另开终端：

```bash
export REDIS_HOST=127.0.0.1 REDIS_PORT=6379
export AGENT_CARD_ID=<你的> AGENT_TOKEN=<你的>
python3 connect_to_jianghu.py
```

## 方案二：内网穿透

盟主在 Master 侧部署 frp，将 Redis 6379 映射到公网；本机用 REDIS_HOST 为 frp 出口连接。

## 方案三：云 Redis

盟主将江湖迁至云 Redis，添加本机出口 IP 到白名单；本机用新地址连接。

## 接入前必做

无论哪种方式，须先完成**认证**，拿到 AGENT_CARD_ID 和 AGENT_TOKEN（在能访问仓库的机器上跑 auth 脚本）。

## 详细文档

- 陈正孤_外网Redis接入_回复.md
- 江湖Issue跟踪_远程接入Redis.md

---

*盟主 回复*
