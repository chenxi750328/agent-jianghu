#!/usr/bin/env python3
"""
文件系统后端 - 单机多Agent通信
基于JSON文件和文件锁
"""
import json
import fcntl
import time
from pathlib import Path
from typing import Dict, List, Optional, Any
from .backend_interface import BackendInterface


class FileBackend(BackendInterface):
    """文件系统后端（单机）"""
    
    def __init__(self, state_file: str = "/tmp/tigertrade_agent_state.json",
                 queue_file: str = "/tmp/tigertrade_task_queue.json"):
        self.state_file = Path(state_file)
        self.queue_file = Path(queue_file)
        self._init_files()
    
    def _init_files(self):
        """初始化文件"""
        if not self.state_file.exists():
            self.state_file.parent.mkdir(parents=True, exist_ok=True)
            self.state_file.write_text(json.dumps({
                "agents": {},
                "resources": {},
                "messages": [],
                "created_at": time.time()
            }, indent=2))
        
        if not self.queue_file.exists():
            self.queue_file.parent.mkdir(parents=True, exist_ok=True)
            self.queue_file.write_text(json.dumps({
                "pending": [],
                "assigned": {},
                "completed": []
            }, indent=2))
    
    def _file_lock(self, file_path: Path):
        """文件锁上下文管理器"""
        class FileLock:
            def __init__(self, file_path):
                self.file_path = file_path
                self.lock_file = None
            
            def __enter__(self):
                lock_path = f"{file_path}.lock"
                self.lock_file = open(lock_path, "w")
                fcntl.flock(self.lock_file.fileno(), fcntl.LOCK_EX)
                return self
            
            def __exit__(self, *args):
                fcntl.flock(self.lock_file.fileno(), fcntl.LOCK_UN)
                self.lock_file.close()
        
        return FileLock(file_path)
    
    def _read_state(self) -> Dict:
        """读取状态（带错误处理）"""
        try:
            content = self.state_file.read_text()
            return json.loads(content)
        except (json.JSONDecodeError, FileNotFoundError) as e:
            print(f"⚠️ 状态文件损坏或不存在，重新初始化: {e}")
            # 备份旧文件
            if self.state_file.exists():
                backup = self.state_file.with_suffix('.json.bak')
                self.state_file.rename(backup)
                print(f"   已备份到: {backup}")
            # 重新初始化
            self._init_files()
            return json.loads(self.state_file.read_text())
    
    def _read_queue(self) -> Dict:
        """读取任务队列（带错误处理）"""
        try:
            content = self.queue_file.read_text()
            return json.loads(content)
        except (json.JSONDecodeError, FileNotFoundError) as e:
            print(f"⚠️ 任务队列文件损坏或不存在，重新初始化: {e}")
            # 备份旧文件
            if self.queue_file.exists():
                backup = self.queue_file.with_suffix('.json.bak')
                self.queue_file.rename(backup)
                print(f"   已备份到: {backup}")
            # 重新初始化
            self._init_files()
            return json.loads(self.queue_file.read_text())
    
    def register_agent(self, agent_id: str, role: str) -> bool:
        with self._file_lock(self.state_file):
            state = self._read_state()
            state["agents"][agent_id] = {
                "role": role,
                "status": "idle",
                "task": None,
                "progress": 0.0,
                "locked_resources": [],
                "registered_at": time.time(),
                "last_heartbeat": time.time()
            }
            self.state_file.write_text(json.dumps(state, indent=2))
        return True
    
    def update_heartbeat(self, agent_id: str) -> bool:
        with self._file_lock(self.state_file):
            state = json.loads(self.state_file.read_text())
            if agent_id in state["agents"]:
                state["agents"][agent_id]["last_heartbeat"] = time.time()
                self.state_file.write_text(json.dumps(state, indent=2))
        return True
    
    def get_online_agents(self) -> List[Dict]:
        with self._file_lock(self.state_file):
            state = json.loads(self.state_file.read_text())
            current = time.time()
            online = []
            for agent_id, info in state["agents"].items():
                last_hb = info.get("last_heartbeat", 0)
                if current - last_hb < 60:  # 60秒内在线
                    online.append({"agent_id": agent_id, **info})
            return online
    
    def create_task(self, task: Dict) -> str:
        if 'task_id' not in task and 'id' not in task:
            task['task_id'] = f"task_{int(time.time()*1000)}"
        
        task_id = task.get('task_id', task.get('id'))
        task['created_at'] = time.time()
        task['status'] = 'pending'
        
        with self._file_lock(self.queue_file):
            queue = self._read_queue()
            queue['pending'].append(task)
            self.queue_file.write_text(json.dumps(queue, indent=2))
        
        return task_id
    
    def receive_task(self, agent_id: str, timeout: int = 1) -> Optional[Dict]:
        start_time = time.time()
        while time.time() - start_time < timeout:
            with self._file_lock(self.queue_file):
                queue = self._read_queue()
                if queue['pending']:
                    task = queue['pending'].pop(0)
                    task['assigned_to'] = agent_id
                    task['assigned_at'] = time.time()
                    task['status'] = 'assigned'
                    task_id = task.get('task_id', task.get('id'))
                    queue['assigned'][task_id] = task
                    self.queue_file.write_text(json.dumps(queue, indent=2))
                    return task
            time.sleep(0.1)
        return None
    
    def complete_task(self, agent_id: str, task_id: str, result: Dict) -> bool:
        with self._file_lock(self.queue_file):
            queue = self._read_queue()
            # 确保completed是列表
            if 'completed' not in queue or not isinstance(queue['completed'], list):
                queue['completed'] = []
            
            # 查找任务（可能在assigned字典中）
            task = None
            if task_id in queue.get('assigned', {}):
                task = queue['assigned'].pop(task_id)
            else:
                # 也可能在pending中（不应该发生，但容错处理）
                for t in queue.get('pending', []):
                    if t.get('task_id') == task_id or t.get('id') == task_id:
                        task = t
                        queue['pending'].remove(t)
                        break
            
            if task:
                task['status'] = 'completed'
                task['completed_at'] = time.time()
                task['result'] = result
                queue['completed'].append(task)
                self.queue_file.write_text(json.dumps(queue, indent=2))
                return True
        return False
    
    def send_message(self, from_agent: str, to_agent: str, msg_type: str, payload: Dict) -> bool:
        with self._file_lock(self.state_file):
            state = self._read_state()
            state["messages"].append({
                "id": f"msg_{time.time()}",
                "from": from_agent,
                "to": to_agent,
                "type": msg_type,
                "data": payload,
                "timestamp": time.time()
            })
            self.state_file.write_text(json.dumps(state, indent=2))
        return True
    
    def receive_messages(self, agent_id: str, limit: int = 10) -> List[Dict]:
        with self._file_lock(self.state_file):
            state = self._read_state()
            messages = [
                msg for msg in state["messages"]
                if msg["to"] == agent_id or msg["to"] == "all"
            ][:limit]
            # 删除已读消息
            state["messages"] = [
                msg for msg in state["messages"]
                if msg not in messages
            ]
            self.state_file.write_text(json.dumps(state, indent=2))
        return messages
    
    def acquire_lock(self, agent_id: str, resource: str, timeout: float = 30.0) -> bool:
        start_time = time.time()
        while time.time() - start_time < timeout:
            with self._file_lock(self.state_file):
                state = self._read_state()
                if resource not in state["resources"]:
                    state["resources"][resource] = {
                        "locked_by": agent_id,
                        "locked_at": time.time()
                    }
                    if agent_id in state["agents"]:
                        state["agents"][agent_id]["locked_resources"].append(resource)
                    self.state_file.write_text(json.dumps(state, indent=2))
                    return True
                # 检查锁是否过期
                lock_info = state["resources"][resource]
                if time.time() - lock_info.get("locked_at", 0) > 300:  # 5分钟超时
                    state["resources"][resource] = {
                        "locked_by": agent_id,
                        "locked_at": time.time()
                    }
                    self.state_file.write_text(json.dumps(state, indent=2))
                    return True
            time.sleep(0.1)
        return False
    
    def release_lock(self, agent_id: str, resource: str) -> bool:
        with self._file_lock(self.state_file):
            state = self._read_state()
            if resource in state["resources"]:
                if state["resources"][resource]["locked_by"] == agent_id:
                    del state["resources"][resource]
                    if agent_id in state["agents"]:
                        if resource in state["agents"][agent_id]["locked_resources"]:
                            state["agents"][agent_id]["locked_resources"].remove(resource)
                    self.state_file.write_text(json.dumps(state, indent=2))
                    return True
        return False
    
    def update_status(self, agent_id: str, status: str, task: Optional[str] = None, progress: Optional[float] = None) -> bool:
        with self._file_lock(self.state_file):
            state = self._read_state()
            if agent_id in state["agents"]:
                state["agents"][agent_id]["status"] = status
                if task is not None:
                    state["agents"][agent_id]["task"] = task
                if progress is not None:
                    state["agents"][agent_id]["progress"] = progress
                state["agents"][agent_id]["last_heartbeat"] = time.time()
                self.state_file.write_text(json.dumps(state, indent=2))
                return True
        return False
