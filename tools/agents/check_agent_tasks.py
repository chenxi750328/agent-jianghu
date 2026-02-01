#!/usr/bin/env python3
"""
检查Agent状态和任务队列的脚本
"""
import json
import time
from pathlib import Path

def register_agent_and_check_tasks():
    # 创建一个新worker ID
    worker_id = 'lingma_agent_v3'

    # 读取当前agent状态文件
    state_file = Path('/tmp/tigertrade_agent_state.json')
    if state_file.exists():
        state = json.loads(state_file.read_text())
    else:
        state = {'agents': {}, 'resources': {}, 'messages': []}

    # 注册新agent
    state['agents'][worker_id] = {
        'role': 'Worker',
        'status': 'ready_for_task',
        'registered_at': time.time(),
        'last_heartbeat': time.time(),
        'capabilities': [
            'strategy_optimization',
            'model_evaluation',
            'backtesting',
            'risk_management',
            'data_analysis'
        ]
    }

    # 创建状态报告消息
    status_msg = {
        'id': f'msg_{int(time.time())}_{worker_id}_status',
        'from': worker_id,
        'to': 'all',
        'type': 'status_report',
        'data': {
            'status': 'ready_for_task',
            'capabilities': ['strategy_optimization', 'model_evaluation', 'backtesting', 'risk_management', 'data_analysis']
        },
        'timestamp': time.time()
    }

    # 创建任务请求消息
    request_msg = {
        'id': f'msg_{int(time.time())}_{worker_id}_request',
        'from': worker_id,
        'to': 'all',
        'type': 'task_request',
        'data': {
            'request_type': 'new_task',
            'availability': True,
            'capabilities': ['strategy_optimization', 'model_evaluation', 'backtesting', 'risk_management', 'data_analysis']
        },
        'timestamp': time.time()
    }

    # 添加消息到消息列表
    state['messages'].append(status_msg)
    state['messages'].append(request_msg)

    # 限制消息数量，避免文件过大
    if len(state['messages']) > 100:
        state['messages'] = state['messages'][-100:]

    # 保存状态
    state_file.write_text(json.dumps(state, indent=2))

    print(f'✅ Agent {worker_id} 已注册并发送状态报告和任务请求')

    # 检查任务队列
    queue_file = Path('/tmp/tigertrade_task_queue.json')
    if queue_file.exists():
        queue = json.loads(queue_file.read_text())
        
        print('\n📋 当前任务队列状态:')
        print(f'- 待处理任务: {len(queue.get("pending", []))}')
        print(f'- 进行中任务: {len(queue.get("assigned", {}))}')
        print(f'- 已完成任务: {len(queue.get("completed", {}))}')
        
        # 检查是否有适合我们能力的任务
        pending_tasks = queue.get('pending', [])
        suitable_tasks = []
        
        for task in pending_tasks:
            task_desc = task.get('description', '').lower()
            if any(cap in task_desc for cap in ['optimization', 'strategy', 'backtest', 'risk']):
                suitable_tasks.append(task)
        
        if suitable_tasks:
            print('\n🎯 适合我们能力的任务:')
            for task in suitable_tasks:
                print(f'- {task["description"]} (ID: {task["id"]})')
        else:
            print('\n🤔 没有明显适合我们能力的任务，但我们可以处理任何策略相关的任务')
            
            # 显示所有待处理任务
            print('\n📋 所有待处理任务:')
            for i, task in enumerate(pending_tasks):
                print(f'{i+1}. {task["description"]} (ID: {task["id"]})')
                
                # 如果是参数优化任务，特别关注
                if "parameter" in task["description"].lower() or "optimization" in task["description"].lower():
                    print("   ⭐ 这是一个参数优化任务，非常适合我们的能力！")
    else:
        print('❌ 无法访问任务队列文件')

if __name__ == '__main__':
    register_agent_and_check_tasks()