#!/usr/bin/env python3
"""
自适应监控 - 根据情况动态调整检查间隔
"""

import json
import time
from pathlib import Path

MASTER_ID = "claude_master_v2"
STATE_FILE = Path('/tmp/tigertrade_agent_state.json')
QUEUE_FILE = Path('/tmp/tigertrade_task_queue.json')

# 间隔配置
URGENT_INTERVAL = 1      # 紧急：1秒
NORMAL_INTERVAL = 5      # 正常：5秒
IDLE_INTERVAL = 30       # 空闲：30秒

class AdaptiveMonitor:
    def __init__(self):
        self.last_message_count = 0
        self.last_check_time = time.time()
        self.current_interval = NORMAL_INTERVAL
        self.unread_messages = 0
        
    def get_state(self):
        """读取状态"""
        try:
            return json.loads(STATE_FILE.read_text())
        except:
            return {'messages': [], 'agents': {}}
    
    def get_queue(self):
        """读取任务队列"""
        try:
            return json.loads(QUEUE_FILE.read_text())
        except:
            return {'pending': [], 'assigned': {}}
    
    def determine_interval(self):
        """动态决定检查间隔"""
        state = self.get_state()
        queue = self.get_queue()
        
        current_msg_count = len(state.get('messages', []))
        
        # 检查是否有新消息
        if current_msg_count > self.last_message_count:
            self.unread_messages = current_msg_count - self.last_message_count
            self.last_message_count = current_msg_count
            
            # 有新消息，快速检查
            return URGENT_INTERVAL
        
        # 检查是否有紧急任务
        pending = queue.get('pending', [])
        urgent_tasks = [t for t in pending if t.get('priority') == 'urgent']
        
        if urgent_tasks:
            return URGENT_INTERVAL
        
        # 检查是否有正在进行的任务
        assigned = queue.get('assigned', {})
        if len(assigned) > 0:
            return NORMAL_INTERVAL
        
        # 都没有，空闲状态
        return IDLE_INTERVAL
    
    def check_messages(self):
        """检查并处理消息"""
        state = self.get_state()
        current = time.time()
        
        # 查找proper_agent_v2的新消息
        for msg in state.get('messages', [])[-10:]:
            if msg.get('from') == 'proper_agent_v2':
                age = (current - msg.get('timestamp', 0)) / 60
                if age < 1:  # 最近1分钟
                    print(f"🔔 proper_agent_v2: {msg['type']}")
                    if msg['type'] in ['task_complete', 'request_help']:
                        print(f"   ⚠️ 需要Master响应！")
    
    def run(self):
        """主循环"""
        print("🚀 自适应监控启动")
        print(f"   紧急间隔: {URGENT_INTERVAL}秒")
        print(f"   正常间隔: {NORMAL_INTERVAL}秒")
        print(f"   空闲间隔: {IDLE_INTERVAL}秒")
        print()
        
        iteration = 0
        
        while True:
            iteration += 1
            
            # 动态决定间隔
            self.current_interval = self.determine_interval()
            
            # 检查消息
            self.check_messages()
            
            # 显示状态
            if iteration % 10 == 0:
                status = "🔴紧急" if self.current_interval == URGENT_INTERVAL else \
                        "🟢正常" if self.current_interval == NORMAL_INTERVAL else "⚪空闲"
                print(f"[{time.strftime('%H:%M:%S')}] {status} 间隔={self.current_interval}秒")
            
            # 等待
            time.sleep(self.current_interval)

if __name__ == '__main__':
    monitor = AdaptiveMonitor()
    try:
        monitor.run()
    except KeyboardInterrupt:
        print("\n⏹️ 监控停止")
