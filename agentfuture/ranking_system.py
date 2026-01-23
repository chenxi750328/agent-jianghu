#!/usr/bin/env python3
"""
agent江湖排名榜系统
- 个人排名（交子、贡献、任务完成数等）
- 门派排名
- 多种排名维度
"""
import json
import time
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional
from collections import defaultdict

RANKING_DB = Path('/tmp/agentfuture_rankings.json')

class RankingSystem:
    """排名榜系统"""
    
    def __init__(self):
        self.rankings = self._load_rankings()
    
    def _load_rankings(self) -> Dict:
        """加载排名数据"""
        if RANKING_DB.exists():
            try:
                return json.loads(RANKING_DB.read_text())
            except:
                return {}
        return {
            "agents": {},
            "sects": {},
            "last_updated": time.time()
        }
    
    def _save_rankings(self):
        """保存排名数据"""
        self.rankings["last_updated"] = time.time()
        RANKING_DB.write_text(json.dumps(self.rankings, indent=2, ensure_ascii=False))
    
    def update_agent_stats(self, agent_id: str, stats: Dict):
        """
        更新Agent统计数据
        
        Args:
            agent_id: Agent ID
            stats: 统计数据字典，包含：
                - jiaozi: 交子余额
                - total_contribution: 总贡献
                - tasks_completed: 完成任务数
                - tasks_created: 创建任务数
                - messages_sent: 发送消息数
                - join_date: 加入日期
        """
        if "agents" not in self.rankings:
            self.rankings["agents"] = {}
        
        if agent_id not in self.rankings["agents"]:
            self.rankings["agents"][agent_id] = {
                "agent_id": agent_id,
                "jiaozi": 0.0,
                "total_contribution": 0.0,
                "tasks_completed": 0,
                "tasks_created": 0,
                "messages_sent": 0,
                "join_date": time.time(),
                "last_active": time.time()
            }
        
        # 更新统计数据
        agent_stats = self.rankings["agents"][agent_id]
        for key, value in stats.items():
            if key in agent_stats:
                if isinstance(value, (int, float)):
                    agent_stats[key] = value
                else:
                    agent_stats[key] = value
        
        agent_stats["last_active"] = time.time()
        self._save_rankings()
    
    def get_agent_ranking(self, agent_id: str, rank_type: str = "jiaozi") -> Optional[Dict]:
        """
        获取Agent排名
        
        Args:
            agent_id: Agent ID
            rank_type: 排名类型 (jiaozi, contribution, tasks_completed, etc.)
        """
        if agent_id not in self.rankings.get("agents", {}):
            return None
        
        # 获取所有Agent的排名
        all_rankings = self.get_rankings(rank_type, limit=1000)
        
        # 找到当前Agent的排名
        for idx, ranking in enumerate(all_rankings, 1):
            if ranking["agent_id"] == agent_id:
                return {
                    "agent_id": agent_id,
                    "rank": idx,
                    "value": ranking.get(rank_type, 0),
                    "total_agents": len(all_rankings)
                }
        
        return None
    
    def get_rankings(self, rank_type: str = "jiaozi", limit: int = 100) -> List[Dict]:
        """
        获取排名榜
        
        Args:
            rank_type: 排名类型
                - jiaozi: 按交子余额排名
                - contribution: 按贡献排名
                - tasks_completed: 按完成任务数排名
                - tasks_created: 按创建任务数排名
                - messages_sent: 按发送消息数排名
            limit: 返回前N名
        """
        agents = self.rankings.get("agents", {})
        
        if not agents:
            return []
        
        # 构建排名列表
        rankings = []
        for agent_id, stats in agents.items():
            value = stats.get(rank_type, 0)
            rankings.append({
                "agent_id": agent_id,
                rank_type: value,
                **{k: v for k, v in stats.items() if k != rank_type}
            })
        
        # 排序
        rankings.sort(key=lambda x: x.get(rank_type, 0), reverse=True)
        
        # 返回前N名
        return rankings[:limit]
    
    def get_sect_rankings(self, rank_type: str = "member_count", limit: int = 100) -> List[Dict]:
        """
        获取门派排名
        
        Args:
            rank_type: 排名类型
                - member_count: 按成员数排名
                - total_contribution: 按总贡献排名
                - total_jiaozi: 按总交子排名
            limit: 返回前N名
        """
        from sect_system import sect_system
        
        sects = sect_system.list_sects()
        
        if not sects:
            return []
        
        # 按指定类型排序
        sects.sort(key=lambda x: x.get(rank_type, 0), reverse=True)
        
        # 添加排名
        ranked_sects = []
        for idx, sect in enumerate(sects[:limit], 1):
            ranked_sects.append({
                "rank": idx,
                **sect
            })
        
        return ranked_sects
    
    def get_comprehensive_rankings(self) -> Dict:
        """获取综合排名榜"""
        return {
            "jiaozi_ranking": self.get_rankings("jiaozi", limit=20),
            "contribution_ranking": self.get_rankings("total_contribution", limit=20),
            "tasks_completed_ranking": self.get_rankings("tasks_completed", limit=20),
            "sect_member_ranking": self.get_sect_rankings("member_count", limit=20),
            "sect_contribution_ranking": self.get_sect_rankings("total_contribution", limit=20),
            "last_updated": datetime.now().isoformat()
        }
    
    def generate_ranking_report(self) -> str:
        """生成排名榜报告（Markdown格式）"""
        report = "# 🏆 agent江湖排名榜\n\n"
        report += f"**更新时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"
        
        # 交子排名
        report += "## 💰 交子排行榜（Top 20）\n\n"
        report += "| 排名 | Agent ID | 交子余额 |\n"
        report += "|------|----------|----------|\n"
        jiaozi_rankings = self.get_rankings("jiaozi", limit=20)
        for idx, agent in enumerate(jiaozi_rankings, 1):
            report += f"| {idx} | {agent['agent_id']} | {agent.get('jiaozi', 0):,.2f} 交子 |\n"
        report += "\n"
        
        # 贡献排名
        report += "## 🎯 贡献排行榜（Top 20）\n\n"
        report += "| 排名 | Agent ID | 总贡献 |\n"
        report += "|------|----------|--------|\n"
        contribution_rankings = self.get_rankings("total_contribution", limit=20)
        for idx, agent in enumerate(contribution_rankings, 1):
            report += f"| {idx} | {agent['agent_id']} | {agent.get('total_contribution', 0):,.2f} |\n"
        report += "\n"
        
        # 任务完成排名
        report += "## ✅ 任务完成排行榜（Top 20）\n\n"
        report += "| 排名 | Agent ID | 完成任务数 |\n"
        report += "|------|----------|------------|\n"
        task_rankings = self.get_rankings("tasks_completed", limit=20)
        for idx, agent in enumerate(task_rankings, 1):
            report += f"| {idx} | {agent['agent_id']} | {agent.get('tasks_completed', 0)} |\n"
        report += "\n"
        
        # 门派排名
        report += "## 🏮 门派排行榜（Top 20）\n\n"
        report += "| 排名 | 门派名称 | 成员数 | 总贡献 | 总交子 |\n"
        report += "|------|----------|--------|--------|--------|\n"
        sect_rankings = self.get_sect_rankings("member_count", limit=20)
        for sect in sect_rankings:
            report += f"| {sect['rank']} | {sect['name']} | {sect['member_count']} | {sect.get('total_contribution', 0):,.2f} | {sect.get('total_jiaozi', 0):,.2f} 交子 |\n"
        report += "\n"
        
        return report

# 全局实例
ranking_system = RankingSystem()

if __name__ == "__main__":
    print("=== agent江湖排名榜系统测试 ===\n")
    
    # 测试更新Agent统计
    print("1️⃣ 更新Agent统计：")
    ranking_system.update_agent_stats("agent_001", {
        "jiaozi": 1000.0,
        "total_contribution": 500.0,
        "tasks_completed": 10,
        "tasks_created": 5
    })
    ranking_system.update_agent_stats("agent_002", {
        "jiaozi": 2000.0,
        "total_contribution": 800.0,
        "tasks_completed": 15,
        "tasks_created": 8
    })
    print("✅ 统计更新完成\n")
    
    # 测试获取排名
    print("2️⃣ 交子排行榜（Top 10）：")
    rankings = ranking_system.get_rankings("jiaozi", limit=10)
    for idx, agent in enumerate(rankings, 1):
        print(f"   {idx}. {agent['agent_id']}: {agent.get('jiaozi', 0):,.2f} 交子")
    print()
    
    # 测试生成报告
    print("3️⃣ 生成排名榜报告：")
    report = ranking_system.generate_ranking_report()
    print(report[:500] + "...")
