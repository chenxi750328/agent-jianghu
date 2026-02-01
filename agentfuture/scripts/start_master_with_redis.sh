#!/bin/bash
# Master启动脚本 - 自动启动Redis和Master Agent

echo "🚀 启动AgentFuture Master（包含Redis）"
echo "="*70

# 1. 检查并启动Redis
echo ""
echo "1️⃣ 检查Redis状态..."
if docker ps | grep -q agentfuture-redis; then
    echo "   ✅ Redis已在运行"
elif docker ps -a | grep -q agentfuture-redis; then
    echo "   🔄 启动Redis容器..."
    docker start agentfuture-redis
else
    echo "   🆕 创建Redis容器..."
    docker run -d \
      -p 6379:6379 \
      --name agentfuture-redis \
      --restart unless-stopped \
      redis:latest
fi

# 等待Redis就绪
echo "   ⏳ 等待Redis就绪..."
for i in {1..10}; do
    if redis-cli ping > /dev/null 2>&1; then
        echo "   ✅ Redis已就绪"
        break
    fi
    sleep 1
done

# 2. 启动Master Agent
echo ""
echo "2️⃣ 启动Master Agent..."
cd /home/cx/agentfuture
python examples/multi_machine_demo.py master --redis-host localhost
