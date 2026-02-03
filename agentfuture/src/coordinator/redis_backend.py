#!/usr/bin/env python3
"""
Redis后端实现 - AgentFuture跨机协作核心

功能：
1. 替换本地文件系统为Redis
2. 支持跨机器Agent通信
3. 实时消息推送（pub/sub）
4. 原子操作（任务分配等）
"""

import json
import time
import redis
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, asdict


@dataclass
class AgentInfo:
    """Agent信息"""
    agent_id: str
    role: str
    status: str = "idle"
    registered_at: float = 0
    last_heartbeat: float = 0
    current_task: Optional[str] = None
    
    def to_dict(self):
        """转换为字典，过滤None值（Redis不接受None）"""
        result = asdict(self)
        # 过滤None值，转换为空字符串
        return {k: (v if v is not None else "") for k, v in result.items()}


class RedisBackend:
    """
    Redis后端 - 支持跨机协作
    
    数据结构：
    - agents:{agent_id} -> AgentInfo (hash)
    - heartbeat:{agent_id} -> timestamp (string, TTL=60s)
    - tasks:pending -> [task_json] (list)
    - tasks:assigned:{agent_id} -> [task_json] (list)
    - tasks:completed -> [task_json] (list)
    - messages:{agent_id} -> [message_json] (list)
    - channel:tasks -> pub/sub (新任务通知)
    - channel:messages:{agent_id} -> pub/sub (消息通知)
    """
    
    def __init__(
        self,
        host: str = "localhost",
        port: int = 6379,
        db: int = 0,
        password: Optional[str] = None,
        key_prefix: str = "agentfuture:"
    ):
        """
        初始化Redis后端
        
        Args:
            host: Redis服务器地址
            port: Redis端口
            db: 数据库编号
            password: 密码（如果需要）
            key_prefix: 键前缀（支持多项目）
        """
        self.redis = redis.Redis(
            host=host,
            port=port,
            db=db,
            password=password,
            decode_responses=True
        )
        self.key_prefix = key_prefix
        self.pubsub = self.redis.pubsub()
        
        # 测试连接
        try:
            self.redis.ping()
            print(f"✅ Redis连接成功: {host}:{port}")
        except redis.ConnectionError as e:
            print(f"❌ Redis连接失败: {e}")
            raise
    
    def _key(self, key: str) -> str:
        """添加键前缀"""
        return f"{self.key_prefix}{key}"
    
    # ==================== Agent管理 ====================
    
    def register_agent(self, agent_id: str, role: str) -> bool:
        """
        注册Agent
        
        Args:
            agent_id: Agent唯一ID
            role: Agent角色
        
        Returns:
            是否成功
        """
        agent_info = AgentInfo(
            agent_id=agent_id,
            role=role,
            status="idle",
            registered_at=time.time(),
            last_heartbeat=time.time()
        )
        
        # 保存Agent信息
        key = self._key(f"agents:{agent_id}")
        self.redis.hset(key, mapping=agent_info.to_dict())
        
        # 设置心跳（自动过期）
        self.update_heartbeat(agent_id)
        
        print(f"✅ Agent注册: {agent_id} ({role})")
        return True
    
    def update_heartbeat(self, agent_id: str) -> bool:
        """
        更新心跳（自动过期机制）
        
        Args:
            agent_id: Agent ID
        
        Returns:
            是否成功
        """
        key = self._key(f"heartbeat:{agent_id}")
        self.redis.setex(key, 60, time.time())  # 60秒TTL
        
        # 同时更新Agent信息中的last_heartbeat
        agent_key = self._key(f"agents:{agent_id}")
        self.redis.hset(agent_key, "last_heartbeat", time.time())
        
        return True
    
    def get_online_agents(self) -> List[Dict]:
        """
        获取在线Agent列表
        
        Returns:
            在线Agent列表
        """
        online = []
        
        # 扫描所有心跳键
        pattern = self._key("heartbeat:*")
        for key in self.redis.scan_iter(match=pattern):
            agent_id = key.split(":")[-1]
            
            # 获取Agent信息
            agent_key = self._key(f"agents:{agent_id}")
            if self.redis.exists(agent_key):
                agent_info = self.redis.hgetall(agent_key)
                online.append(agent_info)
        
        return online
    
    def get_agent_info(self, agent_id: str) -> Optional[Dict]:
        """
        获取Agent信息
        
        Args:
            agent_id: Agent ID
        
        Returns:
            Agent信息字典或None
        """
        key = self._key(f"agents:{agent_id}")
        if self.redis.exists(key):
            return self.redis.hgetall(key)
        return None
    
    # ==================== 任务管理 ====================
    
    def create_task(self, task: Dict) -> str:
        """
        创建任务
        
        Args:
            task: 任务字典
        
        Returns:
            任务ID
        
        版本兼容性（v2.1.2+）：
        - 自动添加 protocol_version 字段（若缺失）
        - 老 Agent 创建的任务无此字段，视为 "1.0"
        """
        # 确保有task_id
        if 'task_id' not in task and 'id' not in task:
            task['task_id'] = f"task_{int(time.time()*1000)}"
        
        task_id = task.get('task_id', task.get('id'))
        task['created_at'] = time.time()
        task['status'] = 'pending'
        # 版本兼容：添加 protocol_version（若缺失则默认 "1.0"）
        if 'protocol_version' not in task:
            task['protocol_version'] = "1.0"
        
        # 添加到pending队列
        key = self._key("tasks:pending")
        self.redis.lpush(key, json.dumps(task))
        
        # 发布新任务通知
        channel = self._key("channel:tasks")
        self.redis.publish(channel, json.dumps({
            'type': 'new_task',
            'task_id': task_id
        }))
        
        print(f"✅ 任务创建: {task_id}")
        return task_id
    
    def receive_task(self, agent_id: str, timeout: int = 1) -> Optional[Dict]:
        """
        领取任务（阻塞操作，原子性）
        
        Args:
            agent_id: Agent ID
            timeout: 超时时间（秒）
        
        Returns:
            任务字典或None
        """
        pending_key = self._key("tasks:pending")
        assigned_key = self._key(f"tasks:assigned:{agent_id}")
        
        # 原子操作：从pending移到assigned
        result = self.redis.brpoplpush(
            pending_key,
            assigned_key,
            timeout=timeout
        )
        
        if result:
            task = json.loads(result)
            task['assigned_to'] = agent_id
            task['assigned_at'] = time.time()
            task['status'] = 'assigned'
            
            # 更新任务（重新存储）
            self.redis.lrem(assigned_key, 1, result)
            self.redis.lpush(assigned_key, json.dumps(task))
            
            print(f"✅ 任务领取: {agent_id} <- {task.get('task_id', 'N/A')}")
            return task
        
        return None
    
    def complete_task(self, agent_id: str, task_id: str, result: Dict) -> bool:
        """
        完成任务
        
        Args:
            agent_id: Agent ID
            task_id: 任务ID
            result: 任务结果
        
        Returns:
            是否成功
        """
        assigned_key = self._key(f"tasks:assigned:{agent_id}")
        
        # 查找并移除任务
        tasks = self.redis.lrange(assigned_key, 0, -1)
        for task_json in tasks:
            task = json.loads(task_json)
            if task.get('task_id') == task_id or task.get('id') == task_id:
                # 移除
                self.redis.lrem(assigned_key, 1, task_json)
                
                # 标记完成
                task['status'] = 'completed'
                task['completed_at'] = time.time()
                task['result'] = result
                
                # 添加到completed
                completed_key = self._key("tasks:completed")
                self.redis.lpush(completed_key, json.dumps(task))
                
                print(f"✅ 任务完成: {task_id} by {agent_id}")
                return True
        
        return False
    
    def get_task_status(self) -> Dict:
        """
        获取任务队列状态
        
        Returns:
            状态字典
        """
        pending = self.redis.llen(self._key("tasks:pending"))
        
        # 统计assigned
        pattern = self._key("tasks:assigned:*")
        assigned_total = 0
        for key in self.redis.scan_iter(match=pattern):
            assigned_total += self.redis.llen(key)
        
        completed = self.redis.llen(self._key("tasks:completed"))
        
        return {
            'pending': pending,
            'assigned': assigned_total,
            'completed': completed
        }
    
    # ==================== 消息通信 ====================
    
    def send_message(
        self,
        from_agent: str,
        to_agent: str,
        msg_type: str,
        payload: Dict,
        protocol_version: str = "1.0"
    ) -> bool:
        """
        发送消息
        
        Args:
            from_agent: 发送者ID
            to_agent: 接收者ID
            msg_type: 消息类型
            payload: 消息内容
            protocol_version: 协议版本（v2.1.2+，可选，默认 "1.0"）
        
        Returns:
            是否成功
        
        版本兼容性（v2.1.2+）：
        - 新增 protocol_version 参数，有默认值，不影响老调用
        - 消息中自动携带 protocol_version 字段
        """
        message = {
            'from': from_agent,
            'to': to_agent,
            'type': msg_type,
            'protocol_version': protocol_version,
            'payload': payload,
            'timestamp': time.time()
        }
        
        # 存储消息
        key = self._key(f"messages:{to_agent}")
        self.redis.lpush(key, json.dumps(message))
        
        # 发布通知
        channel = self._key(f"channel:messages:{to_agent}")
        self.redis.publish(channel, json.dumps({
            'type': 'new_message',
            'from': from_agent
        }))
        
        return True
    
    def receive_messages(self, agent_id: str, limit: int = 10) -> List[Dict]:
        """
        接收消息
        
        Args:
            agent_id: Agent ID
            limit: 最多接收数量
        
        Returns:
            消息列表
        """
        key = self._key(f"messages:{agent_id}")
        
        messages = []
        for _ in range(limit):
            msg_json = self.redis.rpop(key)
            if msg_json:
                messages.append(json.loads(msg_json))
            else:
                break
        
        return messages
    
    # ==================== 资源锁管理 ====================
    
    def acquire_lock(self, agent_id: str, resource: str, timeout: float = 30.0) -> bool:
        """
        获取资源锁
        
        Args:
            agent_id: Agent ID
            resource: 资源名称
            timeout: 超时时间（秒）
        
        Returns:
            是否成功
        """
        lock_key = self._key(f"lock:{resource}")
        lock_value = f"{agent_id}:{time.time()}"
        
        start_time = time.time()
        while time.time() - start_time < timeout:
            # 尝试设置锁（如果不存在）
            if self.redis.set(lock_key, lock_value, nx=True, ex=300):  # 5分钟过期
                # 更新Agent的锁定资源列表
                agent_key = self._key(f"agents:{agent_id}")
                locked = self.redis.hget(agent_key, "locked_resources") or "[]"
                locked_list = json.loads(locked)
                if resource not in locked_list:
                    locked_list.append(resource)
                    self.redis.hset(agent_key, "locked_resources", json.dumps(locked_list))
                return True
            
            # 检查锁是否过期
            ttl = self.redis.ttl(lock_key)
            if ttl == -1:  # 没有过期时间，可能是遗留锁
                self.redis.delete(lock_key)
            
            time.sleep(0.1)
        
        return False
    
    def release_lock(self, agent_id: str, resource: str) -> bool:
        """
        释放资源锁
        
        Args:
            agent_id: Agent ID
            resource: 资源名称
        
        Returns:
            是否成功
        """
        lock_key = self._key(f"lock:{resource}")
        
        # 检查锁是否属于当前Agent
        lock_value = self.redis.get(lock_key)
        if lock_value and lock_value.startswith(agent_id):
            self.redis.delete(lock_key)
            
            # 更新Agent的锁定资源列表
            agent_key = self._key(f"agents:{agent_id}")
            locked = self.redis.hget(agent_key, "locked_resources") or "[]"
            locked_list = json.loads(locked)
            if resource in locked_list:
                locked_list.remove(resource)
                self.redis.hset(agent_key, "locked_resources", json.dumps(locked_list))
            return True
        
        return False
    
    def update_status(self, agent_id: str, status: str, task: Optional[str] = None, progress: Optional[float] = None) -> bool:
        """
        更新Agent状态
        
        Args:
            agent_id: Agent ID
            status: 状态
            task: 当前任务
            progress: 进度
        
        Returns:
            是否成功
        """
        agent_key = self._key(f"agents:{agent_id}")
        
        updates = {
            "status": status,
            "last_heartbeat": time.time()
        }
        
        if task is not None:
            updates["task"] = task
        if progress is not None:
            updates["progress"] = progress
        
        self.redis.hset(agent_key, mapping=updates)
        return True
    
    # ==================== Pub/Sub实时通知 ====================
    
    def subscribe_tasks(self, callback):
        """
        订阅任务通知
        
        Args:
            callback: 回调函数 callback(message)
        """
        channel = self._key("channel:tasks")
        self.pubsub.subscribe(**{channel: callback})
        print(f"📡 订阅任务通知: {channel}")
    
    def subscribe_messages(self, agent_id: str, callback):
        """
        订阅消息通知
        
        Args:
            agent_id: Agent ID
            callback: 回调函数
        """
        channel = self._key(f"channel:messages:{agent_id}")
        self.pubsub.subscribe(**{channel: callback})
        print(f"📡 订阅消息通知: {channel}")
    
    def start_listening(self):
        """开始监听pub/sub"""
        print("👂 开始监听...")
        for message in self.pubsub.listen():
            if message['type'] == 'message':
                print(f"📨 收到通知: {message['channel']}")
    
    # ==================== 工具方法 ====================
    
    def clear_all(self):
        """清空所有数据（调试用）"""
        pattern = self._key("*")
        keys = list(self.redis.scan_iter(match=pattern))
        if keys:
            self.redis.delete(*keys)
            print(f"🗑️  清空 {len(keys)} 个键")
    
    def get_stats(self) -> Dict:
        """获取统计信息"""
        return {
            'agents': len(self.get_online_agents()),
            'tasks': self.get_task_status(),
            'redis_keys': len(list(self.redis.scan_iter(match=self._key("*"))))
        }


