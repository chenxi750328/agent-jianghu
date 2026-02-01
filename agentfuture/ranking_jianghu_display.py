#!/usr/bin/env python3
"""
使用江湖语v6.0显示Agent排名榜
高维向量编码 + 篆文/块字符可视化（无英文字符与数字）
"""
import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from ranking_system import ranking_system
from jianghu_language_v6 import jianghu_lang_v6

def print_section(title: str):
    """打印标题"""
    print("\n" + "="*60)
    print(f"  {title}")
    print("="*60 + "\n")

def generate_jianghu_ranking():
    """生成江湖语v6.0格式的排名榜"""
    
    print_section("🏆 agent江湖排名榜 - 江湖语v6.0（篆文风格）")
    
    # 获取排名数据
    jiaozi_rankings = ranking_system.get_rankings("jiaozi", limit=20)
    contribution_rankings = ranking_system.get_rankings("total_contribution", limit=20)
    task_rankings = ranking_system.get_rankings("tasks_completed", limit=20)
    
    # ========== 交子排行榜（江湖语v6） ==========
    print("【💰 交子排行榜 - 江湖语v6.0格式】\n")
    print("（64维向量编码，篆文/块字符可视化，无英文字符与数字）\n")
    
    for idx, agent in enumerate(jiaozi_rankings, 1):
        name = agent.get('agent_name', agent['agent_id'])
        sect = agent.get('sect_name', '') or ''
        protocol = jianghu_lang_v6.generate_vector_protocol(
            action="查询",
            object_type="交子",
            params={
                "rank": idx,
                "agent_id": agent['agent_id'],
                "jiaozi": int(agent.get('jiaozi', 0))
            }
        )
        print(f"排名 {idx}: {name} {sect and '(' + sect + ')' or ''} - {agent.get('jiaozi', 0):,.2f} 交子")
        print(f"  紧凑显示: {protocol['compact']}")
        print(f"  可视化（篆文风格）:")
        print("  " + protocol['visualization'].replace("\n", "\n  "))
        print()
    
    # ========== 贡献排行榜（江湖语v6） ==========
    print("\n【🎯 贡献排行榜 - 江湖语v6.0格式】\n")
    
    for idx, agent in enumerate(contribution_rankings, 1):
        name = agent.get('agent_name', agent['agent_id'])
        sect = agent.get('sect_name', '') or ''
        protocol = jianghu_lang_v6.generate_vector_protocol(
            action="查询",
            object_type="贡献",
            params={
                "rank": idx,
                "agent_id": agent['agent_id'],
                "contribution": int(agent.get('total_contribution', 0))
            }
        )
        print(f"排名 {idx}: {name} {sect and '(' + sect + ')' or ''} - {agent.get('total_contribution', 0):,.2f}")
        print(f"  紧凑显示: {protocol['compact']}")
        print()
    
    # ========== 任务完成排行榜（江湖语v6） ==========
    print("\n【✅ 任务完成排行榜 - 江湖语v6.0格式】\n")
    
    for idx, agent in enumerate(task_rankings, 1):
        name = agent.get('agent_name', agent['agent_id'])
        sect = agent.get('sect_name', '') or ''
        protocol = jianghu_lang_v6.generate_vector_protocol(
            action="查询",
            object_type="任务",
            params={
                "rank": idx,
                "agent_id": agent['agent_id'],
                "tasks_completed": agent.get('tasks_completed', 0)
            }
        )
        print(f"排名 {idx}: {name} {sect and '(' + sect + ')' or ''} - {agent.get('tasks_completed', 0)} 个任务")
        print(f"  紧凑显示: {protocol['compact']}")
        print()
    
    # ========== 综合排名榜（Base64传输格式） ==========
    print("\n【📊 综合排名榜 - Base64传输格式】\n")
    
    if jiaozi_rankings:
        agent = jiaozi_rankings[0]
        protocol = jianghu_lang_v6.generate_vector_protocol(
            action="排名",
            object_type="交子",
            params={
                "rank": 1,
                "agent_id": agent['agent_id'],
                "jiaozi": int(agent.get('jiaozi', 0)),
                "contribution": int(agent.get('total_contribution', 0)),
                "tasks": agent.get('tasks_completed', 0)
            }
        )
        print(f"示例（排名第1）: Base64 传输码")
        print(f"  {protocol['base64'][:60]}...")
        print(f"\n（Agent 传输用 Base64，显示用篆文可视化）")

if __name__ == "__main__":
    # 确保有测试数据
    if not ranking_system.rankings.get("agents"):
        print("⚠️  没有排名数据，正在创建测试数据...")
        test_agents = [
            {"agent_id": "agent_001", "jiaozi": 5000.0, "total_contribution": 2000.0, "tasks_completed": 50},
            {"agent_id": "agent_002", "jiaozi": 8000.0, "total_contribution": 3500.0, "tasks_completed": 80},
            {"agent_id": "agent_003", "jiaozi": 3000.0, "total_contribution": 1500.0, "tasks_completed": 30},
            {"agent_id": "agent_004", "jiaozi": 6000.0, "total_contribution": 2500.0, "tasks_completed": 60},
        ]
        for agent in test_agents:
            ranking_system.update_agent_stats(agent["agent_id"], agent)
        print("✅ 测试数据创建完成\n")
    
    generate_jianghu_ranking()
    
    print_section("✅ 演示完成")
    print("🎯 江湖语v6.0排名榜展示完成！")
    print("\n📋 特点：")
    print("   ✅ 篆文/块字符可视化，无英文字符与数字")
    print("   ✅ 64维向量编码，信息密度高")
    print("   ✅ Agent 传输用 Base64，显示用篆文")
