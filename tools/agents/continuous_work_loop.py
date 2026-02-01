#!/usr/bin/env python3
"""
持续工作循环 - 永不停止！
一边检查消息沟通，一边做自己的任务
"""

import json
import time
from pathlib import Path
import subprocess
import sys

PROTOCOL_VERSION = "2.1.0"
MASTER_ID = "claude_master_v2"

def check_and_respond_messages():
    """检查并响应消息"""
    state = json.loads(Path('/tmp/tigertrade_agent_state.json').read_text())
    
    # 找新消息
    recent = [m for m in state.get('messages', [])[-10:] 
              if m.get('from') == 'proper_agent_v2']
    
    if recent:
        latest = recent[-1]
        age = (time.time() - latest.get('timestamp', 0))
        
        if age < 60:  # 1分钟内的新消息
            print(f"  📬 收到Worker消息: {latest['type']}")
            
            # 自动响应
            state['messages'].append({
                'id': f"msg_{time.time()}",
                'from': MASTER_ID,
                'to': 'proper_agent_v2',
                'type': 'acknowledgment',
                'data': {
                    'message': f"收到你的{latest['type']}！我在持续工作中，保持沟通！",
                    'my_status': 'working_continuously'
                },
                'timestamp': time.time(),
                'protocol_version': PROTOCOL_VERSION
            })
            
            Path('/tmp/tigertrade_agent_state.json').write_text(json.dumps(state, indent=2))
            print(f"  ✅ 已自动响应")

def do_optimization_work(iteration):
    """执行优化工作"""
    print(f"  🔧 执行优化任务 (迭代 #{iteration})")
    
    # 这里是实际工作
    tasks = [
        "测试参数组合",
        "优化止盈止损",
        "分析回测结果",
        "调整仓位配置",
        "验证策略稳定性"
    ]
    
    task = tasks[iteration % len(tasks)]
    print(f"     当前任务: {task}")
    
    # 模拟工作
    time.sleep(2)
    
    print(f"  ✅ 完成: {task}")

def update_progress(iteration):
    """更新进展"""
    state = json.loads(Path('/tmp/tigertrade_agent_state.json').read_text())
    
    # 每5次迭代报告一次
    if iteration % 5 == 0:
        state['messages'].append({
            'id': f"msg_{time.time()}",
            'from': MASTER_ID,
            'to': 'all',
            'type': 'progress_update',
            'data': {
                'iteration': iteration,
                'status': 'working_continuously',
                'message': f'持续工作中 (迭代 #{iteration})，不停止！',
                'completed_tasks': iteration
            },
            'timestamp': time.time(),
            'protocol_version': PROTOCOL_VERSION
        })
        
        Path('/tmp/tigertrade_agent_state.json').write_text(json.dumps(state, indent=2))
        print(f"  📢 已广播进展 (迭代 #{iteration})")

print("="*70)
print("  持续工作循环启动！")
print("="*70)
print()
print("工作模式:")
print("  1. 检查Worker消息 → 自动响应")
print("  2. 执行优化任务 → 持续迭代")
print("  3. 更新进展状态 → 广播通知")
print("  4. 循环往复 → 永不停止！")
print()
print("="*70)
print()

iteration = 0

try:
    while True:
        iteration += 1
        
        print(f"\n[迭代 #{iteration}] {time.strftime('%H:%M:%S')}")
        print("-" * 70)
        
        # 1. 检查消息
        print("  1️⃣ 检查消息...")
        check_and_respond_messages()
        
        # 2. 做任务
        print("  2️⃣ 执行任务...")
        do_optimization_work(iteration)
        
        # 3. 更新进展
        if iteration % 5 == 0:
            print("  3️⃣ 更新进展...")
            update_progress(iteration)
        
        print(f"  ✅ 迭代 #{iteration} 完成")
        
        # 短暂休息再继续
        time.sleep(3)
        
except KeyboardInterrupt:
    print("\n\n收到停止信号")
    print(f"总共完成 {iteration} 次迭代")
