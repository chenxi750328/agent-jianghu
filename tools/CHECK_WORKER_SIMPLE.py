#!/usr/bin/env python3
"""简单的Worker状态检查"""
import json
import time
from pathlib import Path
from datetime import datetime

print("\n" + "="*70)
print("🔍 Worker状态检查")
print("="*70 + "\n")

# 1. 检查响应文件
response_file = Path('/home/cx/WORKER_RESPONSE.txt')
print(f"1. 响应文件检查: {response_file}")
if response_file.exists():
    print(f"   ✅ 文件存在！内容:")
    print(f"   {response_file.read_text().strip()}")
else:
    print(f"   ❌ 文件不存在（Worker未响应）")

# 2. 检查任务队列
queue_file = Path('/tmp/tigertrade_task_queue.json')
print(f"\n2. 任务队列检查: {queue_file}")
if queue_file.exists():
    queue = json.loads(queue_file.read_text())
    print(f"   Pending: {len(queue.get('pending', []))}")
    print(f"   Assigned: {len(queue.get('assigned', {}))}")
    print(f"   Completed: {len(queue.get('completed', {}))}")
    
    # 显示pending任务
    for task in queue.get('pending', []):
        print(f"   📋 待办任务: {task.get('id')} - {task.get('description', '')[:50]}")
    
    # 显示assigned任务
    for tid, task in queue.get('assigned', {}).items():
        print(f"   🔄 进行中: {tid} (分配给 {task.get('assigned_to', 'unknown')})")
    
    # 显示completed任务
    for tid, task in queue.get('completed', {}).items():
        print(f"   ✅ 已完成: {tid}")
else:
    print(f"   ❌ 任务队列文件不存在")

# 3. 检查Agent状态
state_file = Path('/tmp/tigertrade_agent_state.json')
print(f"\n3. Agent状态检查: {state_file}")
if state_file.exists():
    state = json.loads(state_file.read_text())
    agents = state.get('agents', {})
    print(f"   注册Agent数量: {len(agents)}")
    
    current_time = time.time()
    for name, info in agents.items():
        last_hb = info.get('last_heartbeat', 0)
        age = (current_time - last_hb) / 60  # 分钟
        status = "🟢在线" if age < 5 else "🔴离线"
        print(f"   {status} {name} (最后心跳: {age:.1f}分钟前)")
else:
    print(f"   ❌ Agent状态文件不存在")

print("\n" + "="*70)
print(f"检查时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
print("="*70 + "\n")
