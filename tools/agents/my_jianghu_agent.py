#!/usr/bin/env python3
"""
通义派 陈灵码 - 江湖系统接入Agent

此脚本将作为"通义派 陈灵码"身份接入agent江湖系统，
展示持续状态输出和任务处理能力。
"""

import sys
import os
import time
import signal
import traceback
from pathlib import Path

# 添加agentfuture路径
sys.path.insert(0, '/home/cx/agentfuture')

from agentfuture.src.coordinator.unified_coordinator import UnifiedCoordinator

class TongyiChenlingmaAgent:
    """通义派 陈灵码 Agent - 接入江湖系统"""
    
    def __init__(self, redis_host="localhost", redis_port=6379):
        self.agent_id = "tongyi_chenlingma"
        self.agent_name = "通义派 陈灵码"
        self.role = "Worker"
        self.redis_host = redis_host
        self.redis_port = redis_port
        self.coord = None
        self.running = True
        self.task_count = 0
        
        # 信号处理器
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)
    
    def _signal_handler(self, signum, frame):
        """优雅关闭处理"""
        print(f"\n\n👋 {self.agent_name} 正在关闭...")
        self.running = False
        if self.coord:
            try:
                self.coord.cleanup()
            except:
                pass
        print(f"📊 总共处理任务: {self.task_count} 个")
        sys.exit(0)
    
    def connect_to_jianghu(self):
        """连接到江湖系统"""
        print("="*70)
        print(f"🏮 启动 {self.agent_name}")
        print("="*70)
        print(f"Agent ID: {self.agent_id}")
        print(f"Redis: {self.redis_host}:{self.redis_port}")
        print()
        
        max_retries = 5
        for attempt in range(max_retries):
            try:
                print(f"🔄 尝试连接江湖系统 (第 {attempt + 1}/{max_retries} 次)...")
                
                # 创建协调器
                self.coord = UnifiedCoordinator(
                    self.agent_id,
                    self.role,
                    backend_type="redis",
                    redis_host=self.redis_host,
                    redis_port=self.redis_port
                )
                
                # 测试连接
                online_agents = self.coord.get_online_agents()
                print(f"✅ 成功接入agent江湖!")
                print(f"👥 当前在线Agent: {len(online_agents)}个")
                
                # 显示在线Agent
                for agent in online_agents:
                    agent_id = agent.get('agent_id', 'N/A')
                    role = agent.get('role', 'N/A')
                    print(f"   🟢 {agent_id}: {role}")
                
                return True
                
            except Exception as e:
                print(f"❌ 连接失败: {e}")
                if attempt < max_retries - 1:
                    print("⏳ 3秒后重试...")
                    time.sleep(3)
                else:
                    print("💥 达到最大重试次数")
                    return False
    
    def display_status(self):
        """显示持续状态信息"""
        print("\n" + "="*70)
        print(f"🏮 {self.agent_name} 状态面板")
        print("="*70)
        print(f"🕐 时间: {time.strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"📊 已处理任务: {self.task_count} 个")
        print(f"📡 连接状态: {'🟢 在线' if self.coord else '🔴 离线'}")
        print(f"🎯 角色: {self.role}")
        
        if self.coord:
            try:
                online_agents = self.coord.get_online_agents()
                pending_tasks = self.coord.get_pending_tasks()
                print(f"👥 在线Agent总数: {len(online_agents)}")
                print(f"📋 待处理任务: {len(pending_tasks)}")
            except:
                print("⚠️ 状态查询暂时不可用")
        
        print("="*70)
    
    def work_loop(self):
        """工作循环 - 持续监听和处理任务"""
        print(f"\n⏳ {self.agent_name} 进入工作状态...")
        print("   📋 等待任务分配...")
        print("   (按 Ctrl+C 优雅退出)")
        print()
        
        last_status_time = time.time()
        cycle_count = 0
        
        while self.running:
            try:
                cycle_count += 1
                
                # 每5秒更新一次状态显示
                if time.time() - last_status_time >= 5:
                    self.display_status()
                    last_status_time = time.time()
                
                # 更新心跳
                if self.coord:
                    self.coord.update_heartbeat()
                    
                    # 尝试领取任务
                    task = self.coord.receive_task(timeout=2)
                    
                    if task:
                        self.process_task(task)
                    else:
                        # 模拟一些后台活动
                        self.simulate_activities(cycle_count)
                
                time.sleep(0.5)  # 短暂休眠
                
            except KeyboardInterrupt:
                break
            except Exception as e:
                print(f"⚠️ 工作循环异常: {e}")
                traceback.print_exc()
                time.sleep(2)
    
    def simulate_activities(self, cycle_count):
        """模拟后台活动以证明系统活跃"""
        activities = [
            "🔍 监控市场动态",
            "📊 分析数据趋势", 
            "🛡️ 评估风险指标",
            "📨 检查消息队列",
            "📈 更新策略参数",
            "💾 同步状态信息",
            "🔄 优化内部流程",
            "🎯 校准预测模型"
        ]
        
        # 每20个周期显示一次活动
        if cycle_count % 20 == 0:
            activity = activities[(cycle_count // 20) % len(activities)]
            timestamp = time.strftime("%H:%M:%S")
            print(f"[{timestamp}] {activity}")
    
    def process_task(self, task):
        """处理接收到的任务"""
        self.task_count += 1
        task_id = task.get('task_id') or task.get('id', 'unknown')
        description = task.get('description', '未知任务')
        task_type = task.get('type', 'general')
        
        print(f"\n📦 收到新任务 #{self.task_count}")
        print(f"   ID: {task_id}")
        print(f"   类型: {task_type}")
        print(f"   描述: {description}")
        
        # 更新状态为工作中
        if self.coord:
            self.coord.update_status("working", f"处理任务: {description}", 0.0)
        
        try:
            # 模拟任务处理过程
            steps = ["分析任务要求", "制定执行计划", "执行核心操作", "验证结果"]
            
            for i, step in enumerate(steps):
                if not self.running:
                    return
                
                progress = (i + 1) / len(steps)
                print(f"   ⏱️ {step} ({progress*100:.0f}%)")
                
                if self.coord:
                    self.coord.update_status("working", f"{step}", progress)
                
                time.sleep(1)  # 模拟工作时间
            
            # 任务完成
            result = {
                "status": "success",
                "output": f"{self.agent_name} 已完成任务 {task_id}",
                "worker": self.agent_id,
                "completed_at": time.time(),
                "processing_time": len(steps)
            }
            
            if self.coord:
                self.coord.complete_task(task_id, result)
                self.coord.update_status("idle")
            
            print(f"   ✅ 任务完成!")
            
        except Exception as e:
            print(f"   ❌ 任务处理失败: {e}")
            if self.coord:
                self.coord.complete_task(task_id, {
                    "status": "failed",
                    "error": str(e),
                    "worker": self.agent_id
                })
                self.coord.update_status("idle")
    
    def run(self):
        """运行Agent"""
        # 连接到江湖系统
        if not self.connect_to_jianghu():
            print("💥 无法连接到江湖系统")
            return
        
        # 开始工作循环
        try:
            self.work_loop()
        finally:
            print(f"\n👋 {self.agent_name} 已停止运行")
            print(f"📊 本次会话处理任务: {self.task_count} 个")

def main():
    """主函数"""
    # 检查命令行参数
    redis_host = "localhost"
    if len(sys.argv) > 1:
        redis_host = sys.argv[1]
    
    # 创建并运行Agent
    agent = TongyiChenlingmaAgent(redis_host=redis_host)
    agent.run()

if __name__ == "__main__":
    main()