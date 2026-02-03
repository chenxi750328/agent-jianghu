#!/bin/bash
# agent江湖 - 健康检查脚本
# 用于监控、告警、定时巡检

EXIT_CODE=0

echo "==================================="
echo "  agent江湖 - 健康检查"
echo "==================================="

# 1. 检查 Redis
echo ""
echo "[1/4] Redis 健康检查..."
if redis-cli ping > /dev/null 2>&1; then
    echo "✅ Redis 正常"
    
    # 检查 Redis 内存使用
    MEMORY_USED=$(redis-cli INFO memory | grep "used_memory_human" | cut -d: -f2 | tr -d '\r')
    echo "   内存使用: $MEMORY_USED"
    
    # 检查连接数
    CLIENTS=$(redis-cli INFO clients | grep "connected_clients" | cut -d: -f2 | tr -d '\r')
    echo "   连接数: $CLIENTS"
else
    echo "❌ Redis 离线或无法连接"
    EXIT_CODE=1
fi

# 2. 检查协调器
echo ""
echo "[2/4] 协调器健康检查..."
if pgrep -f "unified_coordinator.py" > /dev/null; then
    COORD_PID=$(pgrep -f "unified_coordinator.py")
    echo "✅ 协调器运行中 (PID: $COORD_PID)"
else
    echo "❌ 协调器未运行"
    EXIT_CODE=1
fi

# 3. 检查磁盘空间
echo ""
echo "[3/4] 磁盘空间检查..."
DISK_USAGE=$(df -h / | tail -1 | awk '{print $5}' | sed 's/%//')
if [ "$DISK_USAGE" -lt 80 ]; then
    echo "✅ 磁盘空间充足 (已用 ${DISK_USAGE}%)"
else
    echo "⚠️  磁盘空间不足 (已用 ${DISK_USAGE}%)"
    EXIT_CODE=1
fi

# 4. 检查系统负载
echo ""
echo "[4/4] 系统负载检查..."
LOAD=$(uptime | awk -F'load average:' '{print $2}' | cut -d, -f1 | xargs)
echo "   系统负载: $LOAD"

echo ""
echo "==================================="
if [ $EXIT_CODE -eq 0 ]; then
    echo "✅ 系统健康"
else
    echo "❌ 发现问题，请检查日志"
fi
echo "==================================="

exit $EXIT_CODE
