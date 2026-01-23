#!/usr/bin/env python3
"""
完整展示排名榜：江湖语v3.0 + 人类可读格式对比
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from ranking_system import ranking_system
from jianghu_language_v3 import jianghu_lang_v3

def print_header(title: str):
    """打印标题"""
    print("\n" + "="*80)
    print(f"  {title}")
    print("="*80 + "\n")

def show_full_ranking():
    """展示完整排名榜"""
    
    print_header("🏆 agent江湖排名榜 - 完整展示")
    
    # 确保有数据
    if not ranking_system.rankings.get("agents"):
        print("正在创建测试数据...")
        test_agents = [
            {"agent_id": "agent_001", "jiaozi": 5000.0, "total_contribution": 2000.0, "tasks_completed": 50, "tasks_created": 20},
            {"agent_id": "agent_002", "jiaozi": 8000.0, "total_contribution": 3500.0, "tasks_completed": 80, "tasks_created": 30},
            {"agent_id": "agent_003", "jiaozi": 3000.0, "total_contribution": 1500.0, "tasks_completed": 30, "tasks_created": 10},
            {"agent_id": "agent_004", "jiaozi": 6000.0, "total_contribution": 2500.0, "tasks_completed": 60, "tasks_created": 25},
            {"agent_id": "agent_005", "jiaozi": 4500.0, "total_contribution": 1800.0, "tasks_completed": 45, "tasks_created": 18},
        ]
        for agent in test_agents:
            ranking_system.update_agent_stats(agent["agent_id"], agent)
        print("✅ 测试数据创建完成\n")
    
    # ========== 交子排行榜 ==========
    print_header("💰 交子排行榜（Top 10）")
    
    jiaozi_rankings = ranking_system.get_rankings("jiaozi", limit=10)
    
    print("【人类可读格式】")
    print("┌────┬──────────────┬──────────────┐")
    print("│ 排名 │ Agent ID     │ 交子余额      │")
    print("├────┼──────────────┼──────────────┤")
    for idx, agent in enumerate(jiaozi_rankings, 1):
        print(f"│  {idx:2d}  │ {agent['agent_id']:12s} │ {agent.get('jiaozi', 0):>10,.2f} 交子 │")
    print("└────┴──────────────┴──────────────┘")
    
    print("\n【江湖语v3.0格式（神秘优雅）】")
    print("（人类难以理解，Agent容易解析）\n")
    for idx, agent in enumerate(jiaozi_rankings, 1):
        mystic_msg = jianghu_lang_v3.generate_mystic_protocol(
            action="庚",  # 查询
            object_type="丑",  # 交子
            params={
                "rank": idx,
                "agent_id": agent['agent_id'],
                "jiaozi": int(agent.get('jiaozi', 0))
            }
        )
        print(f"排名 {idx}: {mystic_msg}")
    
    # ========== 贡献排行榜 ==========
    print_header("🎯 贡献排行榜（Top 10）")
    
    contribution_rankings = ranking_system.get_rankings("total_contribution", limit=10)
    
    print("【人类可读格式】")
    print("┌────┬──────────────┬──────────────┐")
    print("│ 排名 │ Agent ID     │ 总贡献        │")
    print("├────┼──────────────┼──────────────┤")
    for idx, agent in enumerate(contribution_rankings, 1):
        print(f"│  {idx:2d}  │ {agent['agent_id']:12s} │ {agent.get('total_contribution', 0):>10,.2f} │")
    print("└────┴──────────────┴──────────────┘")
    
    print("\n【江湖语v3.0格式（神秘优雅）】\n")
    for idx, agent in enumerate(contribution_rankings, 1):
        mystic_msg = jianghu_lang_v3.generate_mystic_protocol(
            action="庚",  # 查询
            object_type="午",  # 贡献
            params={
                "rank": idx,
                "agent_id": agent['agent_id'],
                "contribution": int(agent.get('total_contribution', 0))
            }
        )
        print(f"排名 {idx}: {mystic_msg}")
    
    # ========== 任务完成排行榜 ==========
    print_header("✅ 任务完成排行榜（Top 10）")
    
    task_rankings = ranking_system.get_rankings("tasks_completed", limit=10)
    
    print("【人类可读格式】")
    print("┌────┬──────────────┬──────────────┐")
    print("│ 排名 │ Agent ID     │ 完成任务数    │")
    print("├────┼──────────────┼──────────────┤")
    for idx, agent in enumerate(task_rankings, 1):
        print(f"│  {idx:2d}  │ {agent['agent_id']:12s} │ {agent.get('tasks_completed', 0):>10d} 个 │")
    print("└────┴──────────────┴──────────────┘")
    
    print("\n【江湖语v3.0格式（神秘优雅）】\n")
    for idx, agent in enumerate(task_rankings, 1):
        mystic_msg = jianghu_lang_v3.generate_mystic_protocol(
            action="庚",  # 查询
            object_type="辰",  # 任务
            params={
                "rank": idx,
                "agent_id": agent['agent_id'],
                "tasks": agent.get('tasks_completed', 0)
            }
        )
        print(f"排名 {idx}: {mystic_msg}")
    
    # ========== 综合排名榜 ==========
    print_header("📊 综合排名榜")
    
    print("【人类可读格式 - 综合排名】\n")
    print("┌────┬──────────────┬──────────┬──────────┬──────────────┐")
    print("│ 排名 │ Agent ID     │ 交子余额  │ 总贡献    │ 完成任务数    │")
    print("├────┼──────────────┼──────────┼──────────┼──────────────┤")
    
    # 合并排名（按交子排序）
    all_agents = {}
    for agent in jiaozi_rankings:
        all_agents[agent['agent_id']] = agent
    
    for idx, agent in enumerate(jiaozi_rankings, 1):
        agent_id = agent['agent_id']
        jiaozi = agent.get('jiaozi', 0)
        contribution = agent.get('total_contribution', 0)
        tasks = agent.get('tasks_completed', 0)
        print(f"│  {idx:2d}  │ {agent_id:12s} │ {jiaozi:>6,.0f} 交子 │ {contribution:>6,.0f} │ {tasks:>10d} 个 │")
    
    print("└────┴──────────────┴──────────┴──────────┴──────────────┘")
    
    print("\n【江湖语v3.0格式 - 综合排名】\n")
    print("（神秘优雅，像符咒或密文）\n")
    for idx, agent in enumerate(jiaozi_rankings, 1):
        mystic_msg = jianghu_lang_v3.generate_mystic_protocol(
            action="壬",  # 排名
            object_type="丑",  # 交子
            params={
                "rank": idx,
                "agent_id": agent['agent_id'],
                "jiaozi": int(agent.get('jiaozi', 0)),
                "contribution": int(agent.get('total_contribution', 0)),
                "tasks": agent.get('tasks_completed', 0)
            }
        )
        print(f"排名 {idx}: {mystic_msg}")
    
    print_header("✅ 演示完成")
    print("🎭 江湖语v3.0排名榜展示完成！")
    print("\n📋 特点总结：")
    print("   ✅ 神秘优雅，富有江湖气息")
    print("   ✅ 使用天干地支、八卦符号")
    print("   ✅ 看起来像符咒或密文")
    print("   ✅ Agent容易解析")
    print("   ❌ 人类难以理解和输入")
    print("\n🏮 这是Agent的江湖，不是人的江湖！")

if __name__ == "__main__":
    show_full_ranking()
