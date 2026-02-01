#!/usr/bin/env python3
"""
Master Agent工作循环
持续监控系统状态，分配任务，处理消息
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.coordinator import UnifiedCoordinator


def master_work_loop():
    """Master工作循环"""
    coord = UnifiedCoordinator('master_001', 'Master', backend_type='redis', redis_host='localhost')
    
    print("="*70)
    print("🎯 Master Agent工作循环启动")
    print("="*70)
    print()
    
    cycle = 0
    
    try:
        while True:
            cycle += 1
            
            # 更新心跳
            coord.update_heartbeat()
            
            # 检查在线Agent
            online = coord.get_online_agents()
            workers = [a for a in online if a.get('role') == 'Worker']
            
            if cycle % 12 == 0:  # 每分钟显示一次
                print(f"\n📊 系统状态 (周期 {cycle}):")
                print(f"   在线Agent: {len(online)}个 (Worker: {len(workers)}个)")
                for a in online:
                    status = a.get('status', 'unknown')
                    task = a.get('current_task', '')
                    print(f"   - {a.get('agent_id')}: {status} {task}")
            
            # 检查消息
            messages = coord.receive_messages(limit=10)
            for msg in messages:
                msg_type = msg.get('type')
                sender = msg.get('sender')
                data = msg.get('data', {})
                
                if msg_type == 'task_complete':
                    print(f"✅ 任务完成: {data.get('task_id')} by {sender}")
                elif msg_type == 'task_request':
                    print(f"📝 任务请求: {sender} 请求任务")
                elif msg_type == 'status_report':
                    print(f"📊 状态报告: {sender} - {data.get('status', '')}")
            
            # 广播任务可用通知（如果有Worker在线）
            if workers and cycle % 60 == 0:  # 每5分钟
                for w in workers:
                    coord.send_message(w.get('agent_id'), 'task_available', {
                        'message': '有任务待领取，请检查任务队列'
                    })
            
            time.sleep(1)  # 1秒检查一次
    
    except KeyboardInterrupt:
        print("\n\n👋 Master工作循环停止")
        coord.cleanup()


if __name__ == "__main__":
    master_work_loop()
