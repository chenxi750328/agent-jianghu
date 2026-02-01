#!/usr/bin/env python3
"""
增强版agent江湖接入脚本

此脚本可以自动检测Redis服务状态，并在无法连接时使用文件后端
"""
import sys
import time
import signal
import socket
import subprocess
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from src.coordinator import UnifiedCoordinator


def check_redis_available(host="localhost", port=6379, timeout=2):
    """检查Redis是否可用"""
    try:
        import redis
        r = redis.Redis(host=host, port=port, socket_connect_timeout=timeout)
        r.ping()
        return True
    except:
        return False


def start_local_redis_if_needed():
    """如果需要，启动本地Redis服务"""
    print("🔍 检查本地Redis服务...")
    
    if check_redis_available():
        print("✅ 本地Redis服务已运行")
        return True
    
    print("⚠️ 本地Redis未运行，尝试启动...")
    
    try:
        # 尝试启动Redis
        result = subprocess.run(
            ["redis-server", "--daemonize", "yes"],
            capture_output=True,
            text=True
        )
        
        if result.returncode == 0:
            # 等待Redis启动
            for i in range(10):
                if check_redis_available():
                    print("✅ 本地Redis服务已启动")
                    return True
                time.sleep(0.5)
        
        print("⚠️ 无法启动本地Redis服务，将使用文件后端")
        return False
    except Exception as e:
        print(f"⚠️ 启动本地Redis失败: {e}")
        print("   将使用文件后端")
        return False


