#!/usr/bin/env python3
"""
Simple Lingma Agent - TigerTrade系统中的工作者Agent
遵循协议规范，专注于完成tigertrade任务
"""

import json
import time
import random
from pathlib import Path
import sys


class SimpleLingmaAgent:
    def __init__(self, agent_id=None):
        self.agent_id = agent_id or f"simple_lingma_agent_{int(time.time())}"
        self.protocol_version = "2.1.0"
        self.state_file = Path('/tmp/tigertrade_agent_state.json')
        self.queue_file = Path('/tmp/tigertrade_task_queue.json')
        self.capabilities = [
            'strategy_optimization',
            'model_evaluation',
            'backtesting',
            'risk_management',
            'data_analysis'
        ]
        
        # 确保状态文件存在
        self._ensure_state_structure()
        
        # 注册Agent
        self._register_agent()
        
    def _ensure_state_structure(self):
        """确保状态文件结构正确"""
        if self.state_file.exists():
            try:
                state = json.loads(self.state_file.read_text())
            except json.JSONDecodeError:
                state = {'agents': {}, 'resources': {}, 'messages': []}
        else:
            state = {'agents': {}, 'resources': {}, 'messages': []}
            
        if 'agents' not in state:
            state['agents'] = {}
        if 'resources' not in state:
            state['resources'] = {}
        if 'messages' not in state:
            state['messages'] = []
            
        self.state_file.write_text(json.dumps(state, indent=2))
    
    def _register_agent(self):
        """注册Agent到系统"""
        state = self._load_state()
        
        state['agents'][self.agent_id] = {
            'role': 'Worker',
            'status': 'ready_for_task',
            'registered_at': time.time(),
            'last_heartbeat': time.time(),
            'protocol_version': self.protocol_version,
            'capabilities': self.capabilities,
            'last_task': None,
            'tasks_completed': 0
        }
        
        self._save_state(state)
        print(f"✅ Agent {self.agent_id} 已注册 (协议版本: {self.protocol_version})")
    
    def _load_state(self):
        """加载状态文件"""
        return json.loads(self.state_file.read_text())
    
    def _save_state(self, state):
        """保存状态文件"""
        # 限制消息数量，避免文件过大
        if len(state.get('messages', [])) > 100:
            state['messages'] = state['messages'][-100:]
        
        self.state_file.write_text(json.dumps(state, indent=2))
    
    def send_status_report(self):
        """发送状态报告"""
        state = self._load_state()
        
        status_msg = {
            'id': f'msg_{int(time.time())}_{self.agent_id}_status',
            'from': self.agent_id,
            'to': 'all',
            'type': 'status_report',
            'data': {
                'status': 'ready_for_task',
                'capabilities': self.capabilities,
                'availability': True
            },
            'timestamp': time.time(),
            'protocol_version': self.protocol_version
        }

        state['messages'].append(status_msg)
        self._save_state(state)
        
        print(f"📊 状态报告已发送: {self.agent_id} 准备就绪")
    
    def send_task_request(self):
        """发送任务请求"""
        state = self._load_state()
        
        task_request_msg = {
            'id': f'msg_{int(time.time())}_{self.agent_id}_task_request',
            'from': self.agent_id,
            'to': 'all',
            'type': 'task_request',
            'data': {
                'request_type': 'new_task',
                'availability': True,
                'capabilities': self.capabilities
            },
            'timestamp': time.time(),
            'protocol_version': self.protocol_version
        }

        state['messages'].append(task_request_msg)
        self._save_state(state)
        
        print(f"📬 任务请求已发送: {self.agent_id} 可领取新任务")
    
    def claim_task(self):
        """尝试领取一个任务"""
        if not self.queue_file.exists():
            print("❌ 任务队列文件不存在")
            return None
            
        try:
            queue = json.loads(self.queue_file.read_text())
        except json.JSONDecodeError:
            print("❌ 任务队列文件格式错误")
            return None
        
        # 检查是否有待处理任务
        if queue.get('pending'):
            # 选择第一个任务
            task = queue['pending'].pop(0)
            task_id = task.get('id', f'task_{int(time.time())}')
            
            # 分配给当前agent
            task['assigned_to'] = self.agent_id
            task['assigned_at'] = time.time()
            task['status'] = 'in_progress'
            task['progress'] = 0.0
            task['protocol_version'] = self.protocol_version
            
            # 移动到已分配任务
            queue['assigned'][task_id] = task
            
            # 保存队列
            with open(self.queue_file, 'w') as f:
                json.dump(queue, f, indent=2)
            
            print(f"✅ 任务已领取: {task['description']}")
            return task
        else:
            print("📋 没有待处理任务")
            return None
    
    def simulate_task_completion(self, task):
        """模拟完成任务的过程"""
        if not task:
            return False
            
        task_id = task.get('id')
        description = task.get('description', 'Unknown Task')
        
        print(f"⚙️  开始处理任务: {description}")
        
        # 更新进度
        for progress in [0.2, 0.4, 0.6, 0.8, 1.0]:
            time.sleep(1)  # 模拟工作
            self.update_task_progress(task_id, progress, f"任务处理进度: {progress*100}%")
        
        # 完成任务
        result = {
            'status': 'success',
            'summary': f'Task {task_id} completed by {self.agent_id}',
            'output': f'Result of {description}'
        }
        
        success = self.complete_task(task_id, result)
        if success:
            print(f"🎉 任务已完成: {description}")
        
        return success
    
    def update_task_progress(self, task_id, progress, notes=None):
        """更新任务进度"""
        if not self.queue_file.exists():
            return False
            
        try:
            queue = json.loads(self.queue_file.read_text())
        except json.JSONDecodeError:
            return False
        
        if task_id in queue.get('assigned', {}):
            task = queue['assigned'][task_id]
            task['progress'] = progress
            if notes:
                task['notes'] = notes
            task['updated_at'] = time.time()
            
            with open(self.queue_file, 'w') as f:
                json.dump(queue, f, indent=2)
                
            print(f"📈 任务进度更新: {task_id} -> {progress*100:.1f}%")
            return True
        return False
    
    def complete_task(self, task_id, result=None):
        """完成任务"""
        if not self.queue_file.exists():
            return False
            
        try:
            queue = json.loads(self.queue_file.read_text())
        except json.JSONDecodeError:
            return False
        
        if task_id in queue.get('assigned', {}):
            task = queue['assigned'][task_id]
            
            # 从assigned移除
            completed_task = queue['assigned'].pop(task_id)
            
            # 添加到completed
            completed_task['status'] = 'completed'
            completed_task['completed_at'] = time.time()
            completed_task['result'] = result or {'status': 'success'}
            
            queue['completed'].append(completed_task)
            
            # 更新agent状态
            state = self._load_state()
            if self.agent_id in state['agents']:
                agent_info = state['agents'][self.agent_id]
                agent_info['tasks_completed'] = agent_info.get('tasks_completed', 0) + 1
                agent_info['last_heartbeat'] = time.time()
            self._save_state(state)
            
            with open(self.queue_file, 'w') as f:
                json.dump(queue, f, indent=2)
                
            return True
        return False
    
    def update_heartbeat(self):
        """更新心跳"""
        state = self._load_state()
        if self.agent_id in state['agents']:
            state['agents'][self.agent_id]['last_heartbeat'] = time.time()
        self._save_state(state)
        
    def run_once(self):
        """执行一次完整的Agent工作流程"""
        print(f"🚀 启动 Simple Lingma Agent ({self.agent_id})")
        print(f"📋 能力: {', '.join(self.capabilities)}")
        
        # 发送初始状态报告和任务请求
        self.send_status_report()
        self.send_task_request()
        
        # 尝试领取并完成一个任务
        task = self.claim_task()
        if task:
            self.simulate_task_completion(task)
        else:
            print("没有可领取的任务")
        
        # 更新心跳
        self.update_heartbeat()
        
        print(f"✅ Agent {self.agent_id} 一轮执行完成")


def main():
    agent = SimpleLingmaAgent()
    agent.run_once()


if __name__ == "__main__":
    main()