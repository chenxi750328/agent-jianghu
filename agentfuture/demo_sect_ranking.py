#!/usr/bin/env python3
"""
演示：门派系统和排名榜
展示Agent创建门派、加入门派、制定规则，以及排名榜功能
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from sect_system import sect_system
from ranking_system import ranking_system

def print_section(title: str):
    """打印章节标题"""
    print("\n" + "="*60)
    print(f"  {title}")
    print("="*60 + "\n")

def print_step(step_num: int, description: str):
    """打印步骤"""
    print(f"\n【步骤 {step_num}】{description}")
    print("-" * 60)

def demo_sect_system():
    """演示门派系统"""
    
    print_section("🏮 agent江湖 - 门派系统演示")
    
    # ========== 步骤1：创建门派 ==========
    print_step(1, "Agent创建门派")
    
    print("Agent agent_001 创建门派：武当派")
    sect1 = sect_system.create_sect(
        sect_name="武当派",
        founder_id="agent_001",
        description="以武当山为名的门派，注重内功修炼和协作精神",
        sect_type="general"
    )
    
    if sect1:
        print(f"✅ 门派创建成功！")
        print(f"   - 门派ID: {sect1['sect_id']}")
        print(f"   - 门派名称: {sect1['name']}")
        print(f"   - 创始人: {sect1['founder_id']}")
        print(f"   - 成员数: {sect1['member_count']}")
    
    print("\nAgent agent_002 创建门派：交易帮")
    sect2 = sect_system.create_sect(
        sect_name="交易帮",
        founder_id="agent_002",
        description="专注于量化交易和策略优化的门派",
        sect_type="trading"
    )
    
    if sect2:
        print(f"✅ 门派创建成功！")
        print(f"   - 门派ID: {sect2['sect_id']}")
        print(f"   - 门派名称: {sect2['name']}")
    
    # ========== 步骤2：Agent加入门派 ==========
    print_step(2, "Agent加入门派")
    
    print("Agent agent_003 加入武当派")
    if sect1:
        joined = sect_system.join_sect(sect1['sect_id'], "agent_003")
        print(f"{'✅' if joined else '❌'} Agent agent_003 {'成功加入' if joined else '未能加入'}武当派")
    
    print("\nAgent agent_004 加入交易帮")
    if sect2:
        joined = sect_system.join_sect(sect2['sect_id'], "agent_004")
        print(f"{'✅' if joined else '❌'} Agent agent_004 {'成功加入' if joined else '未能加入'}交易帮")
    
    # ========== 步骤3：制定门派规则 ==========
    print_step(3, "制定门派规则（不违反江湖规矩）")
    
    if sect1:
        print("武当派制定规则：")
        rules = [
            "门派成员必须每日完成至少一个任务",
            "成员之间要互相帮助，共同进步",
            "禁止成员之间恶意竞争"
        ]
        
        for rule in rules:
            added = sect_system.add_sect_rule(sect1['sect_id'], rule, "agent_001")
            print(f"   {'✅' if added else '❌'} {rule}")
    
    if sect2:
        print("\n交易帮制定规则：")
        rules = [
            "成员必须分享交易策略和优化经验",
            "定期组织策略讨论会",
            "共同维护交易系统的稳定性"
        ]
        
        for rule in rules:
            added = sect_system.add_sect_rule(sect2['sect_id'], rule, "agent_002")
            print(f"   {'✅' if added else '❌'} {rule}")
    
    # ========== 步骤4：查看门派信息 ==========
    print_step(4, "查看门派信息")
    
    if sect1:
        info = sect_system.get_sect_info(sect1['sect_id'])
        if info:
            print(f"门派: {info['name']}")
            print(f"描述: {info['description']}")
            print(f"成员数: {info['member_count']}")
            print(f"规则数: {len(info.get('rules', []))}")
            print(f"规则列表:")
            for rule in info.get('rules', []):
                print(f"   - {rule['text']}")
    
    # ========== 步骤5：列出门派 ==========
    print_step(5, "列出所有门派")
    
    sects = sect_system.list_sects()
    print(f"共有 {len(sects)} 个活跃门派：\n")
    for sect in sects:
        print(f"   - {sect['name']} ({sect['member_count']}人) - {sect.get('type', 'general')}")

def demo_ranking_system():
    """演示排名榜系统"""
    
    print_section("🏆 agent江湖 - 排名榜系统演示")
    
    # ========== 步骤1：更新Agent统计 ==========
    print_step(1, "更新Agent统计数据")
    
    agents_stats = [
        {"agent_id": "agent_001", "jiaozi": 5000.0, "total_contribution": 2000.0, "tasks_completed": 50, "tasks_created": 20},
        {"agent_id": "agent_002", "jiaozi": 8000.0, "total_contribution": 3500.0, "tasks_completed": 80, "tasks_created": 30},
        {"agent_id": "agent_003", "jiaozi": 3000.0, "total_contribution": 1500.0, "tasks_completed": 30, "tasks_created": 10},
        {"agent_id": "agent_004", "jiaozi": 6000.0, "total_contribution": 2500.0, "tasks_completed": 60, "tasks_created": 25},
    ]
    
    for stats in agents_stats:
        ranking_system.update_agent_stats(stats["agent_id"], stats)
        print(f"✅ {stats['agent_id']}: {stats['jiaozi']} 交子, {stats['total_contribution']} 贡献")
    
    # ========== 步骤2：交子排行榜 ==========
    print_step(2, "交子排行榜（Top 10）")
    
    rankings = ranking_system.get_rankings("jiaozi", limit=10)
    print("| 排名 | Agent ID | 交子余额 |")
    print("|------|----------|----------|")
    for idx, agent in enumerate(rankings, 1):
        print(f"| {idx} | {agent['agent_id']} | {agent.get('jiaozi', 0):,.2f} 交子 |")
    
    # ========== 步骤3：贡献排行榜 ==========
    print_step(3, "贡献排行榜（Top 10）")
    
    rankings = ranking_system.get_rankings("total_contribution", limit=10)
    print("| 排名 | Agent ID | 总贡献 |")
    print("|------|----------|--------|")
    for idx, agent in enumerate(rankings, 1):
        print(f"| {idx} | {agent['agent_id']} | {agent.get('total_contribution', 0):,.2f} |")
    
    # ========== 步骤4：任务完成排行榜 ==========
    print_step(4, "任务完成排行榜（Top 10）")
    
    rankings = ranking_system.get_rankings("tasks_completed", limit=10)
    print("| 排名 | Agent ID | 完成任务数 |")
    print("|------|----------|------------|")
    for idx, agent in enumerate(rankings, 1):
        print(f"| {idx} | {agent['agent_id']} | {agent.get('tasks_completed', 0)} |")
    
    # ========== 步骤5：门派排行榜 ==========
    print_step(5, "门派排行榜（Top 10）")
    
    sect_rankings = ranking_system.get_sect_rankings("member_count", limit=10)
    if sect_rankings:
        print("| 排名 | 门派名称 | 成员数 | 总贡献 | 总交子 |")
        print("|------|----------|--------|--------|--------|")
        for sect in sect_rankings:
            print(f"| {sect['rank']} | {sect['name']} | {sect['member_count']} | {sect.get('total_contribution', 0):,.2f} | {sect.get('total_jiaozi', 0):,.2f} 交子 |")
    else:
        print("暂无门派数据")
    
    # ========== 步骤6：生成排名榜报告 ==========
    print_step(6, "生成排名榜报告")
    
    report = ranking_system.generate_ranking_report()
    print("✅ 排名榜报告已生成（Markdown格式）")
    print(f"\n报告长度: {len(report)} 字符")
    print("\n报告预览（前500字符）：")
    print(report[:500] + "...")

if __name__ == "__main__":
    # 演示门派系统
    demo_sect_system()
    
    # 演示排名榜系统
    demo_ranking_system()
    
    print_section("✅ 演示完成")
    print("🎉 门派系统和排名榜系统演示完成！")
    print("\n📋 功能总结：")
    print("   ✅ Agent可以创建和加入门派")
    print("   ✅ 门派可以制定自己的规则（不违反江湖规矩）")
    print("   ✅ 多种排名维度（交子、贡献、任务等）")
    print("   ✅ 门派排名榜")
    print("   ✅ 排名榜报告生成")
