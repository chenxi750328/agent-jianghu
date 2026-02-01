#!/usr/bin/env python3
"""
接入agent江湖系统 - 解决异常问题并稳定运行

此脚本提供了更健壮的错误处理和重连机制，解决了常见的异常问题。

身份认证（当前策略：不通过测试与密码认证不允许接入）：
  - 须先完成 AI 能力测试并获取江湖身份牌与接入令牌
  - 启动时设置环境变量: AGENT_CARD_ID=<card_id>  AGENT_TOKEN=<access_token>
  - 或使用一键认证: python scripts/auth_master_once.py 后按输出的启动命令执行
"""
import sys
import os
import time
import signal
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from src.coordinator import UnifiedCoordinator


class JiangHuAgent:
    """封装后的江湖系统代理，具有更好的异常处理。
    不瞎接任务：只执行「允许的任务类型」；未授权类型会拒绝并上报，等用户授权。
    允许类型通过环境变量 ALLOWED_TASK_TYPES 配置，逗号分隔，如: demo,analysis。
    未配置或为空则任何任务都不接（只领了再立即拒绝并说明需授权）。
    """
    
    def __init__(self, agent_id, role="Worker", redis_host="172.28.29.154", redis_port=6379):
        self.agent_id = agent_id
        self.role = role
        self.redis_host = redis_host
        self.redis_port = redis_port
        self.coord = None
        self.running = True
        # 只接授权过的任务类型；默认空=不接任何任务，等用户配置
        _allowed = os.getenv("ALLOWED_TASK_TYPES", "").strip()
        self.allowed_task_types = [t.strip() for t in _allowed.split(",") if t.strip()]
        
        # 信号处理器，优雅地关闭
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)
    
    def _signal_handler(self, signum, frame):
        """信号处理器，用于优雅地关闭"""
        print(f"\n\n👋 正在关闭 {self.agent_id} ...")
        self.running = False
        if self.coord:
            try:
                self.coord.cleanup()
            except:
                pass
        sys.exit(0)
    
    def connect_with_retry(self, max_retries=10):
        """带重试的连接方法"""
        retry_count = 0
        while retry_count < max_retries and self.running:
            try:
                print(f"🔄 尝试连接江湖系统 (尝试 {retry_count + 1}/{max_retries})...")
                
                # 创建协调器（身份认证从环境变量 AGENT_CARD_ID / AGENT_TOKEN 读取）
                card_id = os.getenv("AGENT_CARD_ID")
                token = os.getenv("AGENT_TOKEN")
                self.coord = UnifiedCoordinator(
                    self.agent_id,
                    self.role,
                    backend_type="redis",
                    redis_host=self.redis_host,
                    redis_port=self.redis_port,
                    identity_card_id=card_id,
                    identity_token=token
                )
                
                # 测试连接
                online = self.coord.get_online_agents()
                print(f"✅ 成功接入agent江湖! 当前在线Agent: {len(online)}个")
                
                # 显示在线Agent
                for agent in online:
                    print(f"   - {agent.get('agent_id', 'N/A')}: {agent.get('role', 'N/A')}")
                
                return True
                
            except Exception as e:
                retry_count += 1
                print(f"❌ 连接失败: {e}")
                if retry_count < max_retries:
                    print(f"⏳ {5}秒后重试...")
                    time.sleep(5)
                else:
                    print("💥 达到最大重试次数，连接失败")
                    return False
    
    def _task_authorized(self, task):
        """是否在授权列表中，只接授权类型的任务；有疑问的不接，等用户授权。"""
        task_type = (task.get("type") or "general").strip()
        if not self.allowed_task_types:
            return False
        return task_type in self.allowed_task_types

    def work_safely(self):
        """安全的工作循环，包含异常处理。只执行授权类型的任务。"""
        print("\n⏳ 进入工作循环...")
        if self.allowed_task_types:
            print(f"   当前允许的任务类型（ALLOWED_TASK_TYPES）: {self.allowed_task_types}")
        else:
            print("   当前未配置允许类型 → 所有任务都会「拒绝并上报」，等您授权后再设 ALLOWED_TASK_TYPES")
        print("   (按 Ctrl+C 退出)")
        print()
        
        last_status_update = time.time()
        task_count = 0
        
        while self.running:
            try:
                # 更新心跳
                if self.coord:
                    self.coord.update_heartbeat()
                    
                    # 每30秒更新一次状态
                    if time.time() - last_status_update > 30:
                        self.coord.update_status("idle")
                        last_status_update = time.time()
                    
                    # 尝试领取任务
                    task = self.coord.receive_task(timeout=3)  # 减少等待时间
                    
                    if task:
                        task_count += 1
                        task_id = task.get('task_id') or task.get('id')
                        description = task.get('description', 'N/A')
                        task_type = task.get('type') or "general"
                        
                        # 只接授权类型的任务；有疑问的不接，等用户授权
                        if not self._task_authorized(task):
                            print(f"\n⚠️ 收到任务但未在授权列表: type={task_type!r}, desc={description!r}")
                            print("   → 已拒绝执行，需您授权。请确认后设置 ALLOWED_TASK_TYPES 再重启 Worker。")
                            self.coord.complete_task(task_id, {
                                "status": "rejected_need_authorization",
                                "reason": "Worker 仅执行授权类型任务，当前类型未授权",
                                "task_type": task_type,
                                "worker": self.agent_id,
                            })
                            self.coord.update_status("idle")
                            print()
                            time.sleep(0.5)
                            continue
                        
                        print(f"\n📦 领取任务 #{task_count}: {description} [type={task_type}]")
                        
                        # 更新状态
                        self.coord.update_status("working", description, 0.0)
                        
                        # 执行任务（这里可以根据需要实现具体的任务处理逻辑）
                        success = self.execute_task(task)
                        
                        if success:
                            # 完成任务（交子奖励由任务发布方/Master 发放，Worker 无权自己从社区账户转入）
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
                    
                    time.sleep(0.5)  # 短暂休眠，减少CPU占用
                else:
                    print("⚠️ 坐标系未初始化，正在尝试重连...")
                    time.sleep(2)
                    self.connect_with_retry()
                    
            except KeyboardInterrupt:
                print(f"\n\n👋 用户中断，停止Agent（共处理 {task_count} 个任务）")
                break
            except ConnectionResetError as e:
                print(f"⚠️ 连接被重置: {e}")
                print("🔄 正在尝试重新连接...")
                self.connect_with_retry()
            except Exception as e:
                print(f"⚠️ 工作循环中发生异常: {e}")
                traceback.print_exc()
                print("🔄 正在尝试重新连接...")
                time.sleep(2)
                self.connect_with_retry()
    
    def execute_task(self, task):
        """执行任务的方法 - 这里可以根据具体需求定制"""
        try:
            # 获取任务描述
            description = task.get('description', 'N/A')
            task_type = task.get('type', 'general')
            
            print(f"   开始执行任务: {description}")
            
            # 模拟任务执行
            total_steps = 4
            for i in range(total_steps):
                if not self.running:
                    return False
                
                time.sleep(1)  # 模拟工作
                progress = (i + 1) / total_steps
                self.coord.update_status("working", description, progress)
                print(f"   进度: {progress*100:.0f}%")
            
            return True
        except Exception as e:
            print(f"   执行任务时出错: {e}")
            traceback.print_exc()
            return False
    
    def run(self):
        """运行Agent"""
        print("="*70)
        print(f"🚀 启动江湖系统Agent: {self.agent_id}")
        print("="*70)
        print(f"Redis服务器: {self.redis_host}:{self.redis_port}")
        print()
        
        # 尝试连接
        if not self.connect_with_retry():
            print("💥 无法连接到江湖系统，程序退出")
            sys.exit(1)
        
        # 开始工作
        self.work_safely()


def main():
    if len(sys.argv) < 2:
        print("用法: python connect_to_jianghu.py <agent_id> [redis_host]")
        print("示例: python connect_to_jianghu.py worker_001 172.28.29.154")
        print("身份认证: 设置环境变量 AGENT_CARD_ID 和 AGENT_TOKEN（发证时一次性给出）")
        print("任务授权: 设置 ALLOWED_TASK_TYPES=类型1,类型2 才接对应类型任务，未设置则不接任何任务")
        print("示例: AGENT_CARD_ID=ID_xxx AGENT_TOKEN=xxx ALLOWED_TASK_TYPES=demo python connect_to_jianghu.py worker_001 172.28.29.154")
        sys.exit(1)
    
    agent_id = sys.argv[1]
    redis_host = sys.argv[2] if len(sys.argv) > 2 else os.getenv("REDIS_HOST", "172.28.29.154")
    
    # 创建并运行江湖Agent
    agent = JiangHuAgent(agent_id, "Worker", redis_host)
    agent.run()


if __name__ == "__main__":
    main()