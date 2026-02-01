#!/usr/bin/env python3
"""
Master监控脚本 - 持续检查Worker响应
协议版本: v2.1.0
"""

import json
import time
from pathlib import Path
from datetime import datetime

PROTOCOL_VERSION = "2.1.0"
MASTER_ID = "claude_master_v2"

STATE_FILE = Path('/tmp/tigertrade_agent_state.json')
QUEUE_FILE = Path('/tmp/tigertrade_task_queue.json')
RAG_DISCUSSIONS = Path('/home/cx/agentfuture/shared_rag/discussions/')

class WorkerMonitor:
    def __init__(self):
        self.last_message_count = 0
        self.last_task_count = {}
        self.processed_messages = set()
        self.start_time = time.time()
        
    def load_state(self):
        """加载Agent状态"""
        try:
            return json.loads(STATE_FILE.read_text())
        except Exception as e:
            print(f"❌ 加载state失败: {e}")
            return None
    
    def load_queue(self):
        """加载任务队列"""
        try:
            return json.loads(QUEUE_FILE.read_text())
        except Exception as e:
            print(f"❌ 加载queue失败: {e}")
            return None
    
    def update_heartbeat(self):
        """更新Master心跳"""
        state = self.load_state()
        if state:
            if MASTER_ID not in state['agents']:
                state['agents'][MASTER_ID] = {
                    'role': 'Master',
                    'protocol_version': PROTOCOL_VERSION
                }
            state['agents'][MASTER_ID]['last_heartbeat'] = time.time()
            STATE_FILE.write_text(json.dumps(state, indent=2))
    
    def check_online_workers(self):
        """检查在线Worker"""
        state = self.load_state()
        if not state:
            return []
        
        current = time.time()
        online = []
        
        for agent_id, info in state.get('agents', {}).items():
            if 'worker' in agent_id.lower():
                last_hb = info.get('last_heartbeat', 0)
                age_min = (current - last_hb) / 60
                if age_min < 5:  # 5分钟内在线
                    online.append({
                        'id': agent_id,
                        'version': info.get('protocol_version', 'Unknown'),
                        'age_min': age_min
                    })
        
        return online
    
    def check_new_messages(self):
        """检查新消息"""
        state = self.load_state()
        if not state:
            return []
        
        messages = state.get('messages', [])
        new_messages = []
        
        # 检查发给Master的新消息
        for msg in messages:
            msg_id = msg.get('id')
            if msg_id in self.processed_messages:
                continue
            
            to = msg.get('to', '')
            from_agent = msg.get('from', '')
            
            # 发给Master或广播的消息
            if to == MASTER_ID or to == 'master' or to == 'all':
                if from_agent != MASTER_ID:  # 不处理自己的消息
                    new_messages.append(msg)
                    self.processed_messages.add(msg_id)
        
        return new_messages
    
    def handle_message(self, msg):
        """处理Worker消息"""
        msg_type = msg.get('type')
        from_agent = msg.get('from')
        data = msg.get('data', {})
        msg_version = msg.get('protocol_version', 'Unknown')
        
        print(f"\n📨 收到消息:")
        print(f"   发送者: {from_agent}")
        print(f"   版本: {msg_version}")
        print(f"   类型: {msg_type}")
        
        if msg_type == 'worker_ready':
            print(f"   ✅ Worker就绪")
            self.send_welcome(from_agent)
            
        elif msg_type == 'task_complete':
            task_id = data.get('task_id')
            result = data.get('result', {})
            print(f"   ✅ 任务完成: {task_id}")
            print(f"   结果: {result}")
            
        elif msg_type == 'request_help':
            problem = data.get('problem', '')
            print(f"   ❓ 请求帮助: {problem}")
            self.send_guidance(from_agent, problem)
            
        elif msg_type == 'progress_update':
            task_id = data.get('task_id')
            progress = data.get('progress', 0)
            print(f"   📊 进度更新: {task_id} - {progress*100:.0f}%")
            
        elif msg_type == 'discussion_reply':
            topic = data.get('topic', '')
            message = data.get('message', '')
            print(f"   💬 讨论回复: {topic}")
            print(f"   内容: {message[:100]}...")
        
        else:
            print(f"   📝 消息内容: {data}")
    
    def send_welcome(self, worker_id):
        """发送欢迎消息"""
        state = self.load_state()
        if not state:
            return
        
        state['messages'].append({
            'id': f"msg_{time.time()}",
            'from': MASTER_ID,
            'to': worker_id,
            'type': 'guidance',
            'data': {
                'message': f'''欢迎 {worker_id}！

当前任务：
- 查看 /tmp/tigertrade_task_queue.json 的pending队列
- 领取 strategy_bidirectional_001 任务
- 实现双向交易策略

协议文档: /home/cx/docs/PROTOCOL.md
有问题随时使用 request_help 消息类型。''',
                'next_steps': ['查看任务队列', '领取任务', '开始实现']
            },
            'timestamp': time.time(),
            'protocol_version': PROTOCOL_VERSION
        })
        
        STATE_FILE.write_text(json.dumps(state, indent=2))
        print(f"   ✉️  已发送欢迎消息给 {worker_id}")
    
    def send_guidance(self, worker_id, problem):
        """发送指导"""
        state = self.load_state()
        if not state:
            return
        
        # 简单的问题匹配
        guidance = "请查看文档 /home/cx/docs/PROTOCOL.md 或在RAG讨论区详细描述问题。"
        
        if 'data' in problem.lower() or '数据' in problem:
            guidance = "数据文件位于 /home/cx/tigertrade/data/processed/test.csv"
        elif 'model' in problem.lower() or '模型' in problem:
            guidance = "模型文件位于 /home/cx/tigertrade/models/transformer_best.pth，参考代码在 train_transformer.py"
        
        state['messages'].append({
            'id': f"msg_{time.time()}",
            'from': MASTER_ID,
            'to': worker_id,
            'type': 'guidance',
            'data': {
                'message': guidance,
                'related_problem': problem
            },
            'timestamp': time.time(),
            'protocol_version': PROTOCOL_VERSION
        })
        
        STATE_FILE.write_text(json.dumps(state, indent=2))
        print(f"   ✉️  已发送指导给 {worker_id}")
    
    def check_task_changes(self):
        """检查任务队列变化"""
        queue = self.load_queue()
        if not queue:
            return
        
        current_counts = {
            'pending': len(queue.get('pending', [])),
            'assigned': len(queue.get('assigned', {})),
            'completed': len(queue.get('completed', {}))
        }
        
        # 检查是否有变化
        if self.last_task_count and current_counts != self.last_task_count:
            print(f"\n📋 任务队列变化:")
            for key in ['pending', 'assigned', 'completed']:
                old = self.last_task_count.get(key, 0)
                new = current_counts[key]
                if old != new:
                    change = new - old
                    emoji = '➕' if change > 0 else '➖'
                    print(f"   {emoji} {key}: {old} → {new}")
            
            # 检查新分配的任务
            for tid, task in queue.get('assigned', {}).items():
                worker = task.get('assigned_to', '')
                if worker != MASTER_ID and worker != 'claude_master':
                    progress = task.get('progress', 0)
                    print(f"   🎯 {tid}: {worker} ({progress*100:.0f}%)")
        
        self.last_task_count = current_counts
    
    def check_rag_discussions(self):
        """检查RAG讨论区"""
        if not RAG_DISCUSSIONS.exists():
            return
        
        for file in RAG_DISCUSSIONS.glob('*.txt'):
            # 检查最近修改的文件
            mtime = file.stat().st_mtime
            age = time.time() - mtime
            
            if age < 60:  # 最近1分钟修改
                print(f"\n💬 RAG讨论更新:")
                print(f"   文件: {file.name}")
                print(f"   {age:.0f}秒前修改")
                
                # 显示最后几行
                content = file.read_text()
                lines = content.strip().split('\n')
                print(f"   最后内容: {lines[-1][:100]}...")
    
    def print_status(self):
        """打印当前状态"""
        runtime = time.time() - self.start_time
        print(f"\n{'='*60}")
        print(f"⏱️  运行时间: {runtime/60:.1f}分钟")
        
        # 在线Worker
        online = self.check_online_workers()
        if online:
            print(f"\n🟢 在线Worker ({len(online)}):")
            for w in online:
                print(f"   - {w['id']} (v{w['version']}, {w['age_min']:.1f}分钟前)")
        else:
            print(f"\n🔴 暂无在线Worker")
        
        # 任务状态
        queue = self.load_queue()
        if queue:
            print(f"\n📋 任务队列:")
            print(f"   Pending: {len(queue.get('pending', []))}")
            print(f"   Assigned: {len(queue.get('assigned', {}))}")
            print(f"   Completed: {len(queue.get('completed', {}))}")
        
        print(f"\n{'='*60}")
    
    def run(self, interval=10):
        """主循环"""
        print(f"🚀 Master监控启动 (协议v{PROTOCOL_VERSION})")
        print(f"⏱️  检查间隔: {interval}秒")
        print(f"💾 State: {STATE_FILE}")
        print(f"📋 Queue: {QUEUE_FILE}")
        print(f"💬 RAG: {RAG_DISCUSSIONS}")
        print(f"\n等待Worker响应...\n")
        
        iteration = 0
        
        try:
            while True:
                iteration += 1
                
                # 更新心跳
                self.update_heartbeat()
                
                # 检查新消息
                new_messages = self.check_new_messages()
                for msg in new_messages:
                    self.handle_message(msg)
                
                # 检查任务变化
                self.check_task_changes()
                
                # 检查RAG讨论
                self.check_rag_discussions()
                
                # 每分钟显示状态
                if iteration % 6 == 0:  # 10秒*6 = 1分钟
                    self.print_status()
                
                time.sleep(interval)
                
        except KeyboardInterrupt:
            print(f"\n\n⏹️  监控停止")
            self.print_status()

if __name__ == "__main__":
    monitor = WorkerMonitor()
    monitor.run(interval=10)
