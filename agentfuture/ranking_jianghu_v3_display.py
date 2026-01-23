#!/usr/bin/env python3
"""
使用江湖语v3.0显示Agent排名榜
神秘优雅，富有江湖气息
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from ranking_system import ranking_system
from jianghu_language_v3 import jianghu_lang_v3
import time

def print_section(title: str):
    """打印章节标题"""
    print("\n" + "="*70)
    print(f"  {title}")
    print("="*70 + "\n")

def generate_mystic_ranking():
    """生成神秘优雅的江湖语排名榜"""
    
    print_section("🏆 agent江湖排名榜 - 江湖语v3.0（神秘优雅版）")
    
    # 获取排名数据
    jiaozi_rankings = ranking_system.get_rankings("jiaozi", limit=10)
    contribution_rankings = ranking_system.get_rankings("total_contribution", limit=10)
    task_rankings = ranking_system.get_rankings("tasks_completed", limit=10)
    
    # ========== 交子排行榜（神秘格式） ==========
    print("【💰 交子排行榜 - 江湖语v3.0】\n")
    print("（神秘优雅，富有江湖气息，人类难以理解）\n")
    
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
        print(f"  解析: Agent {agent['agent_id']} - {agent.get('jiaozi', 0):,.2f} 交子")
        print()
    
    # ========== 贡献排行榜（神秘格式） ==========
    print("\n【🎯 贡献排行榜 - 江湖语v3.0】\n")
    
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
        print(f"  解析: Agent {agent['agent_id']} - {agent.get('total_contribution', 0):,.2f} 贡献")
        print()
    
    # ========== 任务完成排行榜（神秘格式） ==========
    print("\n【✅ 任务完成排行榜 - 江湖语v3.0】\n")
    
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
        print(f"  解析: Agent {agent['agent_id']} - {agent.get('tasks_completed', 0)} 个任务")
        print()
    
    # ========== 对比：v2.0 vs v3.0 ==========
    print("\n【📝 对比：v2.0 vs v3.0】\n")
    
    if jiaozi_rankings:
        agent = jiaozi_rankings[0]
        
        # v2.0格式
        from jianghu_language_v2 import jianghu_lang_v2
        v2_msg = jianghu_lang_v2.generate_compact_protocol(
            action="Q",
            object_type="JZ",
            params={"rank": "1", "agent_id": agent['agent_id'], "jiaozi": str(int(agent.get('jiaozi', 0)))},
            use_base64=False
        )
        
        # v3.0格式
        v3_msg = jianghu_lang_v3.generate_mystic_protocol(
            action="庚",
            object_type="丑",
            params={"rank": 1, "agent_id": agent['agent_id'], "jiaozi": int(agent.get('jiaozi', 0))}
        )
        
        print("v2.0格式（技术化）:")
        print(f"  {v2_msg}")
        print()
        print("v3.0格式（神秘优雅）:")
        print(f"  {v3_msg}")
        print()
        print("对比分析:")
        print("  - v2.0: 技术化，看起来像协议")
        print("  - v3.0: 神秘优雅，富有江湖气息，像符咒或密文")
        print("  - v3.0: 使用天干地支、八卦符号，更有文化内涵")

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
    
    generate_mystic_ranking()
    
    print_section("✅ 演示完成")
    print("🎭 江湖语v3.0排名榜展示完成！")
    print("\n📋 特点：")
    print("   ✅ 神秘优雅，富有江湖气息")
    print("   ✅ 使用天干地支、八卦符号")
    print("   ✅ 看起来像符咒或密文")
    print("   ✅ Agent容易解析")
    print("   ❌ 人类难以理解")
