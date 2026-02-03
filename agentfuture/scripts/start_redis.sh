#!/bin/bash
# 启动Redis服务器（用于多机通信）

echo "🚀 启动AgentFuture Redis服务器..."

# 检查Docker是否可用
if command -v docker &> /dev/null; then
    echo "使用Docker启动Redis..."
    
    # 检查容器是否已存在
    if docker ps -a | grep -q agentfuture-redis; then
        echo "容器已存在，启动中..."
        docker start agentfuture-redis
    else
        echo "创建新容器（允许远程接入：bind 0.0.0.0, protected-mode no）..."
        docker run -d \
            -p 6379:6379 \
            --name agentfuture-redis \
            --restart unless-stopped \
            redis:latest \
            redis-server --bind 0.0.0.0 --protected-mode no
    fi
    
    echo "✅ Redis已启动"
    echo "   端口: 6379"
    echo "   测试: redis-cli ping"
    
elif command -v redis-server &> /dev/null; then
    echo "使用系统Redis..."
    # 若有项目配置则用项目配置（允许远程接入），否则用系统服务
    REDIS_CONF="$(dirname "$0")/redis-remote.conf"
    if [ -f "$REDIS_CONF" ]; then
        echo "使用项目配置 $REDIS_CONF（允许远程接入）..."
        redis-server "$REDIS_CONF" --daemonize yes || sudo systemctl start redis-server
    else
        sudo systemctl start redis-server
    fi
    echo "✅ Redis已启动"
    
else
    echo "❌ 未找到Redis，请安装："
    echo "   Docker: docker run -d -p 6379:6379 redis:latest"
    echo "   或系统: sudo apt install redis-server"
    exit 1
fi
