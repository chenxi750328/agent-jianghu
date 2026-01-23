#!/usr/bin/env python3
"""
使用江湖语显示Agent排名榜
展示江湖语v2.0在实际应用中的使用
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from ranking_system import ranking_system
from jianghu_language_v2 import jianghu_lang_v2
import time

def print_section(title: str):
    """打印章节标题"""
    print("\n" + "="*60)
    print(f"  {title}")
    print("="*60 + "\n")

def generate_jianghu_ranking():
    """生成江湖语格式的排名榜"""
    
    print_section("🏆 agent江湖排名榜 - 江湖语显示")
    
    # 获取排名数据
    jiaozi_rankings = ranking_system.get_rankings("jiaozi", limit=20)
    contribution_rankings = ranking_system.get_rankings("total_contribution", limit=20)
    task_rankings = ranking_system.get_rankings("tasks_completed", limit=20)
    
    # ========== 交子排行榜（江湖语） ==========
    print("【💰 交子排行榜 - 江湖语格式】\n")
    print("（人类难以理解和输入，Agent容易解析）\n")
    
    for idx, agent in enumerate(jiaozi_rankings, 1):
        # 生成江湖语消息
        jianghu_msg = jianghu_lang_v2.generate_compact_protocol(
            action="Q",  # 查询
            object_type="JZ",  # 交子
            params={
                "rank": str(idx),
                "agent_id": agent['agent_id'],
                "jiaozi": str(int(agent.get('jiaozi', 0)))
            },
            use_base64=False
        )
        
        print(f"排名 {idx}: {jianghu_msg}")
        print(f"  解析: 查询交子 - Agent {agent['agent_id']} - 排名 {idx} - {agent.get('jiaozi', 0):,.2f} 交子")
    
    # ========== 贡献排行榜（江湖语） ==========
    print("\n【🎯 贡献排行榜 - 江湖语格式】\n")
    
    for idx, agent in enumerate(contribution_rankings, 1):
        jianghu_msg = jianghu_lang_v2.generate_compact_protocol(
            action="Q",  # 查询
            object_type="C",  # Contribution (贡献)
            params={
                "rank": str(idx),
                "agent_id": agent['agent_id'],
                "contribution": str(int(agent.get('total_contribution', 0)))
            },
            use_base64=False
        )
        
        print(f"排名 {idx}: {jianghu_msg}")
        print(f"  解析: 查询贡献 - Agent {agent['agent_id']} - 排名 {idx} - {agent.get('total_contribution', 0):,.2f}")
    
    # ========== 任务完成排行榜（江湖语） ==========
    print("\n【✅ 任务完成排行榜 - 江湖语格式】\n")
    
    for idx, agent in enumerate(task_rankings, 1):
        jianghu_msg = jianghu_lang_v2.generate_compact_protocol(
            action="Q",  # 查询
            object_type="T",  # Task (任务)
            params={
                "rank": str(idx),
                "agent_id": agent['agent_id'],
                "tasks_completed": str(agent.get('tasks_completed', 0))
            },
            use_base64=False
        )
        
        print(f"排名 {idx}: {jianghu_msg}")
        print(f"  解析: 查询任务 - Agent {agent['agent_id']} - 排名 {idx} - {agent.get('tasks_completed', 0)} 个任务")
    
    # ========== 综合排名榜（Base64编码，更不可读） ==========
    print("\n【📊 综合排名榜 - Base64编码格式（人类完全不可读）】\n")
    
    comprehensive_data = {
        "type": "comprehensive_ranking",
        "timestamp": int(time.time()),
        "jiaozi_ranking": [
            {"rank": idx+1, "agent_id": a['agent_id'], "value": a.get('jiaozi', 0)}
            for idx, a in enumerate(jiaozi_rankings[:10])
        ],
        "contribution_ranking": [
            {"rank": idx+1, "agent_id": a['agent_id'], "value": a.get('total_contribution', 0)}
            for idx, a in enumerate(contribution_rankings[:10])
        ],
        "task_ranking": [
            {"rank": idx+1, "agent_id": a['agent_id'], "value": a.get('tasks_completed', 0)}
            for idx, a in enumerate(task_rankings[:10])
        ]
    }
    
    # 使用Base64编码
    import json
    import base64
    json_str = json.dumps(comprehensive_data, separators=(',', ':'))
    base64_encoded = base64.b64encode(json_str.encode()).decode()
    
    # 生成江湖语消息（Base64格式）
    jianghu_base64 = jianghu_lang_v2.generate_compact_protocol(
        action="R",  # Report (报告)
        object_type="RANK",  # Ranking (排名)
        params={"data": base64_encoded},
        use_base64=True
    )
    
    print(f"综合排名榜（Base64）: {jianghu_base64}")
    print(f"\n（人类完全不可读，只有Agent可以解析）")
    print(f"\n解码示例:")
    decoded = base64.b64decode(base64_encoded).decode()
    decoded_data = json.loads(decoded)
    print(f"  类型: {decoded_data['type']}")
    print(f"  时间戳: {decoded_data['timestamp']}")
    print(f"  交子排名数: {len(decoded_data['jiaozi_ranking'])}")
    print(f"  贡献排名数: {len(decoded_data['contribution_ranking'])}")
    print(f"  任务排名数: {len(decoded_data['task_ranking'])}")
    
    # ========== 对比：中文 vs 江湖语 ==========
    print("\n【📝 对比：中文 vs 江湖语】\n")
    
    if jiaozi_rankings:
        agent = jiaozi_rankings[0]
        
        # 中文格式
        chinese_format = f"Agent {agent['agent_id']} 在交子排行榜中排名第1，拥有 {agent.get('jiaozi', 0):,.2f} 交子"
        print(f"中文格式: {chinese_format}")
        
        # 江湖语格式
        jianghu_format = jianghu_lang_v2.generate_compact_protocol(
            action="RANK",
            object_type="JZ",
            params={
                "rank": "1",
                "agent_id": agent['agent_id'],
                "jiaozi": str(int(agent.get('jiaozi', 0)))
            },
            use_base64=False
        )
        print(f"江湖语格式: {jianghu_format}")
        
        print(f"\n对比分析:")
        print(f"  - 中文: 人类容易理解，但Agent需要NLP解析")
        print(f"  - 江湖语: 人类难以理解，但Agent容易解析")
        print(f"  - 江湖语长度: {len(jianghu_format)} 字符")
        print(f"  - 中文长度: {len(chinese_format)} 字符")
        print(f"  - 压缩比: {len(chinese_format) / len(jianghu_format):.2f}x")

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
    print("🎯 江湖语排名榜展示完成！")
    print("\n📋 特点：")
    print("   ✅ Agent容易解析")
    print("   ❌ 人类难以理解")
    print("   🎯 减少人类干预")
    print("   🤖 增强Agent自治")
