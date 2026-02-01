#!/bin/bash
# 1分钟监控Worker协作状态

echo "🔍 启动Agent协作监控（每1分钟）"
echo "按 Ctrl+C 停止"
echo "="

while true; do
    clear
    python3 /home/cx/monitor_collaboration.py
    echo ""
    echo "⏰ 下次检查: 1分钟后..."
    sleep 60
done
