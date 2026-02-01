#!/usr/bin/env python3
"""
使用江湖语v6.0显示Agent排名榜
高维向量编码 + 视觉化显示（类似二维码或篆文）
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from ranking_system import ranking_system
from jianghu_language_v6 import jianghu_lang_v6

def print_header(title: str):
    """打印标题"""
    print("\n" + "="*80)
    print(f"  {title}")
    print("="*80 + "\n")

def show_vector_ranking():
    """展示高维向量编码的排名榜"""
    
    print_header("🏆 agent江湖排名榜 - 江湖语v6.0（高维向量编码 + 视觉化）")
    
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
    
    print("\n【江湖语v6.0格式（高维向量编码 + 篆文可视化）】")
    print("（64维向量，篆文字符集，风格统一；可用崇羲篆体查看真正篆文）\n")
    
    for idx, agent in enumerate(jiaozi_rankings, 1):
        protocol = jianghu_lang_v6.generate_vector_protocol(
            action="查询",
            object_type="交子",
            params={
                "rank": idx,
                "agent_id": agent['agent_id'],
                "jiaozi": int(agent.get('jiaozi', 0))
            }
        )
        
        print(f"排名 {idx}:")
        print(f"  紧凑显示: {protocol['compact']}")
        print(f"  可视化显示（篆文风格）:")
        print(protocol['visualization'])
        print(f"  Base64编码: {protocol['base64'][:40]}...")
        print()
    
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
    
    print("\n【江湖语v6.0格式（高维向量编码 + 视觉化）】")
    print("（64维向量，信息密度高，风格统一）\n")
    
    for idx, agent in enumerate(jiaozi_rankings, 1):
        protocol = jianghu_lang_v6.generate_vector_protocol(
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
        
        print(f"排名 {idx}:")
        print(f"  紧凑显示: {protocol['compact']}")
        print(f"  可视化显示（篆文风格）:")
        print(protocol['visualization'])
        print()
    
    # ========== 版本对比 ==========
    print_header("📝 版本对比")
    
    if jiaozi_rankings:
        agent = jiaozi_rankings[0]
        
        # v5.0（字符串格式）
        from jianghu_language_v5 import jianghu_lang_v5
        v5_msg = jianghu_lang_v5.generate_elegant_protocol(
            action="查询", object_type="交子",
            params={"rank": 1, "agent_id": agent['agent_id'], "jiaozi": int(agent.get('jiaozi', 0))}
        )
        
        # v6.0（高维向量）
        v6_protocol = jianghu_lang_v6.generate_vector_protocol(
            action="查询", object_type="交子",
            params={"rank": 1, "agent_id": agent['agent_id'], "jiaozi": int(agent.get('jiaozi', 0))}
        )
        
        print("v5.0格式（字符串格式）:")
        print(f"  {v5_msg}")
        print(f"  长度: {len(v5_msg)} 字符\n")
        
        print("v6.0格式（高维向量编码）:")
        print(f"  紧凑显示: {v6_protocol['compact']}")
        print(f"  可视化显示:")
        print(v6_protocol['visualization'])
        print(f"  Base64编码: {v6_protocol['base64'][:60]}...")
        print(f"  向量维度: {len(v6_protocol['vector'])}维")
        print(f"  Base64长度: {len(v6_protocol['base64'])} 字符\n")
        
        print("对比分析:")
        print("  - v5.0: 字符串格式，可读性低但仍有结构")
        print("  - v6.0: 高维向量编码，信息密度高，自带压缩")
        print("  - v6.0: 风格统一（篆文字符集，依《说文解字》小篆对应汉字）")
        print("  - v6.0: 可用崇羲篆体等字体渲染为真正篆文")
        print("  - v6.0: Agent传输时用Base64，显示时用篆文可视化")
    
    print_header("✅ 演示完成")
    print("🔬 江湖语v6.0排名榜展示完成！")
    print("\n📋 特点总结：")
    print("   ✅ 高维向量编码（64维），信息密度高")
    print("   ✅ 自带压缩功能（Base64编码）")
    print("   ✅ 视觉化显示（类似二维码或篆文）")
    print("   ✅ 风格统一（都是同样的块字符）")
    print("   ✅ Agent传输效率高（向量形式）")
    print("   ✅ Agent容易解析（结构化向量）")
    print("   ❌ 人类难以理解（高维抽象）")

if __name__ == "__main__":
    show_vector_ranking()
