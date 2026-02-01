# Redis部署架构指南

## 🏗️ 架构说明

### 集中式架构（推荐）

**Redis作为集中式消息中心**，所有Agent连接到同一个Redis服务器：

```
┌─────────────┐
│  Redis服务器 │  ← 集中节点（消息中心）
│  (Master)   │
└──────┬──────┘
       │
   ┌───┴───┬──────────┬──────────┐
   │       │          │          │
┌──▼──┐ ┌──▼──┐   ┌──▼──┐   ┌──▼──┐
│Agent│ │Agent│   │Agent│   │Agent│
│机器A│ │机器B│   │机器C│   │机器D│
└─────┘ └─────┘   └─────┘   └─────┘
```

**特点：**
- ✅ **集中管理**：所有消息、任务、状态都在Redis中
- ✅ **简单部署**：只需在一台机器上启动Redis
- ✅ **实时同步**：所有Agent实时看到最新状态
- ✅ **无需本地文件**：完全基于Redis，不依赖本地文件系统

### 分布式架构（高级）

如果需要高可用，可以使用Redis Cluster或Sentinel：

```
┌─────────────┐     ┌─────────────┐
│ Redis Master│ ←── │Redis Replica│
└──────┬──────┘     └─────────────┘
       │
   ┌───┴───┬──────────┐
   │       │          │
┌──▼──┐ ┌──▼──┐   ┌──▼──┐
│Agent│ │Agent│   │Agent│
└─────┘ └─────┘   └─────┘
```

---

## 📍 部署位置选择

### 方案1：Master机器部署Redis（推荐）

**适用场景：**
- Master负责任务分配
- Master机器性能较好
- 网络延迟要求不高

**部署步骤：**
```bash
# 在Master机器上
cd /home/cx/agentfuture
./scripts/start_redis.sh

# 或手动启动
docker run -d -p 6379:6379 --name agentfuture-redis redis:latest
```

**Worker连接：**
```python
# Worker机器连接到Master的Redis
coord = UnifiedCoordinator(
    "worker1", "Worker",
    backend_type="redis",
    redis_host="<Master的IP地址>"  # 例如: 192.168.1.100
)
```

### 方案2：独立Redis服务器

**适用场景：**
- 多Master场景
- 需要高可用
- 网络性能要求高

**部署步骤：**
```bash
# 在专门的Redis服务器上
docker run -d -p 6379:6379 --name agentfuture-redis redis:latest

# 配置防火墙允许Agent机器访问
sudo ufw allow from <Agent_IP> to any port 6379
```

**所有Agent连接：**
```python
coord = UnifiedCoordinator(
    "agent1", "Worker",
    backend_type="redis",
    redis_host="<Redis服务器IP>"  # 例如: 192.168.1.50
)
```

### 方案3：本地Redis（开发测试）

**适用场景：**
- 单机测试
- 开发环境

**部署步骤：**
```bash
# 每台机器本地启动Redis
docker run -d -p 6379:6379 redis:latest
```

**连接：**
```python
coord = UnifiedCoordinator(
    "agent1", "Worker",
    backend_type="redis",
    redis_host="localhost"  # 本地连接
)
```

---

## 🔄 本地文件 vs Redis

### 使用Redis后端时

**✅ 完全不需要本地文件：**
- 所有状态存储在Redis
- 所有消息存储在Redis
- 所有任务存储在Redis
- Agent之间通过Redis通信

**本地文件的作用：**
- ❌ 不再需要 `/tmp/tigertrade_agent_state.json`
- ❌ 不再需要 `/tmp/tigertrade_task_queue.json`
- ✅ 仍可使用配置文件 `config.yaml`（可选）

### 使用文件后端时

**仍需要本地文件：**
- `/tmp/tigertrade_agent_state.json` - Agent状态
- `/tmp/tigertrade_task_queue.json` - 任务队列

**限制：**
- ❌ 只能单机多Agent
- ❌ 不能跨机器通信

---

## 🚀 推荐部署方案

### 生产环境（推荐）

**架构：集中式Redis + 多Worker**

