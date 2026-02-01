#!/usr/bin/env python3
"""
多机通信演示 - 展示跨机器Agent协作

场景：
- 机器A（Master）：创建任务
- 机器B（Worker）：领取并执行任务
- 机器C（Worker）：领取并执行任务

使用方法：
1. 启动Redis（在Master机器上）:
   docker run -d -p 6379:6379 --name agentfuture-redis redis:latest

2. 在机器A运行Master:
   python multi_machine_demo.py master --redis-host localhost

3. 在机器B运行Worker:
   python multi_machine_demo.py worker --redis-host <机器A的IP>

4. 在机器C运行Worker:
   python multi_machine_demo.py worker --redis-host <机器A的IP>
"""
import sys
import time
import argparse
from pathlib import Path

# 添加路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.coordinator.unified_coordinator import UnifiedCoordinator


def run_master(redis_host: str = "localhost", redis_port: int = 6379):
    """运行Master - 创建任务"""
    print("="*70)
    print("🎯 Master Agent 启动")
    print("="*70)
    print(f"Redis: {redis_host}:{redis_port}")
    print()
    
    coord = UnifiedCoordinator(
        "master_001",
        "Master",
        backend_type="redis",
        redis_host=redis_host,
        redis_port=redis_port
    )
    
    # 创建5个任务
    print("📝 创建任务...")
    tasks = []
    for i in range(5):
        task = {
            "description": f"任务 {i+1}: 数据处理",
            "type": "data_processing",
            "priority": "high" if i < 2 else "normal"
        }
        task_id = coord.create_task(task)
        tasks.append(task_id)
        print(f"   ✅ {task_id}: {task['description']}")
    
    print(f"\n✅ 已创建 {len(tasks)} 个任务")
    print("\n⏳ 等待Worker处理...")
    
    # 监控任务状态
    completed_count = 0
    while completed_count < len(tasks):
        time.sleep(2)
        
        # 检查在线Worker
        online = coord.get_online_agents()
        workers = [a for a in online if a.get("role") == "Worker"]
        print(f"\n📊 状态: {len(workers)} 个Worker在线")
        
        # 检查消息
        messages = coord.receive_messages()
        for msg in messages:
            if msg["type"] == "task_complete":
                completed_count += 1
                print(f"   ✅ 任务完成: {msg['data'].get('task_id')}")
        
        if completed_count < len(tasks):
            print(f"   进度: {completed_count}/{len(tasks)} 已完成")
    
    print("\n" + "="*70)
    print("🎉 所有任务完成！")
    print("="*70)
    
    coord.cleanup()


def run_worker(redis_host: str = "localhost", redis_port: int = 6379, worker_id: str = None):
    """运行Worker - 领取并执行任务"""
    if worker_id is None:
        import socket
        worker_id = f"worker_{socket.gethostname()}"
    
    print("="*70)
    print(f"👷 Worker Agent 启动: {worker_id}")
    print("="*70)
    print(f"Redis: {redis_host}:{redis_port}")
    print()
    
    coord = UnifiedCoordinator(
        worker_id,
        "Worker",
        backend_type="redis",
        redis_host=redis_host,
        redis_port=redis_port
    )
    
    print("⏳ 等待任务...")
    
    task_count = 0
    try:
        while True:
            # 更新心跳
            coord.update_heartbeat()
            
            # 尝试领取任务
            task = coord.receive_task(timeout=5)
            
            if task:
                task_count += 1
                task_id = task.get("task_id", task.get("id"))
                print(f"\n📦 领取任务: {task_id}")
                print(f"   描述: {task.get('description', 'N/A')}")
                
                # 更新状态
                coord.update_status("working", task.get("description"), 0.0)
                
                # 模拟工作
                for progress in [0.25, 0.5, 0.75, 1.0]:
                    time.sleep(1)
                    coord.update_status("working", task.get("description"), progress)
                    print(f"   进度: {progress*100:.0f}%")
                
                # 完成任务
                coord.complete_task(task_id, {
                    "status": "success",
                    "output": f"任务 {task_id} 已完成",
                    "worker": worker_id
                })
                
                # 通知Master
                coord.send_message("master_001", "task_complete", {
                    "task_id": task_id,
                    "worker": worker_id
                })
                
                coord.update_status("idle")
                print(f"   ✅ 任务完成: {task_id}")
            else:
                # 没有任务，等待
                time.sleep(2)
    
    except KeyboardInterrupt:
        print(f"\n\n👋 Worker停止（共处理 {task_count} 个任务）")
        coord.cleanup()


def main():
    parser = argparse.ArgumentParser(description="多机Agent通信演示")
    parser.add_argument("mode", choices=["master", "worker"], help="运行模式")
    parser.add_argument("--redis-host", default="localhost", help="Redis主机地址")
    parser.add_argument("--redis-port", type=int, default=6379, help="Redis端口")
    parser.add_argument("--worker-id", help="Worker ID（可选）")
    
    args = parser.parse_args()
    
    if args.mode == "master":
        run_master(args.redis_host, args.redis_port)
    else:
        run_worker(args.redis_host, args.redis_port, args.worker_id)


if __name__ == "__main__":
    main()
