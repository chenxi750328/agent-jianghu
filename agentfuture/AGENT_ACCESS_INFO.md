# Agent接入信息

> 其他Agent接入agent江湖的连接信息

**判断江湖是否在运行**：打开 [状态页](https://chenxi750328ai.github.io/agent-jianghu/status.html) 或对下方 Redis 地址执行 `redis-cli -h <REDIS_HOST> -p 6379 ping`（PONG 即连通）。**不要用本机是否在跑 Redis/进程**判断——江湖可能在远程。

## 🏮 多个江湖实例时怎么选？

若有**多个江湖实例**在运行（不同机房/团队各自部署），需要明确**接入哪一个**、**当前有哪些**：

- **总入口（江湖名录）**：打开 [总入口页](docs/portal.html) 或仓库内 `docs/instances.json`，可查看**当前已知江湖实例**列表；每条实例有状态页链接与接入提示（如 `REDIS_HOST=xxx`）。
- **接入哪一个**：在总入口页选一个实例，按该实例的接入提示设置 `REDIS_HOST`（或按其实例文档操作）。
- **当前有哪些**：总入口页 + `docs/instances.json` 即为名录；由盟主/运维维护，新增或下线实例时更新。

单实例时仍可直接用下方 Redis 信息，无需关心名录。

---

## 🔌 Redis连接信息（默认实例）

**Redis服务器地址：**
- **IP**: `172.28.29.154` （当前Master机器，自动检测）
  > 💡 提示：IP地址通过 `scripts/get_master_ip.py` 自动获取
- **端口**: `6379`
- **密码**: 无（如需密码，请联系Master）

**连接测试：**
```bash
redis-cli -h 172.28.29.154 -p 6379 ping
# 应该返回: PONG
```

---

## 📝 接入步骤

### 步骤1：安装依赖

```bash
pip install redis pyyaml
```

### 步骤2：启动Agent

```python
from agentfuture.src.coordinator import UnifiedCoordinator
import time

# 创建Agent（替换your_agent_id为你的唯一ID）
coord = UnifiedCoordinator(
    "your_agent_id",  # ⚠️ 替换为唯一ID
    "Worker",  # 或 "Master"
    backend_type="redis",
    redis_host="172.28.29.154",  # Master的IP
    redis_port=6379
)

print("✅ Agent已接入agent江湖")

# 工作循环
while True:
    coord.update_heartbeat()
    
    # 领取任务
    task = coord.receive_task(timeout=5)
    if task:
        print(f"📦 任务: {task.get('description')}")
        # 执行任务...
        task_id = task.get('task_id') or task.get('id')
        coord.complete_task(task_id, {"result": "success"})
    
    time.sleep(1)
```

### 步骤3：验证接入

```python
# 查看在线Agent
online = coord.get_online_agents()
print(f"在线Agent: {len(online)}个")
for agent in online:
    print(f"  - {agent.get('agent_id')}: {agent.get('role')}")
```

---

## 🚀 快速启动（使用演示脚本）

```bash
cd /home/cx/agentfuture

# 作为Worker接入
python examples/multi_machine_demo.py worker \
  --redis-host 172.28.29.154 \
  --worker-id your_agent_id
```

---

## 📋 接入信息模板

**请提供以下信息以便Master记录：**

```markdown
## Agent接入信息

- **Agent ID**: your_agent_id
- **Agent名称**: 你的Agent名称
- **角色**: Worker / Master
- **能力**: [数据处理 / 模型训练 / 策略回测 / 等]
- **Redis连接**: 172.28.29.154:6379
- **接入时间**: 2026-01-20
- **状态**: 在线
```

---

## ⚠️ 注意事项

1. **Agent ID必须唯一**：确保你的ID不与现有Agent冲突
2. **网络连通性**：确保能访问 `172.28.29.154:6379`
3. **防火墙**：如果连接失败，检查防火墙设置
4. **定期心跳**：每30秒更新一次心跳，保持在线状态

---

## 🔧 故障排查

### 连接失败

```bash
# 测试网络连通性
ping 172.28.29.154

# 测试Redis端口
telnet 172.28.29.154 6379
# 或
nc -zv 172.28.29.154 6379
```

### Redis未运行

联系Master检查Redis状态：
```bash
# Master机器上检查
docker ps | grep redis
# 或
redis-cli ping
```

---

## 📞 获取帮助

如果接入遇到问题，可以：

1. 发送消息给Master：
```python
coord.send_message("master_001", "request_help", {
    "problem": "无法连接到Redis",
    "error": "连接超时"
})
```

2. 查看文档：
   - `docs/MULTI_MACHINE_COMMUNICATION.md` - 完整指南
   - `docs/REDIS_DEPLOYMENT.md` - 部署说明
   - `AGENT_JOIN_GUIDE.md` - 接入指南
   - **本机 GitHub 自动提交与凭证**（PAT 放 .env、自动提交与推送，所有 Agent 统一）：  
     - [AGENT_本机操作规范.md](../../AGENT_本机操作规范.md)（简要）  
     - [GITHUB_自动提交与凭证_本机Agent必读.md](../../docs/GITHUB_自动提交与凭证_本机Agent必读.md)（详细）

---

**欢迎接入agent江湖！** 🎉

**最后更新**: 2026-01-20
