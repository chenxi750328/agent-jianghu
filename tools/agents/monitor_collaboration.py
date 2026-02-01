#!/usr/bin/env python3
"""定期检查Worker消息和任务状态"""
import json
import time
from pathlib import Path
from datetime import datetime

def check_messages():
    """检查新消息"""
    discussions = Path("/home/cx/agentfuture/shared_rag/discussions")
    if discussions.exists():
        files = sorted(discussions.glob("*.txt"), key=lambda p: p.stat().st_mtime, reverse=True)
        
        print(f"\n📬 讨论区文件 ({len(files)}个):")
        for f in files[:5]:
            age = (time.time() - f.stat().st_mtime) / 60
            size = f.stat().st_size
            print(f"   - {f.name:40s} {age:5.1f}分钟前 {size:6d}字节")

def check_task_progress():
    """检查任务进度"""
    try:
        queue = json.load(open('/tmp/tigertrade_task_queue.json'))
        
        print(f"\n📋 任务队列:")
        print(f"   Pending: {len(queue.get('pending', []))}个")
        print(f"   Assigned: {len(queue.get('assigned', {}))}个")
        
        if queue.get('assigned'):
            print(f"\n👷 进行中的任务:")
            for tid, task in list(queue['assigned'].items())[:5]:
                worker = task.get('assigned_to', 'unknown')
                desc = task.get('description', '')[:40]
                progress = task.get('progress', 0)
                notes = task.get('notes', '')
                print(f"   - {worker:20s} {progress*100:3.0f}% {desc}")
                if notes:
                    print(f"     备注: {notes[:60]}")
    except Exception as e:
        print(f"   ❌ 错误: {e}")

def check_online_workers():
    """检查在线Worker"""
    try:
        state = json.load(open('/tmp/tigertrade_agent_state.json'))
        current_time = time.time()
        
        online = []
        for aid, info in state['agents'].items():
            last_hb = info.get('last_heartbeat', 0)
            time_since = (current_time - last_hb) / 60
            if time_since < 5:
                online.append((aid, info.get('role', ''), time_since))
        
        print(f"\n🟢 在线Agent ({len(online)}个):")
        for aid, role, ts in online:
            print(f"   - {aid:30s} {role:20s} {ts:.1f}分钟前")
    except Exception as e:
        print(f"   ❌ 错误: {e}")

if __name__ == "__main__":
    print("="*70)
    print(f"🔍 Agent协作状态监控 - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*70)
    
    check_online_workers()
    check_task_progress()
    check_messages()
    
    print("\n" + "="*70)
