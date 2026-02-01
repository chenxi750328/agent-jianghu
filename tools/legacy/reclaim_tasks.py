#!/usr/bin/env python3
"""
任务回收机制 - 回收长时间无响应Worker的任务
"""

import json
import time
from datetime import datetime

def reclaim_stale_tasks(timeout_minutes=30):
    """
    回收超时Worker的任务
    
    Args:
        timeout_minutes: 超时时间（分钟）
    """
    
    print("="*70)
    print("🔄 任务回收机制启动")
    print("="*70)
    print(f"超时设置: {timeout_minutes} 分钟")
    print(f"执行时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*70)
    
    # 读取任务队列
    try:
        with open('/tmp/tigertrade_task_queue.json', 'r') as f:
            queue = json.load(f)
    except FileNotFoundError:
        print("❌ 任务队列文件不存在")
        return
    
    # 读取Agent状态
    try:
        with open('/tmp/tigertrade_agent_state.json', 'r') as f:
            agent_state = json.load(f)
    except FileNotFoundError:
        print("❌ Agent状态文件不存在")
        return
    
    agents = agent_state.get('agents', {})
    assigned = queue.get('assigned', {})
    
    print(f"\n📊 当前状态:")
    print(f"   已分配任务: {len(assigned)} 个")
    print(f"   注册Agent: {len(agents)} 个")
    
    # 检查每个assigned任务
    reclaimed_tasks = []
    current_time = time.time()
    timeout_seconds = timeout_minutes * 60
    
    print(f"\n🔍 检查超时任务...")
    
    for task_id, task in list(assigned.items()):
        assigned_to = task.get('assigned_to', 'unknown')
        assigned_at = task.get('assigned_at', 0)
        
        # 计算已分配时间
        if assigned_at:
            elapsed_time = current_time - assigned_at
            elapsed_minutes = elapsed_time / 60
        else:
            elapsed_time = float('inf')
            elapsed_minutes = float('inf')
        
        # 检查Worker是否在线
        worker_info = agents.get(assigned_to, {})
        last_heartbeat = worker_info.get('last_heartbeat', 0)
        
        if last_heartbeat:
            time_since_heartbeat = current_time - last_heartbeat
            heartbeat_minutes = time_since_heartbeat / 60
        else:
            time_since_heartbeat = float('inf')
            heartbeat_minutes = float('inf')
        
        # 判断是否超时
        is_timeout = (elapsed_minutes > timeout_minutes or 
                     heartbeat_minutes > timeout_minutes)
        
        if is_timeout:
            task_desc = task.get('description', task.get('type', 'N/A'))[:50]
            print(f"\n  ⚠️  超时任务: {task_id}")
            print(f"     描述: {task_desc}")
            print(f"     分配给: {assigned_to}")
            print(f"     分配时间: {elapsed_minutes:.1f} 分钟前")
            print(f"     Worker心跳: {heartbeat_minutes:.1f} 分钟前")
            
            reclaimed_tasks.append((task_id, task))
    
    # 回收任务
    if reclaimed_tasks:
        print(f"\n🔄 回收 {len(reclaimed_tasks)} 个超时任务...")
        
        for task_id, task in reclaimed_tasks:
            # 从assigned删除
            del assigned[task_id]
            
            # 清理任务状态
            task['assigned_to'] = None
            task['assigned_at'] = None
            task['status'] = 'pending'
            
            # 添加到pending
            queue.setdefault('pending', []).append(task)
            
            print(f"   ✅ 回收: {task.get('description', 'N/A')[:40]}")
        
        # 保存更新后的队列
        with open('/tmp/tigertrade_task_queue.json', 'w') as f:
            json.dump(queue, f, indent=2)
        
        print(f"\n✅ 任务回收完成！")
        print(f"   回收任务数: {len(reclaimed_tasks)}")
        print(f"   待办队列: {len(queue['pending'])} 个")
        print(f"   可供其他Worker领取")
        
    else:
        print(f"\n✅ 没有超时任务")
    
    print("\n" + "="*70)
    
    return len(reclaimed_tasks)


if __name__ == "__main__":
    import sys
    
    # 默认30分钟超时，可以通过命令行参数修改
    timeout = 30
    if len(sys.argv) > 1:
        try:
            timeout = int(sys.argv[1])
        except ValueError:
            print("⚠️  无效的超时参数，使用默认值30分钟")
    
    reclaimed = reclaim_stale_tasks(timeout_minutes=timeout)
    
    if reclaimed > 0:
        print(f"\n💡 提示: {reclaimed} 个任务已回收到pending队列")
        print(f"   活跃的Worker可以通过 receive_task() 领取")
    
    sys.exit(0)
