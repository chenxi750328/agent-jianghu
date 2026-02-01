#!/usr/bin/env python3
"""
简化版注册Agent脚本
"""
import json
import time
from pathlib import Path

def register_simple_agent():
    # 创建一个新worker ID
    worker_id = 'lingma_agent_v3'

    # 读取当前agent状态文件
    state_file = Path('/tmp/tigertrade_agent_state.json')
    
    # 尝试读取现有状态，如果失败则创建新状态
    try:
        if state_file.exists():
            state = json.loads(state_file.read_text())
        else:
            state = {'agents': {}, 'resources': {}, 'messages': []}
    except json.JSONDecodeError:
        print("⚠️ 状态文件损坏，创建新的状态文件")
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

    # 只保留最近的10条消息
    if 'messages' not in state:
        state['messages'] = []
    
    recent_messages = state['messages'][-10:] if len(state['messages']) > 10 else state['messages']
    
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

    # 只添加最新消息
    recent_messages.append(status_msg)
    recent_messages.append(request_msg)
    state['messages'] = recent_messages

    # 保存状态
    state_file.write_text(json.dumps(state, indent=2))

    print(f'✅ Agent {worker_id} 已注册并发送状态报告和任务请求')

    # 检查任务队列
    queue_file = Path('/tmp/tigertrade_task_queue.json')
    if queue_file.exists():
        try:
            queue = json.loads(queue_file.read_text())
            
            print('\n📋 当前任务队列状态:')
            print(f'- 待处理任务: {len(queue.get("pending", []))}')
            print(f'- 进行中任务: {len(queue.get("assigned", {}))}')
            print(f'- 已完成任务: {len(queue.get("completed", {}))}')
            
            # 显示待处理任务
            pending_tasks = queue.get('pending', [])
            if pending_tasks:
                print('\n📋 所有待处理任务:')
                for i, task in enumerate(pending_tasks):
                    print(f'{i+1}. {task["description"]} (ID: {task["id"]})')
                    
                    # 检查是否适合我们的能力
                    task_desc = task.get('description', '').lower()
                    if any(cap in task_desc for cap in ['optimization', 'strategy', 'backtest', 'risk']):
                        print("   ⭐ 这个任务适合我们的能力！")
                        
        except json.JSONDecodeError:
            print('❌ 无法解析任务队列文件')
    else:
        print('❌ 无法访问任务队列文件')

if __name__ == '__main__':
    register_simple_agent()