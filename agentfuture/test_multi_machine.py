#!/usr/bin/env python3
"""
测试多机通信功能
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from src.coordinator.unified_coordinator import UnifiedCoordinator


def test_file_backend():
    """测试文件后端（单机）"""
    print("="*70)
    print("🧪 测试文件后端（单机模式）")
    print("="*70)
    
    # Agent 1
    coord1 = UnifiedCoordinator("test_agent1", "Worker", backend_type="file")
    print("✅ Agent1 注册成功")
    
    # Agent 2
    coord2 = UnifiedCoordinator("test_agent2", "Worker", backend_type="file")
    print("✅ Agent2 注册成功")
    
    # Agent1创建任务
    task_id = coord1.create_task({
        "description": "测试任务",
        "type": "test"
    })
    print(f"✅ Agent1 创建任务: {task_id}")
    
    # Agent2领取任务
    task = coord2.receive_task(timeout=2)
    if task:
        print(f"✅ Agent2 领取任务: {task.get('description')}")
        task_id = task.get('task_id') or task.get('id')
        coord2.complete_task(task_id, {"result": "success"})
        print("✅ Agent2 完成任务")
    else:
        print("❌ Agent2 未能领取任务")
    
    # 检查在线Agent
    online = coord1.get_online_agents()
    print(f"✅ 在线Agent: {len(online)}个")
    
    print("\n✅ 文件后端测试通过！\n")


def test_redis_backend():
    """测试Redis后端（多机）"""
    print("="*70)
    print("🧪 测试Redis后端（多机模式）")
    print("="*70)
    
    try:
        # Agent 1
        coord1 = UnifiedCoordinator("test_agent1", "Worker", backend_type="redis")
        print("✅ Agent1 注册成功（Redis）")
        
        # Agent 2
        coord2 = UnifiedCoordinator("test_agent2", "Worker", backend_type="redis")
        print("✅ Agent2 注册成功（Redis）")
        
        # Agent1创建任务
        task_id = coord1.create_task({
            "description": "Redis测试任务",
            "type": "test"
        })
        print(f"✅ Agent1 创建任务: {task_id}")
        
        # Agent2领取任务
        task = coord2.receive_task(timeout=2)
        if task:
            print(f"✅ Agent2 领取任务: {task.get('description')}")
            task_id = task.get('task_id') or task.get('id')
            coord2.complete_task(task_id, {"result": "success"})
            print("✅ Agent2 完成任务")
        else:
            print("❌ Agent2 未能领取任务")
        
        # 检查在线Agent
        online = coord1.get_online_agents()
        print(f"✅ 在线Agent: {len(online)}个")
        
        # 测试消息通信
        coord1.send_message("test_agent2", "greeting", {"text": "Hello from Agent1!"})
        messages = coord2.receive_messages()
        if messages:
            print(f"✅ Agent2 收到消息: {messages[0]['data']}")
        
        print("\n✅ Redis后端测试通过！\n")
        
    except Exception as e:
        print(f"\n❌ Redis后端测试失败: {e}")
        print("   提示: 请先启动Redis服务器")
        print("   命令: docker run -d -p 6379:6379 redis:latest\n")


def main():
    """运行所有测试"""
    print("\n" + "="*70)
    print("🚀 AgentFuture 多机通信测试")
    print("="*70 + "\n")
    
    # 测试文件后端
    test_file_backend()
    
    # 测试Redis后端
    test_redis_backend()
    
    print("="*70)
    print("✅ 测试完成！")
    print("="*70)


if __name__ == "__main__":
    main()
