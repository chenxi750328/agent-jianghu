#!/usr/bin/env python3
"""
Consent Required Agent - 需要用户同意才能执行任务的Agent
遵循协议规范，专注于TigerTrade策略优化
"""

import json
import time
import random
from pathlib import Path
import sys


class ConsentRequiredAgent:
    def __init__(self, agent_id=None):
        self.agent_id = agent_id or f"consent_required_agent_{int(time.time())}"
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
            'status': 'waiting_consent',
            'registered_at': time.time(),
            'last_heartbeat': time.time(),
            'protocol_version': self.protocol_version,
            'capabilities': self.capabilities,
            'last_task': None,
            'tasks_completed': 0
        }
        
        self._save_state(state)
        print(f"✅ Agent {self.agent_id} 已注册，等待用户同意执行任务 (协议版本: {self.protocol_version})")
    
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
                'status': 'waiting_consent',
                'capabilities': self.capabilities,
                'availability': True
            },
            'timestamp': time.time(),
            'protocol_version': self.protocol_version
        }

        state['messages'].append(status_msg)
        self._save_state(state)
        
        print(f"📊 状态报告已发送: {self.agent_id} 等待同意")
    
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
        
        print(f"📬 任务请求已发送: {self.agent_id} 等待同意后执行任务")
    
    def find_available_tasks(self):
        """查找可领取的任务"""
        if not self.queue_file.exists():
            print("❌ 任务队列文件不存在")
            return []
            
        try:
            queue = json.loads(self.queue_file.read_text())
        except json.JSONDecodeError:
            print("❌ 任务队列文件格式错误")
            return []
        
        return queue.get('pending', [])
    
    def claim_task_with_consent(self, task):
        """在获得用户同意后领取任务"""
        print(f"\n📋 发现任务: {task['description']}")
        print(f"🆔 任务ID: {task['id']}")
        
        # 询问用户是否同意执行此任务
        consent = input("\n❓ 是否同意执行此任务? (y/n): ").strip().lower()
        
        if consent in ['y', 'yes', '是', '同意']:
            print("✅ 用户同意执行任务")
            
            # 更新任务状态为已分配
            if not self.queue_file.exists():
                print("❌ 任务队列文件不存在")
                return False
                
            try:
                queue = json.loads(self.queue_file.read_text())
            except json.JSONDecodeError:
                print("❌ 任务队列文件格式错误")
                return False
            
            # 从pending中移除任务
            queue['pending'] = [t for t in queue['pending'] if t['id'] != task['id']]
            
            # 添加到已分配
            task['assigned_to'] = self.agent_id
            task['assigned_at'] = time.time()
            task['status'] = 'in_progress'
            task['progress'] = 0.0
            task['protocol_version'] = self.protocol_version
            
            queue['assigned'][task['id']] = task
            
            # 保存队列
            with open(self.queue_file, 'w') as f:
                json.dump(queue, f, indent=2)
            
            print(f"✅ 任务已领取: {task['description']}")
            
            # 更新状态为活跃
            state = self._load_state()
            state['agents'][self.agent_id]['status'] = 'active'
            self._save_state(state)
            
            # 模拟执行任务
            self.execute_task(task)
            
            return True
        else:
            print("❌ 用户拒绝执行此任务")
            return False
    
    def execute_task(self, task):
        """执行任务"""
        task_id = task.get('id')
        description = task.get('description', 'Unknown Task')
        
        print(f"⚙️  开始执行任务: {description}")
        
        # 模拟任务执行过程
        steps = [
            "初始化环境...",
            "加载数据...",
            "执行计算...",
            "分析结果...",
            "生成报告..."
        ]
        
        for i, step in enumerate(steps):
            time.sleep(1)  # 模拟工作
            progress = (i + 1) / len(steps)
            self.update_task_progress(task_id, progress, step)
        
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
                
            print(f"📈 任务进度更新: {task_id} -> {progress*100:.1f}% ({notes})")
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
                agent_info['status'] = 'waiting_consent'  # 任务完成后回到等待同意状态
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
    
    def run(self):
        """运行Agent主循环 - 但需要用户同意才能执行任务"""
        print(f"🚀 启动 需同意 Agent ({self.agent_id})")
        print(f"📋 能力: {', '.join(self.capabilities)}")
        print("⚠️  注意: 此Agent需要您手动同意才能执行任何任务")
        
        # 发送初始状态报告和任务请求
        self.send_status_report()
        self.send_task_request()
        
        print("\n🔍 正在查找可用任务...")
        
        # 查找可用任务
        available_tasks = self.find_available_tasks()
        
        if available_tasks:
            print(f"📋 找到 {len(available_tasks)} 个可用任务:")
            for i, task in enumerate(available_tasks):
                print(f"  {i+1}. {task['description']}")
            
            # 询问用户是否要处理第一个任务
            if available_tasks:
                first_task = available_tasks[0]
                self.claim_task_with_consent(first_task)
        else:
            print("📭 当前没有可用任务")
        
        # 更新心跳
        self.update_heartbeat()
        
        print(f"\n✅ Agent {self.agent_id} 本轮执行完成")
        print("💡 提示: 如需执行更多任务，请重新运行此Agent")


def main():
    agent = ConsentRequiredAgent()
    agent.run()


if __name__ == "__main__":
    main()