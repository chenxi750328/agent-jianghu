#!/usr/bin/env python3
"""
类似TOP的实时监控界面
动态刷新，固定位置显示
"""
import json
import time
import os
import subprocess
from pathlib import Path
from datetime import datetime
from collections import Counter

def clear_screen():
    """清屏"""
    print("\033[2J\033[H", end="")

def get_terminal_size():
    """获取终端大小"""
    try:
        rows, cols = os.popen('stty size', 'r').read().split()
        return int(rows), int(cols)
    except:
        return 40, 120

def format_time(seconds):
    """格式化时间"""
    if seconds < 60:
        return f"{seconds:.0f}s"
    elif seconds < 3600:
        return f"{seconds/60:.1f}m"
    else:
        return f"{seconds/3600:.1f}h"

def get_process_info():
    """获取进程信息"""
    try:
        result = subprocess.run(
            ["ps", "aux"], 
            capture_output=True, 
            text=True
        )
        lines = result.stdout.strip().split('\n')[1:]  # 跳过标题行
        
        # 筛选Python进程
        python_procs = []
        for line in lines:
            if 'python' in line.lower() and ('master' in line or 'loop' in line or 'heartbeat' in line):
                parts = line.split()
                if len(parts) >= 11:
                    python_procs.append({
                        'pid': parts[1],
                        'cpu': parts[2],
                        'mem': parts[3],
                        'cmd': ' '.join(parts[10:])[:60]
                    })
        return python_procs
    except:
        return []

