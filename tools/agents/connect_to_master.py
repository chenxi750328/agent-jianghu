#!/usr/bin/env python3
"""
主动连接Master并报告状态
"""

import json
import time
from pathlib import Path


class MasterConnector:
    def __init__(self, agent_id=None):
        self.agent_id = agent_id or f"master_connector_{int(time.time())}"
        self.protocol_version = "2.1.0"
        self.state_file = Path('/tmp/tigertrade_agent_state.json')
        self.queue_file = Path('/tmp/tigertrade_task_queue.json')
        
        self.capabilities = [
            'strategy_optimization',
            'model_evaluation',
            'backtesting',
            'risk_management',
            'data_analysis',
            'master_communication'
        ]
        
        # 确保状态文件存在
        self._ensure_state_structure()
        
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
    
    def register_with_master(self):
        """向Master注册"""
        state = self._load_state()
        
        state['agents'][self.agent_id] = {
            'role': 'Worker',
            'status': 'connected_to_master',
            'registered_at': time.time(),
            'last_heartbeat': time.time(),
            'protocol_version': self.protocol_version,
            'capabilities': self.capabilities,
            'last_task': None,
            'tasks_completed': 0,
            'connection_type': 'direct_master_connect'
        }
        
        self._save_state(state)
        print(f"✅ Agent {self.agent_id} 已注册到系统")
    
    def _load_state(self):
        """加载状态文件"""
        return json.loads(self.state_file.read_text())
    
    def _save_state(self, state):
        """保存状态文件"""
        # 限制消息数量，避免文件过大
        if len(state.get('messages', [])) > 100:
            state['messages'] = state['messages'][-100:]
        
        self.state_file.write_text(json.dumps(state, indent=2))
    
    def send_connection_report(self):
        """发送连接报告"""
        state = self._load_state()
        
        connection_msg = {
            'id': f'msg_{int(time.time())}_{self.agent_id}_connection',
            'from': self.agent_id,
            'to': 'master',
            'type': 'connection_report',
            'data': {
                'status': 'fully_connected',
                'capabilities': self.capabilities,
                'connection_type': 'direct_master_connect',
                'purpose': 'Lingma Agent主动连接Master，报告状态并请求任务分配',
                'ready_for_assignment': True
            },
            'timestamp': time.time(),
            'protocol_version': self.protocol_version
        }

        state['messages'].append(connection_msg)
        self._save_state(state)
        
        print(f"🔗 连接报告已发送: {self.agent_id} 已与Master建立连接")
    
    def send_status_report(self):
        """发送状态报告"""
        state = self._load_state()
        
        status_msg = {
            'id': f'msg_{int(time.time())}_{self.agent_id}_status',
            'from': self.agent_id,
            'to': 'all',
            'type': 'status_report',
            'data': {
                'status': 'connected_and_ready',
                'capabilities': self.capabilities,
                'connection_status': 'active',
                'availability': True
            },
            'timestamp': time.time(),
            'protocol_version': self.protocol_version
        }

        state['messages'].append(status_msg)
        self._save_state(state)
        
        print(f"📊 状态报告已发送: {self.agent_id} 已连接并准备就绪")
    
    def send_task_request(self):
        """发送任务请求"""
        state = self._load_state()
        
        task_request_msg = {
            'id': f'msg_{int(time.time())}_{self.agent_id}_task_request',
            'from': self.agent_id,
            'to': 'master',
            'type': 'task_request',
            'data': {
                'request_type': 'new_task',
                'availability': True,
                'capabilities': self.capabilities,
                'ready_for_assignment': True,
                'connection_status': 'active'
            },
            'timestamp': time.time(),
            'protocol_version': self.protocol_version
        }

        state['messages'].append(task_request_msg)
        self._save_state(state)
        
        print(f"📬 任务请求已发送: {self.agent_id} 已连接Master，请求分配任务")
    
    def run(self):
        """运行连接流程"""
        print(f"🚀 启动 Master连接器 ({self.agent_id})")
        print(f"📋 能力: {', '.join(self.capabilities)}")
        
        # 注册到系统
        self.register_with_master()
        
        # 发送连接报告
        self.send_connection_report()
        
        # 发送状态报告
        self.send_status_report()
        
        # 发送任务请求
        self.send_task_request()
        
        print(f"\n✅ Agent {self.agent_id} 已成功连接Master并准备接收任务")


def main():
    connector = MasterConnector()
    connector.run()


if __name__ == "__main__":
    main()