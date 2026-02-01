# 多机Agent通信指南

> 实现跨机器的Agent协作通信

## 📋 目录

1. [快速开始](#快速开始)
2. [架构设计](#架构设计)
3. [部署步骤](#部署步骤)
4. [使用示例](#使用示例)
5. [故障排查](#故障排查)

---

## 快速开始

### 1. 启动Redis服务器

**在Master机器上启动Redis：**

```bash
# 使用Docker（推荐）
docker run -d -p 6379:6379 --name agentfuture-redis redis:latest

# 或使用系统安装
sudo apt install redis-server
sudo systemctl start redis
```

**验证Redis运行：**
```bash
redis-cli ping
# 应该返回: PONG
```

### 2. 配置防火墙（如果需要）

如果Worker机器在不同网络，需要开放Redis端口：

```bash
# 在Master机器上
sudo ufw allow 6379/tcp
```

### 3. 运行Master

```bash
cd /home/cx/agentfuture
python examples/multi_machine_demo.py master --redis-host localhost
```

### 4. 运行Worker（在其他机器）

```bash
cd /home/cx/agentfuture
python examples/multi_machine_demo.py worker --redis-host <Master的IP地址>
```

---

## 架构设计

### 后端类型

系统支持两种后端：

1. **文件后端（FileBackend）**
   - 单机多Agent通信
   - 基于JSON文件和文件锁
   - 无需额外服务

2. **Redis后端（RedisBackend）**
   - 跨机器Agent通信
   - 基于Redis的分布式存储
   - 支持实时消息推送（pub/sub）

### 自动检测

`UnifiedCoordinator` 会自动检测并选择后端：

1. 检查环境变量 `AGENTFUTURE_BACKEND`
2. 尝试连接Redis
3. 如果Redis可用，使用Redis后端
4. 否则使用文件后端

### 数据结构

**Redis键结构：**
```
agentfuture:agents:{agent_id}        # Agent信息（hash）
agentfuture:heartbeat:{agent_id}     # 心跳（string, TTL=60s）
agentfuture:tasks:pending            # 待办任务（list）
agentfuture:tasks:assigned:{agent_id} # 已分配任务（list）
agentfuture:tasks:completed          # 已完成任务（list）
agentfuture:messages:{agent_id}      # 消息队列（list）
agentfuture:lock:{resource}          # 资源锁（string）
agentfuture:channel:tasks             # 任务通知频道（pub/sub）
agentfuture:channel:messages:{agent_id} # 消息通知频道（pub/sub）
```

---

## 部署步骤

### 场景1：单机多Agent（文件后端）

无需额外配置，直接使用：

```python
from agentfuture.src.coordinator.unified_coordinator import UnifiedCoordinator

coord = UnifiedCoordinator("agent1", "Worker")
# 自动使用文件后端
```

### 场景2：多机Agent（Redis后端）

**步骤1：在Master机器启动Redis**

```bash
docker run -d -p 6379:6379 --name agentfuture-redis redis:latest
```

**步骤2：配置Master**

```python
coord = UnifiedCoordinator(
    "master_001",
    "Master",
    backend_type="redis",
    redis_host="localhost"  # Master机器本地
)
```

**步骤3：配置Worker（其他机器）**

```python
coord = UnifiedCoordinator(
    "worker_001",
    "Worker",
    backend_type="redis",
    redis_host="192.168.1.100"  # Master机器的IP
)
```

### 场景3：混合模式（自动切换）

```python
# 自动检测：优先Redis，失败则使用文件
coord = UnifiedCoordinator("agent1", "Worker")
```

---

## 使用示例

### 示例1：Master创建任务

```python
from agentfuture.src.coordinator.unified_coordinator import UnifiedCoordinator

coord = UnifiedCoordinator("master", "Master", backend_type="redis")

# 创建任务
task_id = coord.create_task({
    "description": "处理数据",
    "type": "data_processing",
    "priority": "high"
})

print(f"任务已创建: {task_id}")
```

### 示例2：Worker领取任务

```python
coord = UnifiedCoordinator("worker1", "Worker", backend_type="redis", 
                          redis_host="192.168.1.100")

# 领取任务
task = coord.receive_task(timeout=5)
if task:
    print(f"领取任务: {task['description']}")
    
    # 执行任务
    coord.update_status("working", task['description'], 0.5)
    
    # 完成任务
    coord.complete_task(task['task_id'], {"result": "success"})
```

### 示例3：Agent间消息通信

```python
# Agent A发送消息
coord_a = UnifiedCoordinator("agent_a", "Worker", backend_type="redis")
coord_a.send_message("agent_b", "greeting", {"text": "Hello!"})

# Agent B接收消息
coord_b = UnifiedCoordinator("agent_b", "Worker", backend_type="redis")
messages = coord_b.receive_messages()
for msg in messages:
    print(f"收到消息: {msg['data']}")
```

### 示例4：资源锁（跨机器互斥）

```python
# Agent A获取锁
coord_a = UnifiedCoordinator("agent_a", "Worker", backend_type="redis")
if coord_a.acquire_lock("shared_file.csv", timeout=10):
    try:
        # 处理共享资源
        process_file("shared_file.csv")
    finally:
        coord_a.release_lock("shared_file.csv")

# Agent B（在其他机器）会等待锁释放
coord_b = UnifiedCoordinator("agent_b", "Worker", backend_type="redis",
                             redis_host="192.168.1.100")
if coord_b.acquire_lock("shared_file.csv", timeout=30):
    # 锁已释放，可以处理
    process_file("shared_file.csv")
    coord_b.release_lock("shared_file.csv")
```

---

## 故障排查

### 问题1：Redis连接失败

**症状：**
```
❌ Redis连接失败: Connection refused
```

**解决方案：**
1. 检查Redis是否运行：`redis-cli ping`
2. 检查防火墙：`sudo ufw status`
3. 检查Redis配置：`redis-cli CONFIG GET bind`

### 问题2：Worker无法连接到Master的Redis

**症状：**
```
⚠️ Redis连接失败，切换到文件后端
```

**解决方案：**
1. 检查网络连通性：`ping <Master_IP>`
2. 检查Redis端口：`telnet <Master_IP> 6379`
3. 检查Redis绑定地址（应允许外部连接）

**修改Redis配置：**
```bash
# 编辑 redis.conf
bind 0.0.0.0  # 允许所有IP连接

# 重启Redis
docker restart agentfuture-redis
```

### 问题3：任务丢失

**症状：**
任务创建后Worker领取不到

**解决方案：**
1. 检查任务队列：`redis-cli LLEN agentfuture:tasks:pending`
2. 检查键前缀是否一致
3. 检查Redis持久化配置

### 问题4：心跳超时

**症状：**
Agent显示为离线

**解决方案：**
1. 确保定期调用 `update_heartbeat()`
2. 检查网络延迟
3. 增加心跳间隔

---

## 性能优化

### 1. Redis连接池

```python
# 在应用启动时创建连接池
import redis
pool = redis.ConnectionPool(host='localhost', port=6379, max_connections=50)
```

### 2. 批量操作

```python
# 批量创建任务
for task in tasks:
    coord.create_task(task)
```

### 3. 消息清理

定期清理旧消息和已完成任务：

```python
# 清理7天前的已完成任务
# （在Redis中实现TTL或定期清理脚本）
```

---

## 安全建议

### 1. 设置Redis密码

```bash
docker run -d -p 6379:6379 redis:latest redis-server --requirepass YOUR_PASSWORD
```

```python
coord = UnifiedCoordinator(
    "agent1", "Worker",
    backend_type="redis",
    redis_password="YOUR_PASSWORD"
)
```

### 2. 限制访问IP

```bash
# 在redis.conf中
bind 192.168.1.100  # 只绑定Master IP
```

### 3. 使用SSL/TLS

生产环境建议使用Redis的SSL/TLS连接。

---

## 环境变量配置

```bash
# 强制使用Redis后端
export AGENTFUTURE_BACKEND=redis

# 强制使用文件后端
export AGENTFUTURE_BACKEND=file

# Redis连接信息
export REDIS_HOST=192.168.1.100
export REDIS_PORT=6379
export REDIS_PASSWORD=your_password
```

---

## 完整示例

查看 `examples/multi_machine_demo.py` 获取完整的多机通信演示。

---

**文档版本**: v1.0.0  
**最后更新**: 2026-01-20