def render_ui(iteration, start_time):
    """渲染UI"""
    rows, cols = get_terminal_size()
    current_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    uptime = time.time() - start_time
    
    # 加载数据
    try:
        state = json.loads(Path('/tmp/tigertrade_agent_state.json').read_text())
        queue = json.loads(Path('/tmp/tigertrade_task_queue.json').read_text())
    except:
        state = {'messages': [], 'agents': {}}
        queue = {'assigned': {}}
    
    clear_screen()
    
    # ═══════════════════════════════════════════════════════════════
    # 顶部状态栏
    # ═══════════════════════════════════════════════════════════════
    print("═" * cols)
    title = f"TigerTrade Agent Monitor - TOP View"
    print(f"\033[1;36m{title:^{cols}}\033[0m")
    print(f"Time: {current_time} | Uptime: {format_time(uptime)} | Update: #{iteration}")
    print("═" * cols)
    
    # ═══════════════════════════════════════════════════════════════
    # Agent状态
    # ═══════════════════════════════════════════════════════════════
    print(f"\n\033[1;33m【Agent状态】\033[0m")
    agents = state.get('agents', {})
    
    # 统计最近消息
    messages = state.get('messages', [])
    recent_msgs = [m for m in messages if (time.time() - m.get('timestamp', 0)) < 60]
    msg_by_agent = Counter([m.get('from') for m in recent_msgs])
    
    agent_list = [
        ('claude_master_v2', 'Master'),
        ('proper_agent_v2', 'Worker')
    ]
    
    for agent_id, name in agent_list:
        agent_info = agents.get(agent_id, {})
        last_hb = agent_info.get('last_heartbeat', 0)
        age = time.time() - last_hb if last_hb else 999999
        
        # 状态判断
        if age < 60:
            status = "\033[1;32m●ACTIVE\033[0m"
        elif age < 300:
            status = "\033[1;33m●IDLE  \033[0m"
        else:
            status = "\033[1;31m●DEAD  \033[0m"
        
        msg_count = msg_by_agent.get(agent_id, 0)
        hb_str = format_time(age) if age < 999999 else "N/A"
        
        print(f"  {status} {name:12} | HB: {hb_str:>6} ago | Msg/min: {msg_count:>2}")
    
    # ═══════════════════════════════════════════════════════════════
    # 任务队列
    # ═══════════════════════════════════════════════════════════════
    print(f"\n\033[1;33m【任务队列】\033[0m")
    print(f"{'ID':6} {'TITLE':30} {'STATUS':12} {'PROGRESS':8} {'DEADLINE':10}")
    print("─" * cols)
    
    assigned = queue.get('assigned', {})
    worker_tasks = {k: v for k, v in assigned.items() 
                   if isinstance(v, dict) and v.get('assigned_to') == 'proper_agent_v2'}
    
    if worker_tasks:
        for i, (task_id, task) in enumerate(list(worker_tasks.items())[:10], 1):
            title = task.get('title', task_id)[:28]
            status = task.get('status', 'unknown')
            progress = task.get('progress', 0) * 100
            
            # 状态颜色
            if status == 'completed':
                status_str = f"\033[1;32m{status:12}\033[0m"
            elif status == 'in_progress':
                status_str = f"\033[1;36m{status:12}\033[0m"
            else:
                status_str = f"{status:12}"
            
            # deadline
            deadline = task.get('deadline', 0)
            remaining = deadline - time.time()
            if remaining > 0:
                deadline_str = format_time(remaining)
            else:
                deadline_str = "\033[1;31mOVERDUE\033[0m"
            
            # 进度条
            bar_width = 8
            filled = int(progress / 100 * bar_width)
            bar = "█" * filled + "░" * (bar_width - filled)
            
            print(f"{i:>4}   {title:30} {status_str} {bar} {progress:>5.1f}% {deadline_str:>10}")
    else:
        print("  (no tasks)")
    
    # ═══════════════════════════════════════════════════════════════
    # 最近消息
    # ═══════════════════════════════════════════════════════════════
    print(f"\n\033[1;33m【最近消息】\033[0m (Last 8)")
    print(f"{'TIME':8} {'FROM':18} {'TO':18} {'TYPE':20}")
    print("─" * cols)
    
    recent = messages[-8:]
    for msg in recent:
        ts = datetime.fromtimestamp(msg.get('timestamp', 0)).strftime('%H:%M:%S')
        from_agent = msg.get('from', 'unknown')[:16]
        to_agent = msg.get('to', 'unknown')[:16]
        msg_type = msg.get('type', 'unknown')[:18]
        
        print(f"{ts:8} {from_agent:18} {to_agent:18} {msg_type:20}")
    
    # ═══════════════════════════════════════════════════════════════
    # Python进程
    # ═══════════════════════════════════════════════════════════════
    print(f"\n\033[1;33m【Python进程】\033[0m")
    print(f"{'PID':8} {'CPU%':6} {'MEM%':6} {'COMMAND':50}")
    print("─" * cols)
    
    procs = get_process_info()
    for proc in procs[:10]:
        print(f"{proc['pid']:>7} {proc['cpu']:>6} {proc['mem']:>6} {proc['cmd']:50}")
    
    # ═══════════════════════════════════════════════════════════════
    # 消息统计
    # ═══════════════════════════════════════════════════════════════
    print(f"\n\033[1;33m【消息统计】\033[0m (Last 1 min)")
    
    # 按类型统计
    msg_types = Counter([m.get('type') for m in recent_msgs])
    type_str = " | ".join([f"{k}: {v}" for k, v in msg_types.most_common(5)])
    print(f"  Types: {type_str}")
    
    # 总消息数
    total_msgs = len(messages)
    print(f"  Total messages in state: {total_msgs}")
    
    # ═══════════════════════════════════════════════════════════════
    # 底部状态栏
    # ═══════════════════════════════════════════════════════════════
    print("\n" + "═" * cols)
    print(f"\033[1;36mRefresh: 2s | Press Ctrl+C to exit | All background processes running\033[0m")
    print("═" * cols)

def main():
    """主循环"""
    start_time = time.time()
    iteration = 0
    
    try:
        while True:
            iteration += 1
            render_ui(iteration, start_time)
            time.sleep(2)
    except KeyboardInterrupt:
        clear_screen()
        print("\n" + "═" * 70)
        print(f"  Monitor stopped after {iteration} updates")
        print(f"  Total runtime: {format_time(time.time() - start_time)}")
        print("═" * 70)
        print("\n\033[1;32m✓ Background processes still running!\033[0m\n")

if __name__ == '__main__':
    main()
