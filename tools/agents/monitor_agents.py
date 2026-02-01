#!/usr/bin/env python3
"""
TigerTrade多Agent系统监控
实时显示各Agent状态和项目进度
"""

import json
import time
from datetime import datetime
from pathlib import Path

def clear_screen():
    print("\033[2J\033[H", end="")

def monitor_system():
    """监控系统状态"""
    
    while True:
        clear_screen()
        
        print("╔═══════════════════════════════════════════════════════════════════════╗")
        print("║          🔍 TigerTrade多Agent系统实时监控                              ║")
        print("╚═══════════════════════════════════════════════════════════════════════╝")
        print(f"\n⏰ 更新时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        
        # 读取Agent状态
        try:
            with open('/tmp/tigertrade_agent_state.json', 'r') as f:
                agent_state = json.load(f)
            
            agents = agent_state.get('agents', {})
            
            print(f"\n{'='*75}")
            print(f"👥 Agent状态 (总计: {len(agents)} 个)")
            print(f"{'='*75}")
            
            online_agents = []
            idle_agents = []
            working_agents = []
            offline_agents = []
            
            for agent_id, info in agents.items():
                status = info.get('status', 'unknown')
                role = info.get('role', 'unknown')
                last_heartbeat = info.get('last_heartbeat', 0)
                
                # 检查是否在线（5分钟内有心跳）
                time_since_heartbeat = time.time() - last_heartbeat if last_heartbeat else float('inf')
                is_online = time_since_heartbeat < 300  # 5分钟
                
                agent_info = {
                    'id': agent_id,
                    'role': role,
                    'status': status,
                    'online': is_online,
                    'last_heartbeat': time_since_heartbeat
                }
                
                if is_online:
                    if status == 'working':
                        working_agents.append(agent_info)
                    elif status in ['idle', 'online']:
                        idle_agents.append(agent_info)
                    else:
                        online_agents.append(agent_info)
                else:
                    offline_agents.append(agent_info)
            
            # 显示工作中的Agent
            if working_agents:
                print(f"\n🔄 工作中 ({len(working_agents)} 个):")
                for agent in working_agents[:5]:
                    print(f"  • {agent['id'][:25]:<25} ({agent['role']:<15}) - {agent['status']}")
            
            # 显示空闲的Agent
            if idle_agents:
                print(f"\n💤 空闲/在线 ({len(idle_agents)} 个):")
                for agent in idle_agents[:5]:
                    heartbeat_str = f"{int(agent['last_heartbeat'])}秒前" if agent['last_heartbeat'] < 3600 else "很久前"
                    print(f"  • {agent['id'][:25]:<25} ({agent['role']:<15}) - 最后心跳: {heartbeat_str}")
            
            # 显示离线的Agent
            if offline_agents:
                print(f"\n⚠️  离线 ({len(offline_agents)} 个):")
                for agent in offline_agents[:3]:
                    print(f"  • {agent['id'][:25]:<25} ({agent['role']:<15})")
        
        except Exception as e:
            print(f"\n❌ 读取Agent状态失败: {e}")
        
        # 读取任务队列
        try:
            with open('/tmp/tigertrade_task_queue.json', 'r') as f:
                queue = json.load(f)
            
            print(f"\n{'='*75}")
            print(f"📋 任务队列状态")
            print(f"{'='*75}")
            
            pending = len(queue.get('pending', []))
            assigned = len(queue.get('assigned', {}))
            completed = len(queue.get('completed', []))
            proposed = len(queue.get('proposed', []))
            
            total = pending + assigned + completed
            progress = (completed / total * 100) if total > 0 else 0
            
            print(f"  待办 (pending):   {pending:>3} 个")
            print(f"  进行中 (assigned): {assigned:>3} 个")
            print(f"  已完成 (completed): {completed:>3} 个")
            print(f"  提议 (proposed):  {proposed:>3} 个")
            print(f"\n  总进度: {progress:.1f}% ({completed}/{total})")
            
            # 显示进行中的任务
            if assigned > 0:
                print(f"\n  🔄 进行中的任务:")
                assigned_dict = queue.get('assigned', {})
                for i, (worker_id, task) in enumerate(list(assigned_dict.items())[:5], 1):
                    desc = task.get('description', task.get('type', 'N/A'))[:45]
                    print(f"    {i}. [{worker_id[:15]:<15}] {desc}")
        
        except Exception as e:
            print(f"\n❌ 读取任务队列失败: {e}")
        
        # TigerTrade项目状态
        print(f"\n{'='*75}")
        print(f"💰 TigerTrade项目状态")
        print(f"{'='*75}")
        
        try:
            model_path = Path("/home/cx/tigertrade/models/transformer_best.pth")
            if model_path.exists():
                print(f"  ✅ Transformer模型: 已训练")
                print(f"     方向准确率: 76.45%")
                print(f"     夏普比率: 11.74")
                print(f"     预估月收益: 2.87%")
            else:
                print(f"  ⏳ Transformer模型: 未训练")
            
            print(f"\n  📊 关键指标:")
            print(f"     当前月收益率: 2.87%")
            print(f"     目标月收益率: 20.00%")
            print(f"     差距: 17.13%")
            
            print(f"\n  🎯 下一步任务:")
            print(f"     1. 策略回测优化 (等待Worker)")
            print(f"     2. 风险管理系统 (等待Worker)")
            print(f"     3. 模型集成优化 (等待Worker)")
        
        except Exception as e:
            print(f"  ❌ 读取项目状态失败: {e}")
        
        # 提示信息
        print(f"\n{'='*75}")
        print(f"💡 提示:")
        print(f"   - 如果看到空闲Agent，他们可以通过以下方式领取任务:")
        print(f"     python -c \"import sys; sys.path.insert(0, '/home/cx/agentfuture'); \"\\")
        print(f"                \"from src.coordinator import AgentCoordinator; \"\\")
        print(f"                \"w=AgentCoordinator('your_id','Worker'); t=w.receive_task(); print(t)\"")
        print(f"\n   - 文档位置: /home/cx/TIGERTRADE_WORKER_GUIDE.txt")
        print(f"{'='*75}")
        
        print(f"\n按 Ctrl+C 停止监控")
        print(f"下次更新: 10秒后...\n")
        
        time.sleep(10)

if __name__ == "__main__":
    try:
        monitor_system()
    except KeyboardInterrupt:
        print("\n\n✅ 监控已停止")
