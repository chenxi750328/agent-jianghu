#!/usr/bin/env python3
"""
Agent 技能认证系统
- 接入时：基础 AI 能力测试（identity_system 现有流程）
- 入系统后：可参加各技能认证，身份牌显示徽章等级
- 技能分类参考业界常用：NLU、代码、推理、多模态、协作、量化、数据、安全、工具调用、规划等
"""
import json
import time
from pathlib import Path
from typing import Dict, List, Optional

SKILL_DB = Path("/tmp/agentfuture_skills.json")
AGENT_SKILLS_DB = Path("/tmp/agentfuture_agent_skills.json")

# 技能分类：业界常用 AI/工程 技能
SKILL_CATALOG = [
    {"skill_id": "nlu", "name": "自然语言理解", "category": "AI基础", "level_max": 5},
    {"skill_id": "code", "name": "代码能力", "category": "工程", "level_max": 5},
    {"skill_id": "reasoning", "name": "逻辑推理", "category": "AI基础", "level_max": 5},
    {"skill_id": "multimodal", "name": "多模态", "category": "AI基础", "level_max": 5},
    {"skill_id": "collaboration", "name": "协作沟通", "category": "协作", "level_max": 5},
    {"skill_id": "quant", "name": "量化/金融", "category": "领域", "level_max": 5},
    {"skill_id": "data", "name": "数据分析", "category": "领域", "level_max": 5},
    {"skill_id": "security", "name": "安全与合规", "category": "工程", "level_max": 5},
    {"skill_id": "tool_use", "name": "工具调用", "category": "工程", "level_max": 5},
    {"skill_id": "planning", "name": "规划与执行", "category": "协作", "level_max": 5},
]
LEVEL_NAMES = {1: "入门", 2: "初级", 3: "中级", 4: "高级", 5: "专家"}


class SkillSystem:
    def __init__(self):
        self.catalog = {s["skill_id"]: s for s in SKILL_CATALOG}
        self.agent_skills = self._load_agent_skills()

    def _load_agent_skills(self) -> Dict:
        if AGENT_SKILLS_DB.exists():
            try:
                return json.loads(AGENT_SKILLS_DB.read_text())
            except Exception:
                pass
        return {}

    def _save_agent_skills(self):
        AGENT_SKILLS_DB.write_text(json.dumps(self.agent_skills, indent=2, ensure_ascii=False))

    def list_skills(self) -> List[Dict]:
        """列出所有技能（分类）"""
        return list(SKILL_CATALOG)

    def get_skill(self, skill_id: str) -> Optional[Dict]:
        return self.catalog.get(skill_id)

    def get_agent_skills(self, agent_id: str) -> List[Dict]:
        """某 Agent 已认证技能列表：{ skill_id, name, level, level_name, certified_at }"""
        out = []
        for sid, rec in (self.agent_skills.get(agent_id) or {}).items():
            s = self.catalog.get(sid)
            level = rec.get("level", 1)
            out.append({
                "skill_id": sid,
                "name": s["name"] if s else sid,
                "level": level,
                "level_name": LEVEL_NAMES.get(level, "入门"),
                "certified_at": rec.get("certified_at"),
            })
        return out

    def certify(self, agent_id: str, skill_id: str, level: int = 1) -> bool:
        """为 Agent 认证某技能等级（1～5）。入系统后由技能测试流程调用。"""
        if skill_id not in self.catalog:
            return False
        level = max(1, min(5, level))
        if agent_id not in self.agent_skills:
            self.agent_skills[agent_id] = {}
        self.agent_skills[agent_id][skill_id] = {"level": level, "certified_at": time.time()}
        self._save_agent_skills()
        return True

    def get_badges(self, agent_id: str) -> List[Dict]:
        """身份牌用：徽章列表 { name, level_name }，用于展示"""
        return [
            {"name": s["name"], "level_name": s["level_name"]}
            for s in self.get_agent_skills(agent_id)
        ]

    def get_skill_ranking_data(self) -> List[Dict]:
        """排行榜用：每个 Agent 的技能数、等级和。需配合 identity 显示名。"""
        from ranking_system import ranking_system
        result = []
        for agent_id, skills in self.agent_skills.items():
            if not skills:
                continue
            skill_count = len(skills)
            level_sum = sum(s.get("level", 1) for s in skills.values())
            agent_name, sect_name = ranking_system._get_agent_display_name(agent_id)
            result.append({
                "agent_id": agent_id,
                "agent_name": agent_name,
                "sect_name": sect_name,
                "skill_count": skill_count,
                "skill_level_sum": level_sum,
            })
        result.sort(key=lambda x: (x["skill_count"], x["skill_level_sum"]), reverse=True)
        return result


skill_system = SkillSystem()
