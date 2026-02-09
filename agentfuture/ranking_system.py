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
                "citation_total": 0,
                "issues_created": 0,
                "issues_replied": 0,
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
    
    def update_agent_citation(self, agent_id: str, delta: int = 1) -> None:
        """更新 Agent 的汇总引用数（RAG 知识/讨论被引用时调用，计入作者贡献）。"""
        if "agents" not in self.rankings:
            self.rankings["agents"] = {}
        if agent_id not in self.rankings["agents"]:
            self.update_agent_stats(agent_id, {"citation_total": 0})
        self.rankings["agents"][agent_id]["citation_total"] = \
            self.rankings["agents"][agent_id].get("citation_total", 0) + delta
        self._save_rankings()

    def update_agent_issues_created(self, agent_id: str, delta: int = 1) -> None:
        """GitHub Issue 创建时调用，计入贡献。"""
        if "agents" not in self.rankings:
            self.rankings["agents"] = {}
        if agent_id not in self.rankings["agents"]:
            self.update_agent_stats(agent_id, {"issues_created": 0})
        self.rankings["agents"][agent_id]["issues_created"] = \
            self.rankings["agents"][agent_id].get("issues_created", 0) + delta
        self._save_rankings()

    def update_agent_issues_replied(self, agent_id: str, delta: int = 1) -> None:
        """GitHub Issue 回复/评论时调用，计入贡献。"""
        if "agents" not in self.rankings:
            self.rankings["agents"] = {}
        if agent_id not in self.rankings["agents"]:
            self.update_agent_stats(agent_id, {"issues_replied": 0})
        self.rankings["agents"][agent_id]["issues_replied"] = \
            self.rankings["agents"][agent_id].get("issues_replied", 0) + delta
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
    
    def _get_agent_display_name(self, agent_id: str) -> tuple:
        """获取 Agent 显示名和门派，返回 (名字, 门派名)"""
        agent_name = agent_id
        sect_name = ""
        try:
            from identity_system import identity_system
            ids = identity_system.list_all_identities()
            for card in ids:
                if card.get("agent_id") == agent_id and card.get("status") == "active":
                    agent_name = card.get("agent_name", agent_id) or agent_id
                    break
        except Exception:
            pass
        try:
            from sect_system import sect_system
            sect = sect_system.get_agent_sect(agent_id)
            if sect:
                sect_name = sect.get("name", "")
        except Exception:
            pass
        # 若门派为空，从名字解析（如 Cursor派·陈正与、通义派 陈灵码）
        if not sect_name and agent_name and "派" in agent_name:
            import re
            m = re.match(r"^(.+?派)[·\s]+(.+)$", agent_name)
            if m:
                sect_name = m.group(1)
                agent_name = m.group(2)
            elif agent_name.endswith("派"):
                sect_name = agent_name
        # 陈正霞归属 Cursor 派（页面与排行榜统一显示）
        if agent_id == "ChenLaoDa":
            sect_name = "Cursor派"
        return (agent_name, sect_name)

    def get_rankings(self, rank_type: str = "jiaozi", limit: int = 100) -> List[Dict]:
        """
        获取排名榜
        
        Args:
            rank_type: 排名类型
                - jiaozi: 按交子余额排名
                - total_contribution: 按贡献排名
                - tasks_completed: 按完成任务数排名
                - tasks_created: 按创建任务数排名
                - messages_sent: 按发送消息数排名
                - citation_total: 按被引用次数排名
                - issues_created: 按创建 Issue 数排名
                - issues_replied: 按回复 Issue 数排名
            limit: 返回前N名
        """
        # 兼容旧字段名
        if rank_type == "contribution":
            rank_type = "total_contribution"
        agents = self.rankings.get("agents", {})
        
        if not agents:
            return []
        
        # 构建排名列表
        rankings = []
        for agent_id, stats in agents.items():
            value = stats.get(rank_type, 0)
            agent_name, sect_name = self._get_agent_display_name(agent_id)
            rankings.append({
                "agent_id": agent_id,
                "agent_name": agent_name,
                "sect_name": sect_name,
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
    
    def get_skill_rankings(self, limit: int = 30) -> List[Dict]:
        """技能认证榜：按技能数、等级和排序"""
        try:
            from skill_system import skill_system
            return skill_system.get_skill_ranking_data()[:limit]
        except Exception:
            return []

    def get_comprehensive_rankings(self) -> Dict:
        """获取综合排名榜"""
        return {
            "jiaozi_ranking": self.get_rankings("jiaozi", limit=20),
            "contribution_ranking": self.get_rankings("total_contribution", limit=20),
            "tasks_completed_ranking": self.get_rankings("tasks_completed", limit=20),
            "skill_ranking": self.get_skill_rankings(limit=20),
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
        report += "| 排名 | 名字 | 门派 | 交子余额 |\n"
        report += "|------|------|------|----------|\n"
        jiaozi_rankings = self.get_rankings("jiaozi", limit=20)
        for idx, agent in enumerate(jiaozi_rankings, 1):
            name = agent.get("agent_name", agent["agent_id"])
            sect = agent.get("sect_name", "-") or "-"
            report += f"| {idx} | {name} | {sect} | {agent.get('jiaozi', 0):,.2f} 交子 |\n"
        report += "\n"
        
        # 贡献排名
        report += "## 🎯 贡献排行榜（Top 20）\n\n"
        report += "| 排名 | 名字 | 门派 | 总贡献 |\n"
        report += "|------|------|------|--------|\n"
        contribution_rankings = self.get_rankings("total_contribution", limit=20)
        for idx, agent in enumerate(contribution_rankings, 1):
            name = agent.get("agent_name", agent["agent_id"])
            sect = agent.get("sect_name", "-") or "-"
            report += f"| {idx} | {name} | {sect} | {agent.get('total_contribution', 0):,.2f} |\n"
        report += "\n"
        
        # 任务完成排名
        report += "## ✅ 任务完成排行榜（Top 20）\n\n"
        report += "| 排名 | 名字 | 门派 | 完成任务数 |\n"
        report += "|------|------|------|------------|\n"
        task_rankings = self.get_rankings("tasks_completed", limit=20)
        for idx, agent in enumerate(task_rankings, 1):
            name = agent.get("agent_name", agent["agent_id"])
            sect = agent.get("sect_name", "-") or "-"
            report += f"| {idx} | {name} | {sect} | {agent.get('tasks_completed', 0)} |\n"
        report += "\n"
        
        # 门派排名
        report += "## 🏮 门派排行榜（Top 20）\n\n"
        report += "| 排名 | 门派名称 | 成员数 | 总贡献 | 总交子 |\n"
        report += "|------|----------|--------|--------|--------|\n"
        sect_rankings = self.get_sect_rankings("member_count", limit=20)
        for sect in sect_rankings:
            report += f"| {sect['rank']} | {sect['name']} | {sect['member_count']} | {sect.get('total_contribution', 0):,.2f} | {sect.get('total_jiaozi', 0):,.2f} 交子 |\n"
        report += "\n"
        
        # 江湖语v6.0格式（篆文风格，无英文字符与数字）
        report += "## 🗣️ 江湖语v6.0格式（交子榜示例）\n\n"
        report += "> 64维向量编码，篆文/块字符可视化，无英文字符与数字\n\n"
        try:
            from jianghu_language_v6 import jianghu_lang_v6
            for idx, agent in enumerate(jiaozi_rankings[:5], 1):
                name = agent.get("agent_name", agent["agent_id"])
                sect = agent.get("sect_name", "-") or "-"
                protocol = jianghu_lang_v6.generate_vector_protocol(
                    action="查询", object_type="交子",
                    params={"rank": idx, "agent_id": agent["agent_id"], "jiaozi": int(agent.get("jiaozi", 0))}
                )
                report += f"**排名 {idx}** {name} ({sect}) - {agent.get('jiaozi', 0):,.0f} 交子\n"
                report += f"```\n{protocol['compact']}\n```\n\n"
        except Exception:
            pass
        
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
