#!/usr/bin/env python3
"""
agent江湖接入状态检查工具
检查Redis连接、Master状态、Agent注册情况等
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from src.coordinator.unified_coordinator import UnifiedCoordinator

def check_redis_connection(host="localhost", port=6379):
    """检查Redis连接状态"""
    try:
        import redis
        r = redis.Redis(host=host, port=port, socket_connect_timeout=3)
        r.ping()
        return True, None
    except Exception as e:
        return False, str(e)

def check_master_status():
    """检查Master状态"""
    print("🔍 检查Master状态...")
    
    # 尝试连接到不同后端
    backends = [
        ("redis", "localhost", 6379),
        ("file", None, None)
    ]
    
    for backend_type, host, port in backends:
        try:
            print(f"   尝试 {backend_type} 后端...")
            coord = UnifiedCoordinator(
                "status_checker_001",
                "Worker",
                backend_type=backend_type,
                redis_host=host,
                redis_port=port
            )
            
            # 获取在线Agent
            online = coord.get_online_agents()
            masters = [a for a in online if a.get("role") == "Master"]
            workers = [a for a in online if a.get("role") == "Worker"]
            
            print(f"   ✅ {backend_type.upper()} 后端连接成功")
            print(f"   📊 在线状态:")
            print(f"      Master: {len(masters)}个")
            print(f"      Worker: {len(workers)}个")
            
            if masters:
                print("   👑 在线Master:")
                for master in masters:
                    print(f"      - {master.get('agent_id')}")
            
            if workers:
                print("   👷 在线Worker:")
                for worker in workers:
                    print(f"      - {worker.get('agent_id')}")
            
            coord.cleanup()
            return True, backend_type, host
            
        except Exception as e:
            print(f"   ❌ {backend_type} 后端连接失败: {e}")
            continue
    
    return False, None, None

def test_agent_registration():
    """测试Agent注册功能"""
    print("\n🧪 测试Agent注册...")
    
    try:
        # 创建测试Agent
        test_agent = UnifiedCoordinator(
            "test_agent_temp_001",
            "Worker",
            backend_type="file"  # 使用文件后端避免冲突
        )
        
        # 注册并更新状态
        test_agent.update_heartbeat()
        test_agent.update_status("testing", "注册测试", 0.5)
        
        # 检查是否注册成功
        online = test_agent.get_online_agents()
        test_found = any(a.get('agent_id') == 'test_agent_temp_001' for a in online)
        
        if test_found:
            print("   ✅ Agent注册测试通过")
        else:
            print("   ⚠️ Agent注册状态不确定")
        
        test_agent.cleanup()
        return test_found
        
    except Exception as e:
        print(f"   ❌ Agent注册测试失败: {e}")
        return False

def check_task_system():
    """检查任务系统"""
    print("\n📋 检查任务系统...")
    
    try:
        coord = UnifiedCoordinator(
            "task_checker_001",
            "Worker",
            backend_type="file"
        )
        
        # 尝试创建任务
        task_data = {
            "description": "系统检查任务",
            "type": "health_check",
            "priority": "low"
        }
        
        task_id = coord.create_task(task_data)
        print(f"   ✅ 任务创建成功: {task_id}")
        
        # 尝试领取任务
        received_task = coord.receive_task(timeout=1)
        if received_task:
            print("   ✅ 任务领取功能正常")
        else:
            print("   ℹ️ 无待领取任务")
        
        coord.cleanup()
        return True
        
    except Exception as e:
        print(f"   ❌ 任务系统检查失败: {e}")
        return False

def main():
    """主检查函数"""
    print("="*60)
    print("🔧 agent江湖系统状态检查")
    print("="*60)
    print()
    
    # 1. Redis连接检查
    print("1️⃣ Redis连接检查")
    redis_ok, redis_error = check_redis_connection()
    if redis_ok:
        print("   ✅ Redis连接正常")
    else:
        print(f"   ❌ Redis连接失败: {redis_error}")
        print("      提示: 可以启动Redis: docker run -d -p 6379:6379 redis:latest")
    print()
    
    # 2. Master状态检查
    master_ok, backend_type, master_host = check_master_status()
    print()
    
    # 3. Agent注册测试
    registration_ok = test_agent_registration()
    print()
    
    # 4. 任务系统检查
    task_ok = check_task_system()
    print()
    
    # 总结
    print("="*60)
    print("📊 检查总结")
    print("="*60)
    
    checks = [
        ("Redis连接", redis_ok),
        ("Master状态", master_ok),
        ("Agent注册", registration_ok),
        ("任务系统", task_ok)
    ]
    
    passed = sum(1 for _, ok in checks if ok)
    total = len(checks)
    
    print(f"通过: {passed}/{total}")
    for name, ok in checks:
        status = "✅ 通过" if ok else "❌ 失败"
        print(f"   {name}: {status}")
    
    print()
    if passed == total:
        print("🎉 系统状态良好，可以正常接入agent江湖!")
        print("\n📥 接入方式:")
        print("   1. 完整接入: python connect_chenlingma_agent.py")
        print("   2. 快速接入: python quick_join_jianghu.py")
    elif passed >= 2:
        print("⚠️ 系统部分功能可用")
        if not redis_ok:
            print("   建议: 启动Redis服务以支持跨机器协作")
        print("   可以使用文件后端进行单机测试")
    else:
        print("❌ 系统存在问题，建议先解决基础配置")
        print("   1. 检查Python依赖: pip install redis pyyaml")
        print("   2. 启动Redis: docker run -d -p 6379:6379 redis:latest")
        print("   3. 启动Master: python start_agent_jianghu.py")
    
    print("="*60)

if __name__ == "__main__":
    main()