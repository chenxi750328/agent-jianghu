#!/bin/bash
# 立即检查Worker响应

echo "🔍 检查Worker响应..."
echo ""

# 检查在线标记
if [ -f "/home/cx/WORKER_ONLINE.txt" ]; then
    echo "✅ Worker已标记在线:"
    cat /home/cx/WORKER_ONLINE.txt
else
    echo "❌ 未找到在线标记"
fi

echo ""

# 检查状态文件
if [ -f "/home/cx/WORKER_STATUS.txt" ]; then
    echo "✅ Worker状态:"
    cat /home/cx/WORKER_STATUS.txt
else
    echo "❌ 未找到状态文件"
fi

echo ""

# 检查任务进度
echo "📋 任务进度:"
python3 << 'PYEOF'
import json
try:
    q = json.load(open('/tmp/tigertrade_task_queue.json'))
    for tid, t in q['assigned'].items():
        if 'worker_lingma_enhanced' in t.get('assigned_to', ''):
            print(f"  任务: {t['description']}")
            print(f"  进度: {t.get('progress', 0)*100:.0f}%")
            print(f"  备注: {t.get('notes', '无')}")
except:
    print("  ❌ 无法读取")
PYEOF

echo ""
echo "检查完成。"
