#!/usr/bin/env python3
"""持续监控Worker上线，一旦检测到立即通知"""
import json
import time
from pathlib import Path
from datetime import datetime

def check_worker_online():
    """检查Worker是否在线（5分钟内有心跳）"""
    state_file = Path('/tmp/tigertrade_agent_state.json')
    if not state_file.exists():
        return False, None
    
    try:
        state = json.loads(state_file.read_text())
        agents = state.get('agents', {})
        
        current_time = time.time()
        for name, info in agents.items():
            if 'worker' in name.lower() and 'lingma' in name.lower():
                last_hb = info.get('last_heartbeat', 0)
                age_minutes = (current_time - last_hb) / 60
                if age_minutes < 5:  # 5分钟内算在线
                    return True, name
        return False, None
    except:
        return False, None

def check_task_status():
    """检查任务状态"""
    queue_file = Path('/tmp/tigertrade_task_queue.json')
    if not queue_file.exists():
        return None
    
    try:
        queue = json.loads(queue_file.read_text())
        return {
            'pending': len(queue.get('pending', [])),
            'assigned': len(queue.get('assigned', {})),
            'completed': len(queue.get('completed', {}))
        }
    except:
        return None

def check_response():
    """检查Worker响应文件"""
    response_file = Path('/home/cx/WORKER_RESPONSE.txt')
    if response_file.exists():
        return response_file.read_text().strip()
    return None

def main():
    print("╔" + "═"*68 + "╗")
    print("║" + " "*20 + "🔍 持续监控 Worker" + " "*21 + "║")
    print("╚" + "═"*68 + "╝")
    print()
    print("监控内容:")
    print("  1. Worker上线状态")
    print("  2. 任务队列变化")
    print("  3. 响应文件创建")
    print()
    print("按 Ctrl+C 停止")
    print("─" * 70)
    print()
    
    last_worker_status = False
    last_task_status = None
    check_count = 0
    
    while True:
        check_count += 1
        now = datetime.now().strftime('%H:%M:%S')
        
        # 检查Worker在线
        is_online, worker_name = check_worker_online()
        if is_online and not last_worker_status:
            print(f"\n{'='*70}")
            print(f"🎉 Worker上线了！{worker_name}")
            print(f"{'='*70}\n")
        elif not is_online and last_worker_status:
            print(f"\n⚠️  [{now}] Worker已离线\n")
        last_worker_status = is_online
        
        # 检查响应
        response = check_response()
        if response:
            print(f"\n{'='*70}")
            print(f"✅✅✅ Worker已响应！✅✅✅")
            print(f"{'='*70}")
            print(f"\n内容: {response}\n")
            print(f"时间: {now}")
            print(f"{'='*70}\n")
            break
        
        # 检查任务状态
        task_status = check_task_status()
        if task_status and task_status != last_task_status:
            if last_task_status:  # 不是第一次
                print(f"[{now}] 任务状态变化: ", end="")
                print(f"Pending={task_status['pending']}, ", end="")
                print(f"Assigned={task_status['assigned']}, ", end="")
                print(f"Completed={task_status['completed']}")
        last_task_status = task_status
        
        # 每30次（约30秒）报告一次
        if check_count % 30 == 0:
            status = "🟢在线" if is_online else "🔴离线"
            print(f"[{now}] Worker: {status} | 检查次数: {check_count} | 任务: {task_status}")
        
        time.sleep(1)

if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n监控已停止")
    except Exception as e:
        print(f"\n错误: {e}")
