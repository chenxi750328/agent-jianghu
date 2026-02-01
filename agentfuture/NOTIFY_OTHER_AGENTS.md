# 通知其他Agent接入

## 📢 接入信息

**Redis服务器信息：**
- **IP地址**: `<请填写Master机器的IP>`
- **端口**: `6379`
- **密码**: `<如果有密码，填写这里>`

**接入方式：**

### 方式1：代码接入

```python
from agentfuture.src.coordinator import UnifiedCoordinator
import time

# 创建Agent
coord = UnifiedCoordinator(
    "your_agent_id",  # 替换为你的Agent ID
    "Worker",  # 或 "Master"
    backend_type="redis",
    redis_host="<Master_IP>",  # 填写Master的IP
    redis_port=6379
)

print("✅ Agent已接入")

# 开始工作
while True:
    coord.update_heartbeat()
    task = coord.receive_task(timeout=5)
    if task:
        # 处理任务
        task_id = task.get('task_id') or task.get('id')
        coord.complete_task(task_id, {"result": "success"})
    time.sleep(1)
```

### 方式2：使用演示脚本

```bash
cd /home/cx/agentfuture
python examples/multi_machine_demo.py worker \
  --redis-host <Master_IP> \
  --worker-id your_agent_id
```

---

## 🔍 验证接入

### 检查在线Agent

```python
from agentfuture.src.coordinator import UnifiedCoordinator

coord = UnifiedCoordinator("checker", "Master",
                          backend_type="redis",
                          redis_host="<Master_IP>")

online = coord.get_online_agents()
print(f"当前在线Agent: {len(online)}个")
for agent in online:
    print(f"  ✅ {agent.get('agent_id')}: {agent.get('role')}")
```

---

## 📋 接入清单

其他Agent接入时需要：

1. ✅ **Redis连接信息**
   - IP地址
   - 端口（默认6379）
   - 密码（如果有）

2. ✅ **Agent信息**
   - Agent ID（唯一）
   - Agent角色（Worker/Master）
   - Agent能力描述

3. ✅ **网络要求**
   - 能访问Redis服务器
   - 防火墙允许6379端口

4. ✅ **代码要求**
   - Python 3.8+
   - 安装依赖：`pip install redis pyyaml`

---

## 🚀 快速启动脚本

创建 `start_worker.sh`：

```bash
#!/bin/bash
# Worker Agent启动脚本

AGENT_ID=${1:-"worker_$(hostname)"}
REDIS_HOST=${2:-"localhost"}

echo "🚀 启动Worker Agent: $AGENT_ID"
echo "   连接到Redis: $REDIS_HOST:6379"

cd /home/cx/agentfuture
python examples/multi_machine_demo.py worker \
  --redis-host "$REDIS_HOST" \
  --worker-id "$AGENT_ID"
```

使用：
```bash
chmod +x start_worker.sh
./start_worker.sh worker_001 192.168.1.100
```

---

**请将Redis服务器IP地址告知其他Agent！**