# ==================== 测试代码 ====================

def test_redis_backend():
    """测试Redis后端"""
    print("="*70)
    print("🧪 测试Redis后端")
    print("="*70)
    
    try:
        # 创建后端
        backend = RedisBackend(host="localhost", key_prefix="test:")
        
        # 清空测试数据
        backend.clear_all()
        
        # 测试1: 注册Agent
        print("\n1️⃣ 测试Agent注册:")
        backend.register_agent("agent1", "Master")
        backend.register_agent("agent2", "Worker")
        
        online = backend.get_online_agents()
        print(f"   在线Agent: {len(online)}个")
        
        # 测试2: 创建和领取任务
        print("\n2️⃣ 测试任务管理:")
        task1 = backend.create_task({'description': '测试任务1'})
        task2 = backend.create_task({'description': '测试任务2'})
        
        status = backend.get_task_status()
        print(f"   Pending: {status['pending']}")
        
        # Agent2领取任务
        task = backend.receive_task("agent2")
        if task:
            print(f"   ✅ Agent2领取: {task['description']}")
            
            # 完成任务
            backend.complete_task("agent2", task['task_id'], {'result': 'success'})
        
        status = backend.get_task_status()
        print(f"   完成后 - Pending: {status['pending']}, Completed: {status['completed']}")
        
        # 测试3: 消息通信
        print("\n3️⃣ 测试消息通信:")
        backend.send_message("agent1", "agent2", "greeting", {'text': 'Hello!'})
        
        messages = backend.receive_messages("agent2")
        print(f"   Agent2收到消息: {len(messages)}条")
        if messages:
            print(f"   内容: {messages[0]['payload']}")
        
        # 测试4: 统计
        print("\n4️⃣ 统计信息:")
        stats = backend.get_stats()
        print(f"   {stats}")
        
        print("\n✅ 测试完成！")
        
    except redis.ConnectionError:
        print("\n❌ Redis未运行，跳过测试")
        print("   启动Redis: docker run -d -p 6379:6379 redis:latest")
    except Exception as e:
        print(f"\n❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
    
    print("="*70)


if __name__ == "__main__":
    test_redis_backend()
