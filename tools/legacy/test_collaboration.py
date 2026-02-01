#!/usr/bin/env python3
"""
测试多Agent协作 - 验证阶段1修复成功
"""

import sys
import time
import json
sys.path.insert(0, '/home/cx/agentfuture')

from src.coordinator.coordinator import AgentCoordinator

# TaskQueue直接导入
import fcntl
from pathlib import Path

class TaskQueue:
    """简化的TaskQueue用于测试"""
    QUEUE_FILE = Path("/tmp/tigertrade_task_queue.json")
    
    def _load(self):
        if self.QUEUE_FILE.exists():
            return json.loads(self.QUEUE_FILE.read_text())
        return {'pending': [], 'assigned': {}, 'completed': []}
    
    def _save(self, queue):
        self.QUEUE_FILE.write_text(json.dumps(queue, indent=2))
    
    def create_task(self, **kwargs):
        queue = self._load()
        task_id = f"test_task_{int(time.time()*1000)}"
        task = {
            'id': task_id,
            'task_id': task_id,
            'status': 'pending',
            'created_at': time.time(),
            **kwargs
        }
        queue['pending'].append(task)
        self._save(queue)
        return task_id
    
    def get_status(self):
        queue = self._load()
        return {
            'pending': len(queue['pending']),
            'assigned': len(queue['assigned']),
            'completed': len(queue['completed'])
        }

def test_collaboration():
    """
    测试完整的多Agent协作流程
    """
    
    print("="*70)
    print("🧪 多Agent协作测试")
    print("="*70)
    
    # 1. 创建Master
    print("\n1️⃣ 创建Master Agent...")
    master = AgentCoordinator("test_master", "Master")
    master.register()
    print("   ✅ Master注册成功")
    
    # 2. 创建测试任务
    print("\n2️⃣ 创建测试任务...")
    task_queue = TaskQueue()
    
    test_tasks = [
        {
            "type": "test",
            "description": "测试任务A：数据处理",
            "priority": "high"
        },
        {
            "type": "test",
            "description": "测试任务B：模型训练",
            "priority": "medium"
        },
        {
            "type": "test",
            "description": "测试任务C：结果评估",
            "priority": "low"
        }
    ]
    
    created_task_ids = []
    for task_data in test_tasks:
        task_id = task_queue.create_task(**task_data)
        created_task_ids.append(task_id)
        print(f"   ✅ 创建: {task_data['description']}")
    
    # 3. 启动Worker 1
    print("\n3️⃣ Worker 1 领取任务...")
    worker1 = AgentCoordinator("test_worker1", "Worker")
    worker1.register()
    
    task1 = worker1.receive_task()
    if task1:
        print(f"   ✅ Worker1 领取: {task1.get('description', 'N/A')}")
        
        # 模拟工作
        time.sleep(0.5)
        
        # 完成任务
        worker1.complete_task(task1['id'], {"result": "success", "output": "数据已处理"})
        print(f"   ✅ Worker1 完成任务")
    else:
        print(f"   ❌ Worker1 无法领取任务")
        return False
    
    # 4. 启动Worker 2
    print("\n4️⃣ Worker 2 领取任务...")
    worker2 = AgentCoordinator("test_worker2", "Worker")
    worker2.register()
    
    task2 = worker2.receive_task()
    if task2:
        print(f"   ✅ Worker2 领取: {task2.get('description', 'N/A')}")
        
        # 模拟工作
        time.sleep(0.5)
        
        # 完成任务
        worker2.complete_task(task2['id'], {"result": "success", "output": "模型已训练"})
        print(f"   ✅ Worker2 完成任务")
    else:
        print(f"   ❌ Worker2 无法领取任务")
        return False
    
    # 5. Worker 1 继续领取
    print("\n5️⃣ Worker 1 领取第二个任务...")
    task3 = worker1.receive_task()
    if task3:
        print(f"   ✅ Worker1 领取: {task3.get('description', 'N/A')}")
        
        # 模拟工作
        time.sleep(0.5)
        
        # 完成任务
        worker1.complete_task(task3['id'], {"result": "success", "output": "评估完成"})
        print(f"   ✅ Worker1 完成任务")
    else:
        print(f"   ⚠️  没有更多任务了")
    
    # 6. 检查最终状态
    print("\n6️⃣ 检查最终状态...")
    status = task_queue.get_status()
    
    print(f"\n📊 任务队列状态:")
    print(f"   Pending: {status.get('pending', 0)}")
    print(f"   Assigned: {status.get('assigned', 0)}")
    print(f"   Completed: {status.get('completed', 0)}")
    
    # 7. 验证
    print("\n7️⃣ 验证结果...")
    success = True
    
    if status.get('completed', 0) >= 2:
        print(f"   ✅ 至少2个任务已完成")
    else:
        print(f"   ❌ 完成任务数不足: {status.get('completed', 0)}")
        success = False
    
    if status.get('pending', 0) == 0 and status.get('assigned', 0) == 0:
        print(f"   ✅ 所有任务已处理")
    else:
        print(f"   ⚠️  还有未处理任务")
    
    # 8. 检查Agent注册
    print("\n8️⃣ 检查Agent状态...")
    with open('/tmp/tigertrade_agent_state.json', 'r') as f:
        agent_state = json.load(f)
    
    agents = agent_state.get('agents', {})
    test_agents = [a for a in agents.keys() if a.startswith('test_')]
    print(f"   注册的测试Agent: {len(test_agents)} 个")
    for agent_id in test_agents:
        print(f"   - {agent_id}: {agents[agent_id].get('role', 'N/A')}")
    
    # 总结
    print("\n" + "="*70)
    if success:
        print("✅ 多Agent协作测试通过！")
        print("="*70)
        print("\n🎉 阶段1修复成功！")
        print("\n💡 下一步:")
        print("   1. 用真实Worker测试TigerTrade任务")
        print("   2. 开始阶段2：协作改进AgentFuture")
        print("   3. 最终目标：跨机协作")
    else:
        print("❌ 多Agent协作测试失败")
        print("="*70)
        print("\n需要进一步调试")
    
    return success


if __name__ == "__main__":
    success = test_collaboration()
    sys.exit(0 if success else 1)
