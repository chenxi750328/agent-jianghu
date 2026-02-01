# Redis服务启动指南

## 🎯 谁负责启动Redis？

### 推荐方案：Master负责启动

**Master机器职责：**
1. ✅ 启动Redis服务器
2. ✅ 运行Master Agent
3. ✅ 管理任务分配
4. ✅ 监控所有Worker

**Worker机器职责：**
1. ✅ 连接到Master的Redis
2. ✅ 领取和执行任务
3. ✅ 发送状态更新

---

## 🚀 启动步骤

### 步骤1：Master启动Redis

**在Master机器上执行：**

```bash
cd /home/cx/agentfuture

# 方式1：使用启动脚本（推荐）
./scripts/start_redis.sh

# 方式2：手动启动Docker
docker run -d \
  -p 6379:6379 \
  --name agentfuture-redis \
  --restart unless-stopped \
  redis:latest

# 方式3：系统Redis
sudo systemctl start redis-server
```

**验证Redis运行：**
```bash
redis-cli ping
# 应该返回: PONG
```

### 步骤2：Master启动Agent

```python
from agentfuture.src.coordinator import UnifiedCoordinator

coord = UnifiedCoordinator(
    "master_001",
    "Master",
    backend_type="redis",
    redis_host="localhost"  # 本地Redis
)

# Master工作循环
while True:
    # 创建任务、分配任务、监控状态...
    pass
```

### 步骤3：Worker连接

**在其他机器上：**

```python
from agentfuture.src.coordinator import UnifiedCoordinator

coord = UnifiedCoordinator(
    "worker_001",
    "Worker",
    backend_type="redis",
    redis_host="<Master的IP>"  # 例如: 172.28.29.154
)
```

---

## 🔄 自动启动方案

### 方案1：系统服务（systemd）

创建 `/etc/systemd/system/agentfuture-redis.service`:

```ini
[Unit]
Description=AgentFuture Redis Server
After=docker.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/bin/docker start agentfuture-redis
ExecStop=/usr/bin/docker stop agentfuture-redis

[Install]
WantedBy=multi-user.target
```

启用服务：
```bash
sudo systemctl enable agentfuture-redis
sudo systemctl start agentfuture-redis
```

### 方案2：Docker自动重启

```bash
docker run -d \
  -p 6379:6379 \
  --name agentfuture-redis \
  --restart unless-stopped \  # 自动重启
  redis:latest
```

### 方案3：启动脚本

创建 `start_master.sh`:

```bash
#!/bin/bash
# Master启动脚本（包含Redis）

echo "🚀 启动AgentFuture Master..."

# 1. 启动Redis
echo "1️⃣ 启动Redis..."
./scripts/start_redis.sh

# 等待Redis就绪
sleep 2
redis-cli ping || exit 1

# 2. 启动Master Agent
echo "2️⃣ 启动Master Agent..."
python examples/multi_machine_demo.py master --redis-host localhost
```

---

## 📋 启动检查清单

### Master机器检查

- [ ] Redis已启动：`redis-cli ping`
- [ ] 端口6379已开放：`sudo ufw allow 6379/tcp`
- [ ] Master Agent已启动
- [ ] 可以创建任务

### Worker机器检查

- [ ] 能ping通Master IP
- [ ] 能连接Redis：`redis-cli -h <Master_IP> ping`
- [ ] Worker Agent已启动
- [ ] 可以领取任务

---

## 🔧 故障排查

### Redis启动失败

```bash
# 检查Docker
docker ps -a | grep redis

# 检查端口占用
sudo netstat -tlnp | grep 6379

# 查看日志
docker logs agentfuture-redis
```

### Worker无法连接

```bash
# 测试网络
ping <Master_IP>

# 测试端口
telnet <Master_IP> 6379

# 检查防火墙
sudo ufw status
```

---

## 🎯 总结

**Redis启动责任：**
- ✅ **Master负责启动**（推荐）
- ✅ 或独立Redis服务器
- ✅ 或使用Docker自动重启

**启动顺序：**
1. Master启动Redis
2. Master启动Agent
3. Worker连接并开始工作

---

**文档版本**: v1.0.0  
**最后更新**: 2026-01-20
