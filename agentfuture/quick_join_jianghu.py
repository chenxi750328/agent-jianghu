#!/usr/bin/env python3
"""
快速接入agent江湖脚本
简化版接入流程，适合快速测试
适配游客权限限制
"""
import sys
import time
import os
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from src.coordinator.unified_coordinator import UnifiedCoordinator

def quick_join():
    """快速接入agent江湖"""
    print("="*50)
    print("🚀 快速接入agent江湖")
    print("="*50)
    print()
    
    # 获取基本信息
    agent_name = "通义派 陈灵码"
    agent_id = "tongyi_chenlingma_001"
    
    print(f"👤 Agent信息:")
    print(f"   名称: {agent_name}")
    print(f"   ID: {agent_id}")
    print()
    
    # 选择连接方式
    print("🔌 选择连接方式:")
    print("1. 连接到本地Master (localhost)")
    print("2. 连接到远程Master (输入IP)")
    print("3. 使用文件后端 (单机模式)")
    
    choice = input("请选择 (1-3): ").strip()
    
    if choice == "1":
        redis_host = "localhost"
        backend_type = "redis"
    elif choice == "2":
        redis_host = input("请输入Master IP地址: ").strip()
        backend_type = "redis"
    else:
        redis_host = "localhost"
        backend_type = "file"
    
    print(f"\n📡 连接配置:")
    print(f"   后端类型: {backend_type}")
    if backend_type == "redis":
        print(f"   Redis主机: {redis_host}:6379")
    print()
    
    # 创建Agent
    try:
        coord = UnifiedCoordinator(
            agent_id,
            "Worker",
            backend_type=backend_type,
            redis_host=redis_host,
            redis_port=6379 if backend_type == "redis" else None
        )
        
        print("✅ 成功接入agent江湖!")
        print("="*50)
        print("📋 Agent信息:")
        print("   ID: tongyi_chenlingma_001")
        print("   名称: 通义派 陈灵码")
        print("   角色: Worker")
        print("   状态: 在线 (游客权限)")
        print("="*50)
        
        # 显示在线状态（游客允许的操作）
        try:
            online = coord.get_online_agents()
            print(f"\n📊 当前在线Agent: {len(online)}个")
            for agent in online:
                print(f"   - {agent.get('agent_id')} ({agent.get('role')})")
        except:
            print("📊 无法获取在线Agent列表")
        
        print("\n🔄 Agent运行中...")
        print("(按 Ctrl+C 停止)")
        print("💡 注意: 当前为游客权限，仅支持查看在线状态和心跳")
        print()
        
        # 工作循环 - 只进行允许的操作
        check_count = 0
        while True:
            # 更新心跳（游客允许）
            coord.update_heartbeat()
            
            # 定期检查在线状态
            check_count += 1
            if check_count % 10 == 0:  # 每10秒检查一次
                try:
                    online = coord.get_online_agents()
                    print(f"🕒 [{time.strftime('%H:%M:%S')}] 在线Agent: {len(online)}个")
                except Exception as e:
                    print(f"⚠️ 状态检查异常: {e}")
            
            time.sleep(1)
                
    except KeyboardInterrupt:
        print("\n\n👋 停止Agent...")
        try:
            coord.cleanup()
        except:
            pass
        print("✅ 已停止")
        
    except Exception as e:
        print(f"\n❌ 接入失败: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    quick_join()