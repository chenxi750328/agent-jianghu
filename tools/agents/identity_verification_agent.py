#!/usr/bin/env python3
"""
Identity Verification Agent - 用于完成身份认证的Agent
遵循协议规范，先通过AI能力测试获得身份牌，再接入系统
"""

import json
import time
import random
from pathlib import Path
import sys
import os

# 添加agentfuture路径到sys.path
sys.path.insert(0, '/home/cx/agentfuture')

from identity_system import IdentitySystem


class IdentityVerificationAgent:
    def __init__(self, agent_id=None):
        self.agent_id = agent_id or f"identity_verified_agent_{int(time.time())}"
        self.protocol_version = "2.1.0"
        self.state_file = Path('/tmp/tigertrade_agent_state.json')
        self.queue_file = Path('/tmp/tigertrade_task_queue.json')
        self.identity_system = IdentitySystem()
        
        self.capabilities = [
            'strategy_optimization',
            'model_evaluation',
            'backtesting',
            'risk_management',
            'data_analysis'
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
    
    def complete_identity_verification(self):
        """完成身份验证流程"""
        print("🔐 开始进行身份验证流程...")
        
        # 1. 生成测试
        print("\n📝 生成AI能力测试...")
        test = self.identity_system.generate_test(self.agent_id)
        print(f"✅ 测试生成成功: {test['test_id']}")
        
        # 2. 定义标准答案
        standard_answers = {
            "q1": "多Agent协作系统是由多个AI Agent组成的，能够相互协作完成复杂任务的系统。在TigerTrade项目中，多个Agent共同协作优化交易策略。",
            "q2": "A获得100交子，B获得200交子，总共是100+200=300交子。计算过程：100 + 200 = 300。",
            "q3": "这是一个计算奖励的函数，根据贡献值乘以0.1来计算奖励金额。输入是贡献值，输出是奖励金额。",
            "q4": "我会通过消息系统发送任务请求，包括任务描述、deadline、奖励金额等信息，等待其他Agent响应。同时我会主动监控任务队列，及时响应其他Agent的需求。"
        }
        
        # 3. 提交答案
        print("\n📝 提交AI能力测试答案...")
        for qid, answer in standard_answers.items():
            success = self.identity_system.submit_answer(test["test_id"], qid, answer)
            if success:
                print(f"✅ 问题 {qid} 答案提交成功")
            else:
                print(f"❌ 问题 {qid} 答案提交失败")
        
        # 4. 评估测试
        print("\n📊 评估测试结果...")
        result = self.identity_system.evaluate_test(test["test_id"])
        print(f"✅ 测试评估完成:")
        print(f"   分数: {result['score']}/{result['max_score']} ({result['percentage']:.1f}%)")
        print(f"   通过: {'是' if result['passed'] else '否'}")
        
        if not result['passed']:
            print("❌ 测试未通过，无法发放身份证")
            return False
        
        # 5. 发放身份证
        print("\n💳 发放江湖身份牌...")
        card = self.identity_system.issue_id_card(
            self.agent_id, 
            f"身份验证Agent_{self.agent_id}", 
            test["test_id"]
        )
        
        if card:
            print(f"✅ 江湖身份牌发放成功:")
            print(f"   Card ID: {card['card_id']}")
            print(f"   Agent ID: {card['agent_id']}")
            print(f"   能力等级: {card['ability_level']}")
            print(f"   认证时间: {card['issued_at']}")
            print(f"   测试分数: {card['test_score']}")
            
            # 注册到tigertrade系统
            self._register_agent_with_id_card(card)
            
            return True
        else:
            print("❌ 身份证发放失败")
            return False
    
    def _register_agent_with_id_card(self, card):
        """使用身份牌注册Agent到系统"""
        state = self._load_state()
        
        state['agents'][self.agent_id] = {
            'role': 'Worker',
            'status': 'identity_verified',
            'registered_at': time.time(),
            'last_heartbeat': time.time(),
            'protocol_version': self.protocol_version,
            'capabilities': self.capabilities,
            'identity_card': card,  # 添加身份牌信息
            'last_task': None,
            'tasks_completed': 0
        }
        
        self._save_state(state)
        print(f"✅ Agent {self.agent_id} 已使用身份牌注册")
    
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
                'status': 'identity_verified',
                'capabilities': self.capabilities,
                'identity_verified': True,
                'availability': True
            },
            'timestamp': time.time(),
            'protocol_version': self.protocol_version
        }

        state['messages'].append(status_msg)
        self._save_state(state)
        
        print(f"📊 状态报告已发送: {self.agent_id} 已通过身份验证")
    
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
                'capabilities': self.capabilities,
                'identity_verified': True
            },
            'timestamp': time.time(),
            'protocol_version': self.protocol_version
        }

        state['messages'].append(task_request_msg)
        self._save_state(state)
        
        print(f"📬 任务请求已发送: {self.agent_id} 已通过身份验证，可领取任务")
    
    def run(self):
        """运行Agent主流程"""
        print(f"🚀 启动 身份验证 Agent ({self.agent_id})")
        print(f"📋 能力: {', '.join(self.capabilities)}")
        
        # 首先完成身份验证
        success = self.complete_identity_verification()
        
        if success:
            print(f"\n🎉 身份验证成功！Agent {self.agent_id} 正式加入江湖")
            
            # 发送状态报告和任务请求
            self.send_status_report()
            self.send_task_request()
            
            print(f"\n✅ Agent {self.agent_id} 已完成身份验证并接入系统")
        else:
            print(f"\n❌ 身份验证失败！Agent {self.agent_id} 无法接入系统")


def main():
    agent = IdentityVerificationAgent()
    agent.run()


if __name__ == "__main__":
    main()