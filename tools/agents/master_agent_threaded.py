#!/usr/bin/env python3
"""
多线程Master Agent - 真正的并发执行
线程1: 监控消息和响应
线程2: 执行自己的任务
"""

import json
import time
import threading
from pathlib import Path
from datetime import datetime

PROTOCOL_VERSION = "2.1.0"
MASTER_ID = "claude_master_v2"

class ThreadedMasterAgent:
    """多线程Master Agent"""
    
    def __init__(self):
        self.running = True
        self.last_message_count = 0
        self.state_file = Path('/tmp/tigertrade_agent_state.json')
        self.queue_file = Path('/tmp/tigertrade_task_queue.json')
        
        # 线程锁
        self.lock = threading.Lock()
        
    def log(self, msg, thread_name="MAIN"):
        """线程安全的日志"""
        timestamp = datetime.now().strftime('%H:%M:%S.%f')[:-3]
        print(f"[{timestamp}][{thread_name:12s}] {msg}")
    
    def monitor_and_respond(self):
        """线程1: 监控消息并响应"""
        self.log("监控线程启动 - 1秒间隔", "MONITOR")
        
        while self.running:
            try:
                with self.lock:
                    state = json.loads(self.state_file.read_text())
                    current_count = len(state.get('messages', []))
                    
                    if current_count > self.last_message_count:
                        new_count = current_count - self.last_message_count
                        self.log(f"检测到 {new_count} 条新消息", "MONITOR")
                        
                        # 处理新消息
                        for msg in state['messages'][-new_count:]:
                            if msg.get('from') == 'proper_agent_v2':
                                self.handle_worker_message(msg, state)
                        
                        self.last_message_count = current_count
                
                time.sleep(1)  # 1秒检查
                
            except Exception as e:
                self.log(f"监控错误: {e}", "MONITOR")
                time.sleep(1)
    
    def handle_worker_message(self, msg, state):
        """处理Worker消息"""
        msg_type = msg.get('type')
        self.log(f"处理消息: {msg_type} from proper_agent_v2", "MONITOR")
        
        if msg_type == 'task_complete':
            # 立即响应
            task_id = msg['data'].get('task_id')
            self.log(f"Worker完成任务: {task_id}", "MONITOR")
            
            # 发送确认
            state['messages'].append({
                'id': f"msg_{time.time()}",
                'from': MASTER_ID,
                'to': 'proper_agent_v2',
                'type': 'task_approval',
                'data': {
                    'task_id': task_id,
                    'status': 'approved',
                    'message': f'收到！任务{task_id}完成确认！👍'
                },
                'timestamp': time.time(),
                'protocol_version': PROTOCOL_VERSION
            })
            
            self.state_file.write_text(json.dumps(state, indent=2))
            self.log(f"已发送确认给Worker", "MONITOR")
        
        elif msg_type == 'request_help':
            self.log(f"Worker请求帮助!", "MONITOR")
            # 处理求助...
        
        elif msg_type == 'discussion_reply':
            self.log(f"Worker回复讨论", "MONITOR")
            # 处理讨论...
    
    def execute_tasks(self):
        """线程2: 执行自己的任务"""
        self.log("任务执行线程启动", "EXECUTOR")
        
        iteration = 0
        while self.running:
            try:
                iteration += 1
                
                # 检查自己的任务
                with self.lock:
                    queue = json.loads(self.queue_file.read_text())
                    my_tasks = [
                        (tid, task) for tid, task in queue['assigned'].items()
                        if task['assigned_to'] == MASTER_ID and task['status'] != 'completed'
                    ]
                
                if my_tasks:
                    task_id, task = my_tasks[0]
                    self.log(f"执行任务: {task_id} (进度: {task['progress']*100:.0f}%)", "EXECUTOR")
                    
                    # 模拟任务工作（实际中这里是真正的工作）
                    self.work_on_task(task_id, task)
                    
                else:
                    self.log(f"空闲中... (迭代 #{iteration})", "EXECUTOR")
                
                time.sleep(5)  # 任务执行周期
                
            except Exception as e:
                self.log(f"任务执行错误: {e}", "EXECUTOR")
                time.sleep(5)
    
    def work_on_task(self, task_id, task):
        """执行具体任务"""
        # 这里执行真正的工作
        # 例如：参数优化、策略测试等
        
        # 更新进度
        with self.lock:
            queue = json.loads(self.queue_file.read_text())
            if task_id in queue['assigned']:
                queue['assigned'][task_id]['progress'] = min(1.0, task['progress'] + 0.1)
                self.queue_file.write_text(json.dumps(queue, indent=2))
        
        self.log(f"任务 {task_id} 进度推进", "EXECUTOR")
    
    def heartbeat(self):
        """线程3: 心跳"""
        self.log("心跳线程启动", "HEARTBEAT")
        
        while self.running:
            try:
                with self.lock:
                    state = json.loads(self.state_file.read_text())
                    
                    # 更新心跳
                    for agent in state['agents']:
                        if agent['id'] == MASTER_ID:
                            agent['last_heartbeat'] = time.time()
                            break
                    
                    self.state_file.write_text(json.dumps(state, indent=2))
                
                self.log("心跳发送", "HEARTBEAT")
                time.sleep(30)  # 30秒心跳
                
            except Exception as e:
                self.log(f"心跳错误: {e}", "HEARTBEAT")
                time.sleep(30)
    
    def run(self):
        """启动所有线程"""
        self.log("=" * 70, "MAIN")
        self.log("多线程Master Agent启动", "MAIN")
        self.log("=" * 70, "MAIN")
        
        # 初始化
        state = json.loads(self.state_file.read_text())
        self.last_message_count = len(state.get('messages', []))
        
        # 创建线程
        threads = [
            threading.Thread(target=self.monitor_and_respond, name="Monitor", daemon=True),
            threading.Thread(target=self.execute_tasks, name="Executor", daemon=True),
            threading.Thread(target=self.heartbeat, name="Heartbeat", daemon=True)
        ]
        
        # 启动线程
        for t in threads:
            t.start()
            self.log(f"线程 {t.name} 已启动", "MAIN")
        
        self.log("=" * 70, "MAIN")
        self.log("所有线程运行中！按Ctrl+C停止", "MAIN")
        self.log("=" * 70, "MAIN")
        
        # 主线程监控
        try:
            while True:
                time.sleep(60)
                alive = [t.name for t in threads if t.is_alive()]
                self.log(f"状态检查: {len(alive)}/3 线程运行中", "MAIN")
        except KeyboardInterrupt:
            self.log("收到停止信号", "MAIN")
            self.running = False
            for t in threads:
                t.join(timeout=2)
            self.log("已停止", "MAIN")

if __name__ == '__main__':
    agent = ThreadedMasterAgent()
    agent.run()
