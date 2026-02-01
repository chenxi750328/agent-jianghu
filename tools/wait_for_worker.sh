#!/bin/bash

echo "======================================"
echo "⏰ 等待 Worker 响应..."
echo "======================================"
echo ""
echo "监控文件: /home/cx/WORKER_RESPONSE.txt"
echo "任务队列: /tmp/tigertrade_task_queue.json"
echo ""
echo "按 Ctrl+C 停止监控"
echo ""

counter=0
while true; do
    counter=$((counter + 1))
    
    # 检查响应文件
    if [ -f "/home/cx/WORKER_RESPONSE.txt" ]; then
        echo ""
        echo "======================================"
        echo "✅ Worker 已响应！"
        echo "======================================"
        echo ""
        cat /home/cx/WORKER_RESPONSE.txt
        echo ""
        exit 0
    fi
    
    # 检查任务状态
    if [ -f "/tmp/tigertrade_task_queue.json" ]; then
        assigned=$(python3 << 'PYEOF'
import json
try:
    data = json.load(open('/tmp/tigertrade_task_queue.json'))
    print(len(data.get('assigned', {})))
except:
    print(0)
PYEOF
)
        completed=$(python3 << 'PYEOF'
import json
try:
    data = json.load(open('/tmp/tigertrade_task_queue.json'))
    print(len(data.get('completed', {})))
except:
    print(0)
PYEOF
)
        
        if [ "$assigned" != "0" ] || [ "$completed" != "0" ]; then
            echo "📊 [检查 $counter] Assigned: $assigned, Completed: $completed"
        fi
    fi
    
    # 每10秒显示一次等待信息
    if [ $((counter % 10)) -eq 0 ]; then
        echo "⏳ [等待 ${counter}秒] 仍在等待 Worker 响应..."
    fi
    
    sleep 1
done
