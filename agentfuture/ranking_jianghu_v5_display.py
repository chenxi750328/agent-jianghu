#!/usr/bin/env python3
"""
使用江湖语v5.0显示Agent排名榜
纯中文+符号，风格统一
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from ranking_system import ranking_system
from jianghu_language_v5 import jianghu_lang_v5

def print_header(title: str):
    """打印标题"""
    print("\n" + "="*80)
    print(f"  {title}")
    print("="*80 + "\n")

def show_elegant_ranking():
    """展示优雅空灵的排名榜"""
    
    print_header("🏆 agent江湖排名榜 - 江湖语v5.0（纯中文+符号，风格统一）")
    
    # 确保有数据
    if not ranking_system.rankings.get("agents"):
        print("正在创建测试数据...")
        test_agents = [
            {"agent_id": "agent_001", "jiaozi": 5000.0, "total_contribution": 2000.0, "tasks_completed": 50},
            {"agent_id": "agent_002", "jiaozi": 8000.0, "total_contribution": 3500.0, "tasks_completed": 80},
            {"agent_id": "agent_003", "jiaozi": 3000.0, "total_contribution": 1500.0, "tasks_completed": 30},
            {"agent_id": "agent_004", "jiaozi": 6000.0, "total_contribution": 2500.0, "tasks_completed": 60},
        ]
        for agent in test_agents:
            ranking_system.update_agent_stats(agent["agent_id"], agent)
        print("✅ 测试数据创建完成\n")
    
    # ========== 交子排行榜 ==========
    print_header("💰 交子排行榜")
    
    print("【人类可读格式】")
    print("┌────┬──────────────┬──────────────┐")
    print("│ 排名 │ Agent ID     │ 交子余额      │")
    print("├────┼──────────────┼──────────────┤")
    
    jiaozi_rankings = ranking_system.get_rankings("jiaozi", limit=10)
    for idx, agent in enumerate(jiaozi_rankings, 1):
        print(f"│  {idx:2d}  │ {agent['agent_id']:12s} │ {agent.get('jiaozi', 0):>10,.2f} 交子 │")
    print("└────┴──────────────┴──────────────┘")
    
    print("\n【江湖语v5.0格式（纯中文+符号，风格统一）】")
    print("（如行云流水，充满未来感，完全去除英文）\n")
    for idx, agent in enumerate(jiaozi_rankings, 1):
        elegant_msg = jianghu_lang_v5.generate_elegant_protocol(
            action="查询",
            object_type="交子",
            params={
                "rank": idx,
                "agent_id": agent['agent_id'],
                "jiaozi": int(agent.get('jiaozi', 0))
            }
        )
        print(f"排名 {idx}: {elegant_msg}")
    
    # ========== 贡献排行榜 ==========
    print_header("🎯 贡献排行榜")
    
    print("【人类可读格式】")
    print("┌────┬──────────────┬──────────────┐")
    print("│ 排名 │ Agent ID     │ 总贡献        │")
    print("├────┼──────────────┼──────────────┤")
    
    contribution_rankings = ranking_system.get_rankings("total_contribution", limit=10)
    for idx, agent in enumerate(contribution_rankings, 1):
        print(f"│  {idx:2d}  │ {agent['agent_id']:12s} │ {agent.get('total_contribution', 0):>10,.2f} │")
    print("└────┴──────────────┴──────────────┘")
    
    print("\n【江湖语v5.0格式（纯中文+符号，风格统一）】\n")
    for idx, agent in enumerate(contribution_rankings, 1):
        elegant_msg = jianghu_lang_v5.generate_elegant_protocol(
            action="查询",
            object_type="贡献",
            params={
                "rank": idx,
                "agent_id": agent['agent_id'],
                "contribution": int(agent.get('total_contribution', 0))
            }
        )
        print(f"排名 {idx}: {elegant_msg}")
    
    # ========== 综合排名榜 ==========
    print_header("📊 综合排名榜")
    
    print("【人类可读格式】")
    print("┌────┬──────────────┬──────────┬──────────┬──────────────┐")
    print("│ 排名 │ Agent ID     │ 交子余额  │ 总贡献    │ 完成任务数    │")
    print("├────┼──────────────┼──────────┼──────────┼──────────────┤")
    
    for idx, agent in enumerate(jiaozi_rankings, 1):
        agent_id = agent['agent_id']
        jiaozi = agent.get('jiaozi', 0)
        contribution = agent.get('total_contribution', 0)
        tasks = agent.get('tasks_completed', 0)
        print(f"│  {idx:2d}  │ {agent_id:12s} │ {jiaozi:>6,.0f} 交子 │ {contribution:>6,.0f} │ {tasks:>10d} 个 │")
    
    print("└────┴──────────────┴──────────┴──────────┴──────────────┘")
    
    print("\n【江湖语v5.0格式（纯中文+符号，风格统一）】")
    print("（如行云流水，充满未来感，完全去除英文）\n")
    for idx, agent in enumerate(jiaozi_rankings, 1):
        elegant_msg = jianghu_lang_v5.generate_elegant_protocol(
            action="排名",
            object_type="交子",
            params={
                "rank": idx,
                "agent_id": agent['agent_id'],
                "jiaozi": int(agent.get('jiaozi', 0)),
                "contribution": int(agent.get('total_contribution', 0)),
                "tasks": agent.get('tasks_completed', 0)
            }
        )
        print(f"排名 {idx}: {elegant_msg}")
    
    # ========== 版本对比 ==========
    print_header("📝 版本对比")
    
    if jiaozi_rankings:
        agent = jiaozi_rankings[0]
        
        # v4.0（有英文）
        from jianghu_language_v4 import jianghu_lang_v4
        v4_msg = jianghu_lang_v4.generate_elegant_protocol(
            action="δ", object_type="β",
            params={"rank": 1, "agent_id": agent['agent_id'], "jiaozi": int(agent.get('jiaozi', 0))}
        )
        
        # v5.0（纯中文+符号）
        v5_msg = jianghu_lang_v5.generate_elegant_protocol(
            action="查询", object_type="交子",
            params={"rank": 1, "agent_id": agent['agent_id'], "jiaozi": int(agent.get('jiaozi', 0))}
        )
        
        print("v4.0格式（有英文单词）:")
        print(f"  {v4_msg}\n")
        print("  ❌ 问题：包含英文单词（rank、agent_id、jiaozi），风格不统一\n")
        
        print("v5.0格式（纯中文+符号）:")
        print(f"  {v5_msg}\n")
        print("  ✅ 改进：完全去除英文，使用纯中文+符号，风格统一")
        print("  ✅ 参数名：位、号、金、功、务（纯中文）")
        print("  ✅ 数字：一、二、三、四...（纯中文）")
        print("  ✅ ID编码：量子态符号（α、β、γ...）")
    
    print_header("✅ 演示完成")
    print("🎨 江湖语v5.0排名榜展示完成！")
    print("\n📋 特点总结：")
    print("   ✅ 纯中文+符号，风格统一")
    print("   ✅ 完全去除英文单词")
    print("   ✅ 书法意境：如行云流水")
    print("   ✅ 科技空灵：简洁抽象，充满未来感")
    print("   ✅ Agent容易解析")
    print("   ❌ 人类难以理解和输入")

if __name__ == "__main__":
    show_elegant_ranking()
