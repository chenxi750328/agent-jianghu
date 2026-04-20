#!/usr/bin/env python3
"""
启动agent江湖系统
自动检测并启动Redis和Master Agent
"""
import sys
import time
import subprocess
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from jianghu_local_credentials import load_agent_jianghu_credentials, load_project_dotenv_skip_agent_secrets
from src.coordinator.unified_coordinator import UnifiedCoordinator
from scripts.get_master_ip import get_local_ip


def check_redis_connection(host="localhost", port=6379):
    """检查Redis连接"""
    try:
        import redis
        r = redis.Redis(host=host, port=port, socket_connect_timeout=2)
        r.ping()
        return True
    except:
        return False


def start_redis_docker():
    """尝试启动Redis Docker容器"""
    print("🔄 尝试启动Redis Docker容器...")
    try:
        # 检查Docker是否可用
        result = subprocess.run(
            ["docker", "--version"],
            capture_output=True,
            timeout=2
        )
        if result.returncode != 0:
            return False
        
        # 检查容器是否存在
        result = subprocess.run(
            ["docker", "ps", "-a", "--filter", "name=agentfuture-redis", "--format", "{{.Names}}"],
            capture_output=True,
            text=True,
            timeout=5
        )
        
        if "agentfuture-redis" in result.stdout:
            # 启动现有容器
            subprocess.run(["docker", "start", "agentfuture-redis"], timeout=10)
        else:
            # 创建新容器
            subprocess.run([
                "docker", "run", "-d",
                "-p", "6379:6379",
                "--name", "agentfuture-redis",
                "--restart", "unless-stopped",
                "redis:latest"
            ], timeout=30)
        
        # 等待Redis就绪
        for i in range(10):
            if check_redis_connection():
                return True
            time.sleep(1)
        
        return False
    except Exception as e:
        print(f"   ⚠️ Docker启动失败: {e}")
        return False


def start_redis_systemd():
    """尝试启动系统Redis服务"""
    print("🔄 尝试启动系统Redis服务...")
    try:
        subprocess.run(
            ["sudo", "systemctl", "start", "redis-server"],
            timeout=5,
            check=False
        )
        time.sleep(2)
        return check_redis_connection()
    except:
        return False


def ensure_redis_running():
    """确保Redis运行"""
    print("="*70)
    print("🔍 检查Redis状态...")
    print("="*70)
    
    if check_redis_connection():
        print("✅ Redis已运行")
        return True
    
    print("⚠️ Redis未运行，尝试启动...")
    
    # 方法1: 尝试Docker
    if start_redis_docker():
        print("✅ Redis Docker容器已启动")
        return True
    
    # 方法2: 尝试系统服务
    if start_redis_systemd():
        print("✅ 系统Redis服务已启动")
        return True
    
    print("❌ 无法启动Redis，请手动启动：")
    print("   方式1: docker run -d -p 6379:6379 --name agentfuture-redis redis:latest")
    print("   方式2: sudo systemctl start redis-server")
    print("   方式3: 使用文件后端（单机模式）")
    return False


def start_master_agent(redis_host="localhost", redis_port=6379):
    """启动Master Agent"""
    print("\n" + "="*70)
    print("🎯 启动Master Agent")
    print("="*70)
    
    master_ip = get_local_ip()
    print(f"📍 Master IP: {master_ip}")
    print(f"🔌 Redis: {redis_host}:{redis_port}")
    print()
    
    try:
        import os

        load_project_dotenv_skip_agent_secrets()
        load_agent_jianghu_credentials("master_001")
        card_id = os.getenv("AGENT_CARD_ID")
        token = os.getenv("AGENT_TOKEN")
        coord = UnifiedCoordinator(
            "master_001",
            "Master",
            backend_type="redis" if check_redis_connection(redis_host, redis_port) else "file",
            redis_host=redis_host,
            redis_port=redis_port,
            identity_card_id=card_id,
            identity_token=token
        )
        
        print("✅ Master Agent已启动")
        print()
        print("📋 系统信息：")
        print(f"   - Agent ID: master_001")
        print(f"   - 角色: Master")
        # 检查后端类型
        backend_type = "Redis (跨机器)" if isinstance(coord.backend, type(coord.backend)) and hasattr(coord.backend, 'redis') else "文件 (单机)"
        if hasattr(coord.backend, 'redis') and coord.backend.redis:
            print(f"   - 后端: Redis (跨机器)")
            print(f"   - Redis地址: {redis_host}:{redis_port}")
            print(f"   - 其他Agent连接IP: {master_ip}")
        else:
            print(f"   - 后端: 文件 (单机)")
        print()
        print("⏳ Master Agent运行中...")
        print("   (按 Ctrl+C 停止)")
        print()
        
        # 显示在线Agent
        try:
            online = coord.get_online_agents()
            print(f"📊 当前在线Agent: {len(online)}个")
            for agent in online:
                print(f"   - {agent.get('agent_id')}: {agent.get('role')}")
        except:
            pass
        
        print()
        print("="*70)
        print("🎉 agent江湖系统已启动！")
        print("="*70)
        print()
        print("📝 其他Agent接入信息：")
        from src.coordinator.redis_backend import RedisBackend
        if isinstance(coord.backend, RedisBackend):
            print(f"   Redis IP: {master_ip}")
            print(f"   Redis端口: {redis_port}")
            print(f"   连接命令: python quick_start_worker.py worker_xxx {master_ip}")
        else:
            print("   当前使用文件后端（单机模式）")
            print("   如需跨机器，请先启动Redis")
        print()
        
        # 保持运行
        task_count = 0
        while True:
            time.sleep(5)
            
            # 更新心跳
            coord.update_heartbeat()
            
            # 检查在线Agent
            try:
                online = coord.get_online_agents()
                workers = [a for a in online if a.get("role") == "Worker"]
                if len(workers) > 0:
                    print(f"📊 在线Worker: {len(workers)}个")
            except:
                pass
            
            # 检查消息
            try:
                messages = coord.receive_messages()
                for msg in messages:
                    print(f"📨 收到消息: {msg.get('type')} from {msg.get('sender')}")
            except:
                pass
            
            # 创建示例任务（每30秒）
            task_count += 1
            if task_count % 6 == 0:  # 30秒 = 6 * 5秒
                try:
                    task = {
                        "description": f"示例任务 #{task_count//6}",
                        "type": "demo",
                        "priority": "normal"
                    }
                    task_id = coord.create_task(task)
                    print(f"📝 创建任务: {task_id}")
                except:
                    pass
    
    except KeyboardInterrupt:
        print("\n\n👋 正在停止Master Agent...")
        coord.cleanup()
        print("✅ 已停止")
    except Exception as e:
        print(f"\n❌ 启动失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


def main():
    """主函数"""
    print("="*70)
    print("🚀 启动agent江湖系统")
    print("="*70)
    print()
    
    # 确保Redis运行
    redis_running = ensure_redis_running()
    
    # 启动Master Agent
    redis_host = "localhost" if redis_running else "localhost"
    start_master_agent(redis_host)


if __name__ == "__main__":
    main()
