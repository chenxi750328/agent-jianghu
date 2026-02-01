#!/bin/bash

echo "🔄 启动主动协作循环..."

while true; do
    echo ""
    echo "=== $(date '+%H:%M:%S') 检查Worker活动 ==="
    
    python3 << 'PYEOF'
import json, time
from pathlib import Path

state = json.loads(Path('/tmp/tigertrade_agent_state.json').read_text())
current = time.time()
cutoff = current - 60  # 最近1分钟

# 检查proper_agent_v2的新消息
new_msgs = []
for msg in state.get('messages', [])[-10:]:
    if msg.get('from') == 'proper_agent_v2' and msg.get('timestamp', 0) > cutoff:
        new_msgs.append(msg)

if new_msgs:
    print(f"🟢 发现 {len(new_msgs)} 条新消息！")
    for msg in new_msgs:
        print(f"  • {msg['type']}: {msg.get('data', {}).get('message', '')[:50]}")
else:
    print("⏳ 最近1分钟无新消息，继续等待...")

# 检查任务队列
queue = json.loads(Path('/tmp/tigertrade_task_queue.json').read_text())
print(f"\n📋 任务: Pending={len(queue['pending'])}, Assigned={len(queue['assigned'])}")

PYEOF
    
    sleep 30
done
