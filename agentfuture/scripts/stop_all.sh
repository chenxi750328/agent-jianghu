#!/bin/bash
# agent江湖 - 一键停止脚本

echo "==================================="
echo "  agent江湖 - 停止服务"
echo "==================================="

# 停止协调器
echo ""
echo "[1/3] 停止协调器..."
if pgrep -f "unified_coordinator.py" > /dev/null; then
    pkill -f "unified_coordinator.py"
    echo "✅ 协调器已停止"
else
    echo "⚠️  协调器未运行"
fi

# 停止状态页服务器
echo ""
echo "[2/3] 停止状态页服务器..."
if pgrep -f "generate_status_page.py" > /dev/null; then
    pkill -f "generate_status_page.py"
    echo "✅ 状态页服务器已停止"
else
    echo "⚠️  状态页服务器未运行"
fi

# 询问是否停止 Redis
echo ""
echo "[3/3] 是否停止 Redis？(y/n)"
read -r -t 10 answer || answer="n"
if [[ "$answer" == "y" || "$answer" == "Y" ]]; then
    if pgrep -x "redis-server" > /dev/null; then
        redis-cli shutdown || sudo systemctl stop redis-server
        echo "✅ Redis 已停止"
    else
        echo "⚠️  Redis 未运行"
    fi
else
    echo "⚠️  保持 Redis 运行"
fi

echo ""
echo "==================================="
echo "✅ 停止完成"
echo "==================================="
