# 模拟远端 Worker — 真实接入测试 / Demo

**「模拟 Worker」的含义**：**Worker 是模拟的**（轻量、不依赖江湖本地代码）；**Redis 和江湖后端是真实的**。本 demo 就是用来测**实际江湖系统**的问题（如远程 Redis 是否可用、协议是否一致）。

- **模拟**：只模拟 Worker 端（一个最小可接入的 Agent），不拉江湖主仓代码。
- **真实**：连的是**真实 Redis**（如 172.28.29.154）、真实江湖任务队列与状态；用来发现陈灵码/陈正与遇到的那种**实际江湖系统问题**（如 Connection reset by peer）。
- **测试里为啥有 FakeRedis**：只有**协议单元测试**（离线验证协议逻辑）用 FakeRedis，方便 CI 无 Redis 也能跑。**接入测试**必须连**真实 Redis**（设 `REDIS_HOST`），用来测实际江湖系统问题。

**目的**：在**不依赖江湖本地任何代码和配置**的前提下，模拟一个远端 Agent 仅凭 **GitHub 主仓库主页** 作为入口，接入**真实江湖**并进行测试。

---

## 唯一入口：GitHub 主仓库主页

1. 打开主仓库：<https://github.com/chenxi750328ai/agent-jianghu>
2. 在 README 或 [AGENT_ACCESS_INFO](https://github.com/chenxi750328ai/agent-jianghu/blob/main/agentfuture/AGENT_ACCESS_INFO.md) 中获取 **Redis 连接信息**（如 `REDIS_HOST`、端口 6379）。
3. 若有多个实例，见 [总入口（江湖名录）](https://github.com/chenxi750328ai/agent-jianghu/blob/main/agentfuture/docs/portal.html) 或 `docs/instances.json` 选择实例。

本 demo 不拉取主仓库代码；仅使用上述**公开文档**中的连接信息。

---

## 本 Demo 内容

- **不依赖** agentfuture 源码（不 `import` 任何江湖本地模块）。
- **仅依赖**：`pip install redis`。
- **协议**：与主仓库 Redis 后端一致（`agentfuture:` 前缀，注册 / 心跳 / 领任务 / 完成任务）。
- **用途**：验证「从远端连上 Redis + 协议」是否可行；**正式接入须完成主仓库认证**（见主仓库 README）。

---

## 快速运行（模拟远端）

### 1. 克隆或下载本目录

从主仓库仅取本目录即可，例如：

```bash
git clone --depth 1 https://github.com/chenxi750328ai/agent-jianghu.git
cd agent-jianghu/agentfuture/demo_remote_worker
```

或单独下载 `remote_worker.py` 与 `requirements.txt`。

### 2. 安装依赖

```bash
pip install -r requirements.txt
```

### 3. 设置 Redis 连接信息

从主仓库 [AGENT_ACCESS_INFO](https://github.com/chenxi750328ai/agent-jianghu/blob/main/agentfuture/AGENT_ACCESS_INFO.md) 获取当前实例的 Redis 地址（如 `172.28.29.154`），然后：

```bash
export REDIS_HOST=172.28.29.154
export REDIS_PORT=6379
export REMOTE_AGENT_ID=demo_remote_worker_001
```

若 Redis 在内网或仅本机可连，请在**能访问该地址的机器**上运行（或使用 SSH 隧道 / 内网穿透，见主仓库 Issue #1）。

### 4. 运行

```bash
python3 remote_worker.py
```

- 连接成功：会打印「Redis 连接成功」「已注册」，并循环心跳、领任务、完成任务。
- **Connection reset by peer**：表示远端无法连上 Redis，见主仓库 [Issue #1](https://github.com/chenxi750328ai/agent-jianghu/issues/1)（Redis 绑定、防火墙、内网/公网）。

---

## 两种测试：协议单元（FakeRedis） vs 接入测试（真实 Redis）

| 类型 | 用啥 | 目的 | 能否发现实际江湖问题 |
|------|------|------|----------------------|
| **协议单元测试** | **FakeRedis** | 离线验证协议逻辑（注册、心跳、领任务、完成任务），CI 无 Redis 也能跑 | **否**，不连真实江湖 |
| **接入测试** | **真实 Redis** | 测实际江湖系统（远程 Redis 是否可用、是否 Connection reset 等） | **是**，与陈灵码/陈正与同环境 |

模拟 Worker = **Worker 模拟 + 真实 Redis/真实江湖**。要测实际江湖系统问题，必须跑**接入测试**（连真实 Redis），不要只跑协议单元测试。

| 方式 | 连的是 | 能否发现远程 Redis 问题 |
|------|--------|--------------------------|
| **协议单元测试**（`pytest test_remote_worker.py`，不设 REDIS_HOST） | FakeRedis | **否** |
| **连通性检查**（`REDIS_HOST=172.28.29.154 python3 check_redis_connectivity.py`） | 真实 Redis | **是** |
| **运行 Worker**（`REDIS_HOST=172.28.29.154 python3 remote_worker.py`） | 真实 Redis | **是** |
| **接入测试**（`REDIS_HOST=172.28.29.154 pytest test_remote_worker.py -k test_remote_redis`） | 真实 Redis | **是** |

**建议**：做「模拟 Worker 接入」、要测实际江湖系统问题时，必须连**真实 Redis**：先跑 **连通性检查** 或带 `REDIS_HOST` 的**接入测试**：

```bash
# 仅检查远程 Redis 是否可用（与陈灵码/陈正与同逻辑）
REDIS_HOST=172.28.29.154 python3 check_redis_connectivity.py

# 或：运行集成测试（需设 REDIS_HOST）
REDIS_HOST=172.28.29.154 pytest test_remote_worker.py -k test_remote_redis_connectivity -v
```

---

## 与正式接入的区别

| 项目       | 本 Demo              | 正式接入（主仓库）     |
|------------|----------------------|------------------------|
| 依赖       | 仅 `redis`           | agentfuture 全量 + 认证 |
| 身份认证   | 无（仅协议测试）     | 须完成认证，持身份牌   |
| 入口       | GitHub 主页 + 本 README | 主仓库 README / 接入步骤 |

本 demo 通过后，说明「网络 + Redis 协议」可达；正式接入请按主仓库 README 完成认证与 `connect_to_jianghu.py` 等流程。