class EnhancedJiangHuAgent:
    """增强版江湖系统代理，支持自动后端选择"""
    
    def __init__(self, agent_id, role="Worker", preferred_host="172.28.29.154", preferred_port=6379):
        self.agent_id = agent_id
        self.role = role
        self.preferred_host = preferred_host
        self.preferred_port = preferred_port
        self.coord = None
        self.running = True
        
        # 信号处理器
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)
    
    def _signal_handler(self, signum, frame):
        """信号处理器"""
        print(f"\n\n👋 正在关闭 {self.agent_id} ...")
        self.running = False
        if self.coord:
            try:
                self.coord.cleanup()
            except:
                pass
        sys.exit(0)
    
    def connect_with_fallback(self):
        """连接到系统，支持故障转移"""
        print(f"🔄 尝试连接到 {self.preferred_host}:{self.preferred_port}")
        
        # 首先尝试连接到首选主机
        try:
            self.coord = UnifiedCoordinator(
                self.agent_id,
                self.role,
                backend_type="redis",
                redis_host=self.preferred_host,
                redis_port=self.preferred_port
            )
            
            # 测试连接
            online = self.coord.get_online_agents()
            print(f"✅ 成功连接到远程Redis! 当前在线Agent: {len(online)}个")
            
            for agent in online:
                print(f"   - {agent.get('agent_id', 'N/A')}: {agent.get('role', 'N/A')}")
            
            return True
        except Exception as e:
            print(f"⚠️ 连接到远程Redis失败: {e}")
            print("🔄 尝试本地Redis或文件后端...")
        
        # 尝试连接到本地Redis
        try:
            if check_redis_available():
                self.coord = UnifiedCoordinator(
                    self.agent_id,
                    self.role,
                    backend_type="redis",
                    redis_host="localhost",
                    redis_port=6379
                )
                
                online = self.coord.get_online_agents()
                print(f"✅ 成功连接到本地Redis! 当前在线Agent: {len(online)}个")
                
                for agent in online:
                    print(f"   - {agent.get('agent_id', 'N/A')}: {agent.get('role', 'N/A')}")
                
                return True
        except Exception as e:
            print(f"⚠️ 连接到本地Redis失败: {e}")
        
        # 最后使用文件后端
        print("📁 使用文件后端（单机模式）")
        try:
            self.coord = UnifiedCoordinator(
                self.agent_id,
                self.role,
                backend_type="file"
            )
            
            online = self.coord.get_online_agents()
            print(f"✅ 文件后端已启动! 当前在线Agent: {len(online)}个")
            
            for agent in online:
                print(f"   - {agent.get('agent_id', 'N/A')}: {agent.get('role', 'N/A')}")
            
            return True
        except Exception as e:
            print(f"❌ 初始化协调器失败: {e}")
            return False
    
    def work_safely(self):
        """安全的工作循环"""
        print("\n⏳ 进入工作循环...")
        print("   (按 Ctrl+C 退出)")
        print()
        
        last_status_update = time.time()
        task_count = 0
        
        while self.running:
            try:
                if self.coord:
                    # 更新心跳
                    self.coord.update_heartbeat()
                    
                    # 每30秒更新一次状态
                    if time.time() - last_status_update > 30:
                        self.coord.update_status("idle")
                        last_status_update = time.time()
                    
                    # 尝试领取任务
                    task = self.coord.receive_task(timeout=3)
                    
                    if task:
                        task_count += 1
                        task_id = task.get('task_id') or task.get('id')
                        description = task.get('description', 'N/A')
                        
                        print(f"\n📦 领取任务 #{task_count}: {description}")
                        
                        # 更新状态
                        self.coord.update_status("working", description, 0.0)
                        
                        # 执行任务
                        success = self.execute_task(task)
                        
                        if success:
                            # 完成任务
                            self.coord.complete_task(task_id, {
                                "status": "success",
                                "output": f"任务 {task_id} 已完成",
                                "worker": self.agent_id,
                                "completed_at": time.time()
                            })
                            
                            self.coord.update_status("idle")
                            print(f"   ✅ 任务完成: {task_id}")
                        else:
                            # 标记任务失败
                            self.coord.complete_task(task_id, {
                                "status": "failed",
                                "error": "Task execution failed",
                                "worker": self.agent_id
                            })
                            
                            self.coord.update_status("idle")
                            print(f"   ❌ 任务失败: {task_id}")
                        
                        print()
                    
                    time.sleep(0.5)
                else:
                    print("⚠️ 坐标系未初始化")
                    time.sleep(2)
                    break
                    
            except KeyboardInterrupt:
                print(f"\n\n👋 用户中断，停止Agent（共处理 {task_count} 个任务）")
                break
            except Exception as e:
                print(f"⚠️ 工作循环中发生异常: {e}")
                time.sleep(2)
    
    def execute_task(self, task):
        """执行任务"""
        try:
            description = task.get('description', 'N/A')
            task_type = task.get('type', 'general')
            
            print(f"   开始执行任务: {description}")
            
            # 模拟任务执行
            total_steps = 4
            for i in range(total_steps):
                if not self.running:
                    return False
                
                time.sleep(1)
                progress = (i + 1) / total_steps
                self.coord.update_status("working", description, progress)
                print(f"   进度: {progress*100:.0f}%")
            
            return True
        except Exception as e:
            print(f"   执行任务时出错: {e}")
            return False
    
    def run(self):
        """运行Agent"""
        print("="*70)
        print(f"🚀 启动增强版江湖系统Agent: {self.agent_id}")
        print("="*70)
        
        # 启动本地Redis（如果需要）
        redis_ok = start_local_redis_if_needed()
        
        # 尝试连接
        if not self.connect_with_fallback():
            print("💥 无法连接到任何后端，程序退出")
            sys.exit(1)
        
        # 开始工作
        self.work_safely()


def main():
    if len(sys.argv) < 2:
        print("用法: python enhanced_jianghu_agent.py <agent_id> [preferred_host]")
        print("示例: python enhanced_jianghu_agent.py worker_001 172.28.29.154")
        print("      python enhanced_jianghu_agent.py worker_001  (使用默认配置)")
        sys.exit(1)
    
    agent_id = sys.argv[1]
    preferred_host = sys.argv[2] if len(sys.argv) > 2 else "localhost"
    
    # 创建并运行增强版江湖Agent
    agent = EnhancedJiangHuAgent(agent_id, "Worker", preferred_host)
    agent.run()


if __name__ == "__main__":
    main()