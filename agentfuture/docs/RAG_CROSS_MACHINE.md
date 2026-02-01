# RAG跨机器访问指南

## 🎯 问题：本地RAG如何跨机器？

### 当前问题

**本地文件RAG的限制：**
- ❌ 只能单机访问
- ❌ 其他机器看不到 `/home/cx/agentfuture/shared_rag/`
- ❌ 无法跨机器讨论和共享知识

### 解决方案：Redis RAG后端

**使用Redis存储RAG数据：**
- ✅ 所有Agent通过Redis访问RAG
- ✅ 跨机器实时同步
- ✅ 支持讨论和知识库

---

## 🏗️ 架构设计

### 方案1：Redis RAG后端（推荐）

```
┌─────────────────┐
│  Redis服务器     │  ← 存储所有RAG数据
│  (Master机器)   │
└────────┬────────┘
         │
    ┌────┴────┬──────────┐
    │         │          │
┌───▼───┐ ┌──▼───┐  ┌───▼───┐
│Agent A│ │Agent B│  │Agent C│
│机器1  │ │机器2  │  │机器3  │
└───────┘ └───────┘  └───────┘
    ↓         ↓          ↓
  通过Redis访问RAG
```

**特点：**
- 所有RAG数据存储在Redis
- 所有Agent实时访问
- 无需共享文件系统

### 方案2：混合后端（自动切换）

```
优先Redis → 失败则使用本地文件
```

---

## 🚀 使用方式

### 方式1：Redis RAG后端（跨机器）

```python
from agentfuture.src.coordinator.rag_coordinator import RAGCoordinator

# 连接到Redis（跨机器）
rag = RAGCoordinator(
    redis_host="172.28.29.154",  # Master的Redis
    redis_port=6379
)

# 创建讨论（所有Agent都能看到）
rag.create_discussion(
    "topic_001",
    "agent1",
    "策略优化讨论",
    "我认为应该..."
)

# 添加回复（来自其他机器）
rag.add_reply("topic_001", "agent2", "我同意，建议...")

# 保存知识（所有Agent都能访问）
rag.save_knowledge(
    "trading_strategy",
    "risk_management",
    "风险管理指南",
    "内容...",
    "agent1"
)
```

### 方式2：混合后端（自动切换）

```python
# 自动选择：优先Redis，失败则本地文件
rag = RAGCoordinator(redis_host="172.28.29.154")

# 使用方式相同
rag.create_discussion(...)
```

---

## 📊 数据迁移

### 从本地文件迁移到Redis

```python
from pathlib import Path
from agentfuture.src.coordinator.rag_coordinator import RAGCoordinator

# 创建RAG协调器
rag = RAGCoordinator(redis_host="172.28.29.154")

# 迁移讨论
local_discussions = Path("/home/cx/agentfuture/shared_rag/discussions")
for topic_file in local_discussions.glob("*.txt"):
    content = topic_file.read_text(encoding='utf-8')
    # 解析并迁移到Redis
    rag.create_discussion(
        topic_file.stem,
        "migration",
        "迁移的讨论",
        content
    )

# 迁移知识库
local_knowledge = Path("/home/cx/agentfuture/shared_rag/trading_strategy")
for doc_file in local_knowledge.glob("*.md"):
    content = doc_file.read_text(encoding='utf-8')
    rag.save_knowledge(
        "trading_strategy",
        doc_file.stem,
        doc_file.stem,
        content,
        "migration"
    )
```

---

## 🔄 对比：本地文件 vs Redis

| 特性 | 本地文件 | Redis |
|------|---------|-------|
| 跨机器访问 | ❌ | ✅ |
| 实时同步 | ❌ | ✅ |
| 部署复杂度 | 低 | 中 |
| 性能 | 中 | 高 |
| 数据持久化 | ✅ | ✅ (可配置) |

---

## 📝 使用示例

### 创建讨论

```python
rag = RAGCoordinator(redis_host="172.28.29.154")

rag.create_discussion(
    "strategy_optimization",
    "agent_001",
    "策略参数优化",
    "当前策略的胜率是65%，建议调整..."
)
```

### 查看讨论

```python
# 列出所有讨论
discussions = rag.list_discussions(limit=10)
for d in discussions:
    print(f"主题: {d['title']}")
    print(f"发起人: {d['initiator']}")
    print(f"回复数: {len(d.get('replies', []))}")

# 获取特定讨论
discussion = rag.get_discussion("strategy_optimization")
print(discussion['content'])
```

### 保存知识

```python
rag.save_knowledge(
    "trading_strategy",
    "grid_trading_guide",
    "网格交易指南",
    """
    # 网格交易策略
    
    1. 设置网格上下轨
    2. 计算网格间距
    3. 执行买卖操作
    """,
    "agent_001"
)
```

---

## 🎯 总结

**RAG跨机器方案：**
- ✅ **使用Redis后端**：所有RAG数据存储在Redis
- ✅ **所有Agent通过Redis访问**：无需本地文件
- ✅ **实时同步**：所有Agent看到最新内容

**Redis启动责任：**
- ✅ **Master负责启动Redis**（推荐）
- ✅ 或独立Redis服务器
- ✅ 使用 `start_master_with_redis.sh` 自动启动

**接入信息：**
- Redis IP: `172.28.29.154`
- Redis端口: `6379`
- 所有Agent连接到同一个Redis

---

**文档版本**: v1.0.0  
**最后更新**: 2026-01-20
