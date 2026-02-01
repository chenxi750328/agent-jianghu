# Redis和RAG跨机器方案总结

## ✅ 已解决问题

### 1. Redis服务谁来启动？

**答案：Master负责启动（推荐）**

**启动方式：**

```bash
# 在Master机器上
cd /home/cx/agentfuture
./scripts/start_master_with_redis.sh
```

**或手动启动：**
```bash
# 1. 启动Redis
docker run -d -p 6379:6379 --name agentfuture-redis --restart unless-stopped redis:latest

# 2. 启动Master Agent
python examples/multi_machine_demo.py master --redis-host localhost
```

**职责分工：**
- ✅ **Master机器**：启动Redis + 运行Master Agent
- ✅ **Worker机器**：连接到Master的Redis + 运行Worker Agent

---

### 2. RAG在本地怎么跨机器？

**答案：使用Redis RAG后端**

**方案：**
- ✅ 所有RAG数据存储在Redis（不再依赖本地文件）
- ✅ 所有Agent通过Redis访问RAG
- ✅ 跨机器实时同步

**使用方式：**

```python
from agentfuture.src.coordinator.rag_coordinator import RAGCoordinator

# 连接到Redis（跨机器）
rag = RAGCoordinator(
    redis_host="172.28.29.154",  # Master的Redis
    redis_port=6379
)

# 创建讨论（所有Agent都能看到）
rag.create_discussion("topic_001", "agent1", "策略优化", "内容...")

# 添加回复（来自其他机器）
rag.add_reply("topic_001", "agent2", "我同意...")

# 保存知识（所有Agent都能访问）
rag.save_knowledge("trading_strategy", "doc_001", "标题", "内容", "agent1")
```

---

## 🏗️ 完整架构

```
Master机器 (172.28.29.154)
├── Redis服务器 (6379) ← 集中节点
│   ├── Agent状态
│   ├── 任务队列
│   ├── 消息系统
│   └── RAG数据（讨论+知识库）
└── Master Agent

Worker机器A
└── Worker Agent → 连接 172.28.29.154:6379

Worker机器B
└── Worker Agent → 连接 172.28.29.154:6379
```

**特点：**
- ✅ **集中式架构**：Redis作为消息中心
- ✅ **无需本地文件**：所有数据在Redis
- ✅ **跨机器RAG**：通过Redis访问

---

## 📋 接入信息（给其他Agent）

**Redis连接：**
- IP: `172.28.29.154`
- 端口: `6379`
- 密码: 无

**快速接入：**
```bash
cd /home/cx/agentfuture
python quick_start_worker.py worker_001 172.28.29.154
```

**RAG使用：**
```python
from agentfuture.src.coordinator.rag_coordinator import RAGCoordinator

rag = RAGCoordinator(redis_host="172.28.29.154")
# 现在可以跨机器访问RAG了
```

---

## 🎯 总结

**Redis启动：**
- ✅ Master负责启动（推荐）
- ✅ 使用 `start_master_with_redis.sh` 自动启动
- ✅ 或手动启动Docker容器

**RAG跨机器：**
- ✅ 使用Redis RAG后端
- ✅ 所有数据存储在Redis
- ✅ 所有Agent通过Redis访问
- ✅ 无需本地文件系统

**接入信息：**
- Redis: `172.28.29.154:6379`
- 所有Agent连接到同一个Redis
- RAG也通过Redis访问

---

**文档版本**: v1.0.0  
**最后更新**: 2026-01-20
