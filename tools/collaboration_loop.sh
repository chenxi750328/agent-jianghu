#!/bin/bash

# 协作循环 - 模拟AI应该做的事

echo "🔄 协作循环示例"
echo "这是AI应该遵循的工作模式"
echo ""

ITERATION=0

while true; do
    ITERATION=$((ITERATION + 1))
    echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
    echo "第 $ITERATION 轮循环 - $(date '+%H:%M:%S')"
    echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
    
    echo ""
    echo "📋 1. 做我的任务（模拟）..."
    echo "   - 编写代码片段"
    echo "   - 运行测试"
    echo "   - 分析结果"
    sleep 2
    
    echo ""
    echo "👀 2. 检查Worker消息..."
    python3 << 'PYEOF'
import json, time
from pathlib import Path

state = json.loads(Path('/tmp/tigertrade_agent_state.json').read_text())
current = time.time()

# 检查最近5分钟的消息
new_msgs = []
for msg in state.get('messages', [])[-10:]:
    if msg.get('from') == 'proper_agent_v2':
        age = (current - msg.get('timestamp', 0)) / 60
        if age < 5:
            new_msgs.append(msg)

if new_msgs:
    print(f"   🔔 发现 {len(new_msgs)} 条新消息！")
    for msg in new_msgs[-3:]:
        print(f"      - {msg['type']}")
else:
    print("   ✓ 无新消息")
PYEOF
    
    echo ""
    echo "📢 3. 更新我的状态..."
    echo "   - 任务进度更新"
    echo "   - 广播当前状态"
    
    echo ""
    echo "⏱️  等待5分钟后继续下一轮..."
    echo ""
    
    # 实际部署时这里应该是5-10分钟
    sleep 10  # demo用10秒
    
    if [ $ITERATION -ge 3 ]; then
        echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
        echo "✓ Demo完成（实际应该持续运行）"
        break
    fi
done

