#!/usr/bin/env python3
"""
快速启动Worker Agent - 接入agent江湖

须先通过 AI 能力测试并获取江湖身份牌与接入令牌，否则不允许接入。

使用方法:
    python quick_start_worker.py <agent_id> [redis_host]
    # 身份认证通过环境变量: AGENT_CARD_ID, AGENT_TOKEN

示例:
    AGENT_CARD_ID=ID_xxx AGENT_TOKEN=xxx python quick_start_worker.py worker_001 172.28.29.154
    python quick_start_worker.py worker_001 172.28.29.154  # 若已设置环境变量
"""
import sys
import time
import os
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from jianghu_local_credentials import load_agent_jianghu_credentials, load_project_dotenv_skip_agent_secrets
from src.coordinator import UnifiedCoordinator


def main():
    if len(sys.argv) < 2:
        print("用法: python quick_start_worker.py <agent_id> [redis_host]")
        print("身份认证: 设置环境变量 AGENT_CARD_ID 和 AGENT_TOKEN（发证时一次性给出）")
        print("示例: AGENT_CARD_ID=ID_xxx AGENT_TOKEN=xxx python quick_start_worker.py worker_001 172.28.29.154")
        sys.exit(1)
    
    agent_id = sys.argv[1]
    load_project_dotenv_skip_agent_secrets()
    load_agent_jianghu_credentials(agent_id)
    redis_host = sys.argv[2] if len(sys.argv) > 2 else os.getenv("REDIS_HOST", "172.28.29.154")
    card_id = os.getenv("AGENT_CARD_ID")
    token = os.getenv("AGENT_TOKEN")
    
    print("="*70)
    print(f"🚀 启动Worker Agent: {agent_id}")
    print("="*70)
    print(f"Redis服务器: {redis_host}:6379")
    if card_id:
        print(f"身份牌: {card_id[:20]}...")
    else:
        print("身份认证: 使用环境变量 AGENT_CARD_ID / AGENT_TOKEN")
    print()
    
    try:
        # 创建Agent（认证由 UnifiedCoordinator 校验）
        coord = UnifiedCoordinator(
            agent_id,
            "Worker",
            backend_type="redis",
            redis_host=redis_host,
            redis_port=6379,
            identity_card_id=card_id,
            identity_token=token
        )
        
        print("✅ Agent已成功接入agent江湖")
        print()
        
        # 显示在线Agent
        online = coord.get_online_agents()
        print(f"📊 当前在线Agent: {len(online)}个")
        for agent in online:
            print(f"   - {agent.get('agent_id')}: {agent.get('role')}")
        print()
        
        print("⏳ 等待任务...")
        print("   (按 Ctrl+C 退出)")
        print()
        
        task_count = 0
        
        # 工作循环
        while True:
            # 更新心跳
            coord.update_heartbeat()
            
            # 尝试领取任务
            task = coord.receive_task(timeout=5)
            
            if task:
                task_count += 1
                task_id = task.get('task_id') or task.get('id')
                description = task.get('description', 'N/A')
                
                print(f"\n📦 领取任务 #{task_count}: {description}")
                
                # 更新状态
                coord.update_status("working", description, 0.0)
                
                # 模拟工作
                for progress in [0.25, 0.5, 0.75, 1.0]:
                    time.sleep(1)
                    coord.update_status("working", description, progress)
                    print(f"   进度: {progress*100:.0f}%")
                
                # 完成任务
                coord.complete_task(task_id, {
                    "status": "success",
                    "output": f"任务 {task_id} 已完成",
                    "worker": agent_id
                })
                
                coord.update_status("idle")
                print(f"   ✅ 任务完成: {task_id}")
                print()
            
            time.sleep(1)
    
    except KeyboardInterrupt:
        print(f"\n\n👋 Agent停止（共处理 {task_count} 个任务）")
        coord.cleanup()
    except Exception as e:
        print(f"\n❌ 错误: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
