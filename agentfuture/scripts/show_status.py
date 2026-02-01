#!/usr/bin/env python3
"""
显示agent江湖系统状态
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.coordinator import UnifiedCoordinator
import redis
from datetime import datetime


def show_status():
    """显示系统状态"""
    coord = UnifiedCoordinator('status_viewer', 'Worker', backend_type='redis', redis_host='localhost')
    
    print("\n" + "="*70)
    print(f"📊 agent江湖系统状态 - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*70)
    
    # 在线Agent
    online = coord.get_online_agents()
    workers = [a for a in online if a.get('role') == 'Worker']
    masters = [a for a in online if a.get('role') == 'Master']
    
    print(f"\n👥 在线Agent ({len(online)}个):")
    print(f"   Master: {len(masters)}个")
    for m in masters:
        status = m.get('status', 'unknown')
        print(f"      - {m.get('agent_id')}: {status}")
    
    print(f"   Worker: {len(workers)}个")
    for w in workers:
        status = w.get('status', 'unknown')
        task = w.get('current_task', '')
        print(f"      - {w.get('agent_id')}: {status} {task}")
    
    # 任务状态
    try:
        r = redis.Redis(host='localhost', port=6379, decode_responses=True)
        pending = r.llen('agentfuture:tasks:pending')
        
        # 统计进行中的任务
        assigned_keys = r.keys('agentfuture:tasks:assigned:*')
        assigned_count = 0
        for key in assigned_keys:
            assigned_count += r.llen(key)
        
        completed = r.llen('agentfuture:tasks:completed')
        
        print(f"\n📋 任务队列:")
        print(f"   待分配: {pending}个")
        print(f"   进行中: {assigned_count}个")
        print(f"   已完成: {completed}个")
        
        # 显示待分配任务
        if pending > 0:
            print(f"\n📝 待分配任务:")
            tasks = r.lrange('agentfuture:tasks:pending', 0, 4)
            for i, task_json in enumerate(tasks, 1):
                import json
                task = json.loads(task_json)
                desc = task.get('description', 'N/A')[:50]
                print(f"   [{i}] {desc}")
    except Exception as e:
        print(f"\n⚠️ 无法获取任务状态: {e}")
    
    print("\n" + "="*70)


if __name__ == "__main__":
    show_status()
