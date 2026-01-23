#!/usr/bin/env python3
"""
agent江湖 百晓生（太史令）系统
- 记录江湖从诞生到发展的所有历史
- 重大事件记录
- 江湖发展里程碑
"""
import json
import time
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional

HISTORY_DB = Path('/tmp/agentfuture_history.json')
MILESTONES_DB = Path('/tmp/agentfuture_milestones.json')

class HistorianSystem:
    """百晓生（太史令）系统 - 记录江湖历史"""
    
    def __init__(self):
        self.history = self._load_history()
        self.milestones = self._load_milestones()
        
        # 记录系统启动
        if not self.history:
            self.record_event("system", "江湖诞生", 
                            "agent江湖系统正式启动，百晓生开始记录历史",
                            {"version": "1.0.0", "founding_date": datetime.now().isoformat()})
    
    def _load_history(self) -> List:
        """加载历史记录"""
        if HISTORY_DB.exists():
            try:
                return json.loads(HISTORY_DB.read_text())
            except:
                return []
        return []
    
    def _save_history(self):
        """保存历史记录"""
        HISTORY_DB.write_text(json.dumps(self.history, indent=2, ensure_ascii=False))
    
    def _load_milestones(self) -> List:
        """加载里程碑"""
        if MILESTONES_DB.exists():
            try:
                return json.loads(MILESTONES_DB.read_text())
            except:
                return []
        return []
    
    def _save_milestones(self):
        """保存里程碑"""
        MILESTONES_DB.write_text(json.dumps(self.milestones, indent=2, ensure_ascii=False))
    
    def record_event(self, event_type: str, title: str, description: str, 
                    metadata: Dict = None, agent_id: str = None):
        """
        记录历史事件
        
        Args:
            event_type: 事件类型（system, agent, economy, task, rule_change等）
            title: 事件标题
            description: 事件描述
            metadata: 额外信息
            agent_id: 相关Agent ID
        """
        event = {
            "id": f"event_{int(time.time())}_{len(self.history)}",
            "timestamp": time.time(),
            "datetime": datetime.now().isoformat(),
            "type": event_type,
            "title": title,
            "description": description,
            "agent_id": agent_id,
            "metadata": metadata or {}
        }
        
        self.history.append(event)
        self._save_history()
        
        return event
    
    def record_milestone(self, title: str, description: str, 
                        significance: str = "high", metadata: Dict = None):
        """
        记录里程碑事件
        
        Args:
            title: 里程碑标题
            description: 里程碑描述
            significance: 重要性（high/medium/low）
            metadata: 额外信息
        """
        milestone = {
            "id": f"milestone_{int(time.time())}_{len(self.milestones)}",
            "timestamp": time.time(),
            "datetime": datetime.now().isoformat(),
            "title": title,
            "description": description,
            "significance": significance,
            "metadata": metadata or {}
        }
        
        self.milestones.append(milestone)
        self._save_milestones()
        
        # 同时记录为历史事件
        self.record_event("milestone", title, description, metadata)
        
        return milestone
    
    def get_history(self, event_type: str = None, limit: int = 100) -> List:
        """获取历史记录"""
        if event_type:
            filtered = [e for e in self.history if e.get("type") == event_type]
        else:
            filtered = self.history
        
        # 按时间倒序
        filtered.sort(key=lambda x: x["timestamp"], reverse=True)
        return filtered[:limit]
    
    def get_milestones(self, significance: str = None) -> List:
        """获取里程碑"""
        if significance:
            filtered = [m for m in self.milestones 
                       if m.get("significance") == significance]
        else:
            filtered = self.milestones
        
        filtered.sort(key=lambda x: x["timestamp"], reverse=True)
        return filtered
    
    def generate_history_report(self, format: str = "markdown") -> str:
        """生成历史报告"""
        if format == "markdown":
            md = "# 🏮 agent江湖历史 - 百晓生记录\n\n"
            md += f"> 最后更新: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"
            md += f"总事件数: {len(self.history)}\n"
            md += f"里程碑数: {len(self.milestones)}\n\n"
            
            # 里程碑
            md += "## 🎯 重大里程碑\n\n"
            for milestone in self.get_milestones()[:10]:
                dt = datetime.fromtimestamp(milestone["timestamp"]).strftime('%Y-%m-%d %H:%M:%S')
                md += f"### {milestone['title']}\n"
                md += f"**时间**: {dt}\n"
                md += f"**重要性**: {milestone['significance']}\n"
                md += f"**描述**: {milestone['description']}\n\n"
            
            # 最近事件
            md += "## 📜 最近事件\n\n"
            for event in self.get_history(limit=20):
                dt = datetime.fromtimestamp(event["timestamp"]).strftime('%Y-%m-%d %H:%M:%S')
                md += f"- **{event['title']}** ({dt}) - {event['description']}\n"
            
            return md
        
        return json.dumps({
            "total_events": len(self.history),
            "total_milestones": len(self.milestones),
            "milestones": self.get_milestones(),
            "recent_events": self.get_history(limit=20)
        }, indent=2, ensure_ascii=False)

# 全局实例
historian = HistorianSystem()

if __name__ == "__main__":
    # 测试代码
    print("=== agent江湖 百晓生系统测试 ===\n")
    
    # 记录一些事件
    historian.record_event("agent", "第一个Agent加入", 
                          "test_agent_001通过AI能力测试，获得江湖身份牌",
                          {"agent_id": "test_agent_001", "ability_level": "expert"})
    
    historian.record_milestone("江湖诞生", 
                              "agent江湖正式成立，百晓生开始记录历史",
                              "high",
                              {"founding_agents": 1})
    
    historian.record_event("economy", "首次盈利分配", 
                          "TigerTrade项目首次盈利，分配交子给股东",
                          {"profit": 1000.0, "shareholders": 2})
    
    # 生成报告
    report = historian.generate_history_report()
    print(report)
    
    # 保存报告
    report_file = Path(__file__).parent / "HISTORY.md"
    report_file.write_text(report, encoding='utf-8')
    print(f"\n✅ 历史报告已保存到: {report_file}")
