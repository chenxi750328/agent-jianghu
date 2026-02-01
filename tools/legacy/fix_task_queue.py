#!/usr/bin/env python3
"""
修复任务队列 - 阶段1第一步
解决Worker无法领取任务的问题
"""

import json
import time
from pathlib import Path

QUEUE_FILE = Path("/tmp/tigertrade_task_queue.json")

def fix_task_queue():
    """
    修复任务队列问题：
    1. 将assigned中未明确分配的任务移回pending
    2. 清理过期任务
    3. 重置队列状态
    """
    
    print("="*70)
    print("🔧 修复任务队列")
    print("="*70)
    
    if not QUEUE_FILE.exists():
        print("❌ 队列文件不存在")
        return
    
    with open(QUEUE_FILE, 'r') as f:
        queue = json.load(f)
    
    print(f"\n📊 修复前状态:")
    print(f"   Pending: {len(queue.get('pending', []))}")
    print(f"   Assigned: {len(queue.get('assigned', {}))}")
    print(f"   Completed: {len(queue.get('completed', []))}")
    
    # 创建新的队列结构
    new_queue = {
        'pending': [],
        'assigned': {},
        'completed': queue.get('completed', [])
    }
    
    # 处理assigned任务
    current_time = time.time()
    assigned = queue.get('assigned', {})
    
    moved_to_pending = 0
    kept_in_assigned = 0
    
    for task_id, task in assigned.items():
        assigned_to = task.get('assigned_to')
        assigned_at = task.get('assigned_at', 0)
        
        # 检查是否应该移回pending
        should_move = False
        reason = ""
        
        # 情况1: 没有明确的assignee
        if not assigned_to or assigned_to == "master":
            should_move = True
            reason = "无明确负责人"
        
        # 情况2: 分配时间过久（超过30分钟）
        elif assigned_at and (current_time - assigned_at) > 1800:
            should_move = True
            reason = "超时"
        
        if should_move:
            # 清理任务状态，移回pending
            task_clean = {
                'id': task.get('id', task_id),  # 使用task_id作为后备
                'type': task.get('type', 'unknown'),
                'description': task.get('description', ''),
                'priority': task.get('priority', 'medium'),
                'dependencies': task.get('dependencies', []),
                'status': 'pending',
                'assigned_to': None,
                'assigned_at': None,
                'created_at': task.get('created_at', current_time)
            }
            new_queue['pending'].append(task_clean)
            moved_to_pending += 1
            print(f"   ↩️  移回pending: {task.get('description', 'N/A')[:40]} ({reason})")
        else:
            # 保持在assigned
            new_queue['assigned'][task_id] = task
            kept_in_assigned += 1
    
    # 保存修复后的队列
    with open(QUEUE_FILE, 'w') as f:
        json.dump(new_queue, f, indent=2)
    
    print(f"\n✅ 修复完成:")
    print(f"   移回Pending: {moved_to_pending} 个")
    print(f"   保留Assigned: {kept_in_assigned} 个")
    print(f"\n📊 修复后状态:")
    print(f"   Pending: {len(new_queue['pending'])} ✅")
    print(f"   Assigned: {len(new_queue['assigned'])}")
    print(f"   Completed: {len(new_queue['completed'])}")
    
    print("\n" + "="*70)
    print("💡 现在Worker可以通过receive_task()领取任务了！")
    print("="*70)
    
    return new_queue


if __name__ == "__main__":
    result = fix_task_queue()
    
    if result:
        print("\n🚀 下一步:")
        print("   1. 启动Worker: python /home/cx/test_worker.py")
        print("   2. 或直接测试: python /home/cx/test_collaboration.py")