```
机器A (Master + Redis):
  - 运行Redis服务器
  - 运行Master Agent
  - IP: 192.168.1.100

机器B (Worker):
  - 运行Worker Agent
  - 连接到 192.168.1.100:6379

机器C (Worker):
  - 运行Worker Agent
  - 连接到 192.168.1.100:6379
```

**优势：**
- 简单可靠
- 易于管理
- 实时同步
- 无需本地文件

### 开发环境

**架构：自动检测（优先Redis，降级文件）**

```python
# 自动选择后端
coord = UnifiedCoordinator("agent1", "Worker")
# - 如果Redis可用 → 使用Redis
# - 如果Redis不可用 → 自动使用文件后端
```

---

## 📋 接入步骤

### 步骤1：启动Redis（在Master机器）

```bash
cd /home/cx/agentfuture
./scripts/start_redis.sh
```

或手动：
```bash
docker run -d \
  -p 6379:6379 \
  --name agentfuture-redis \
  --restart unless-stopped \
  redis:latest
```

### 步骤2：配置Agent连接

**Master机器：**
```python
from agentfuture.src.coordinator import UnifiedCoordinator

coord = UnifiedCoordinator(
    "master_001",
    "Master",
    backend_type="redis",
    redis_host="localhost"  # 本地Redis
)
```

**Worker机器（其他机器）：**
```python
from agentfuture.src.coordinator import UnifiedCoordinator

coord = UnifiedCoordinator(
    "worker_001",
    "Worker",
    backend_type="redis",
    redis_host="192.168.1.100"  # Master机器的IP
)
```

### 步骤3：验证连接

```python
# 检查在线Agent
online = coord.get_online_agents()
print(f"在线Agent: {len(online)}个")
for agent in online:
    print(f"  - {agent['agent_id']}: {agent['role']}")
```

---

## 🔧 网络配置

### 防火墙设置

**在Redis服务器上：**
```bash
# 允许6379端口
sudo ufw allow 6379/tcp

# 或只允许特定IP
sudo ufw allow from 192.168.1.0/24 to any port 6379
```

### Redis绑定地址

**允许外部连接：**
```bash
# 方式1：Docker（默认允许所有）
docker run -d -p 0.0.0.0:6379:6379 redis:latest

# 方式2：修改redis.conf
bind 0.0.0.0  # 允许所有IP
# 或
bind 192.168.1.100  # 只绑定特定IP
```

---

## 🔐 安全建议

### 1. 设置密码

```bash
# 启动带密码的Redis
docker run -d -p 6379:6379 \
  redis:latest \
  redis-server --requirepass YOUR_PASSWORD
```

```python
coord = UnifiedCoordinator(
    "agent1", "Worker",
    backend_type="redis",
    redis_host="192.168.1.100",
    redis_password="YOUR_PASSWORD"
)
```

### 2. 限制访问IP

```bash
# 在redis.conf中
bind 192.168.1.100  # 只绑定内网IP
```

### 3. 使用SSL/TLS（生产环境）

生产环境建议使用Redis的SSL/TLS连接。

---

## 📊 性能考虑

### Redis服务器要求

**最小配置：**
- CPU: 1核
- 内存: 512MB
- 磁盘: 1GB

**推荐配置（100+ Agent）：**
- CPU: 2核
- 内存: 2GB
- 磁盘: 10GB

### 网络延迟

- **同机房**：< 1ms
- **同城**：< 10ms
- **跨城**：< 100ms（可用但延迟较高）

---

## 🎯 总结

**Redis部署位置：**
- ✅ **推荐**：Master机器（集中式）
- ✅ **可选**：独立Redis服务器（高可用）
- ✅ **开发**：本地Redis（每台机器）

**是否需要本地文件：**
- ❌ **使用Redis后端时**：完全不需要本地文件
- ✅ **使用文件后端时**：仍需要本地文件（单机模式）

**架构选择：**
- **集中式**：简单可靠，推荐生产环境
- **分布式**：高可用，适合大规模部署

---

**文档版本**: v1.0.0  
**最后更新**: 2026-01-20
