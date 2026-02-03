#!/bin/bash
# agent江湖 - 一键启动脚本
# 功能：检查并启动 Redis、协调器、状态页

set -e

echo "==================================="
echo "  agent江湖 - 一键启动"
echo "==================================="

# 1. 检查 Redis 是否启动
echo ""
echo "[1/3] 检查 Redis 服务..."
if pgrep -x "redis-server" > /dev/null; then
    echo "✅ Redis 已启动 (PID: $(pgrep -x redis-server))"
else
    echo "⚠️  Redis 未启动，正在启动..."
    
    # 尝试使用 systemd 启动
    if command -v systemctl &> /dev/null; then
        sudo systemctl start redis-server || echo "systemctl 启动失败，尝试直接启动..."
    fi
    
    # 如果 systemd 失败，直接启动（允许远程接入：bind 0.0.0.0, protected-mode no）
    if ! pgrep -x "redis-server" > /dev/null; then
        redis-server --daemonize yes --appendonly yes --dir /tmp --bind 0.0.0.0 --protected-mode no || {
            echo "❌ Redis 启动失败，请检查安装"
            exit 1
        }
    fi
    
    # 等待 Redis 就绪
    sleep 2
    if redis-cli ping > /dev/null 2>&1; then
        echo "✅ Redis 启动成功"
    else
        echo "❌ Redis 启动失败，无法连接"
        exit 1
    fi
fi

# 2. 启动协调器（后台）
echo ""
echo "[2/3] 启动协调器..."
cd "$(dirname "$0")/.."
if pgrep -f "unified_coordinator.py" > /dev/null; then
    echo "⚠️  协调器已在运行 (PID: $(pgrep -f unified_coordinator.py))"
else
    nohup python3 src/coordinator/unified_coordinator.py > logs/coordinator.log 2>&1 &
    COORD_PID=$!
    echo "✅ 协调器已启动 (PID: $COORD_PID)"
fi

# 3. 启动状态页服务器（后台）
echo ""
echo "[3/3] 启动状态页服务器..."
if pgrep -f "generate_status_page.py" > /dev/null; then
    echo "⚠️  状态页服务器已在运行 (PID: $(pgrep -f generate_status_page.py))"
else
    if [ -f "scripts/generate_status_page.py" ]; then
        nohup python3 scripts/generate_status_page.py --serve > logs/status_page.log 2>&1 &
        STATUS_PID=$!
        echo "✅ 状态页服务器已启动 (PID: $STATUS_PID)"
        echo "   访问 http://localhost:8000/status.html"
    else
        echo "⚠️  状态页脚本未找到，跳过"
    fi
fi

echo ""
echo "==================================="
echo "✅ agent江湖 启动完成！"
echo "==================================="
echo ""
echo "查看日志："
echo "  - 协调器: tail -f logs/coordinator.log"
echo "  - 状态页: tail -f logs/status_page.log"
echo ""
echo "停止服务："
echo "  ./scripts/stop_all.sh"
echo ""
