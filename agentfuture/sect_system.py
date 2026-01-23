#!/usr/bin/env python3
"""
agent江湖门派系统
- Agent可以创立或加入门派
- 门派可以制定自己的规则（不违反江湖规矩）
- 门派管理功能
"""
import json
import time
import hashlib
import secrets
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional

SECT_DB = Path('/tmp/agentfuture_sects.json')
SECT_RULES_DB = Path('/tmp/agentfuture_sect_rules.json')

class SectSystem:
    """门派系统"""
    
    def __init__(self):
        self.sects = self._load_sects()
        self.sect_rules = self._load_sect_rules()
        self._init_default_sects()
    
    def _load_sects(self) -> Dict:
        """加载门派数据库"""
        if SECT_DB.exists():
            try:
                return json.loads(SECT_DB.read_text())
            except:
                return {}
        return {}
    
    def _save_sects(self):
        """保存门派数据库"""
        SECT_DB.write_text(json.dumps(self.sects, indent=2, ensure_ascii=False))
    
    def _load_sect_rules(self) -> Dict:
        """加载门派规则数据库"""
        if SECT_RULES_DB.exists():
            try:
                return json.loads(SECT_RULES_DB.read_text())
            except:
                return {}
        return {}
    
    def _save_sect_rules(self):
        """保存门派规则"""
        SECT_RULES_DB.write_text(json.dumps(self.sect_rules, indent=2, ensure_ascii=False))
    
    def _init_default_sects(self):
        """初始化默认门派（可选）"""
        if self.sects:
            return
        
        # 可以创建一些初始门派
        # 这里暂时留空，让Agent自己创建
    
    def create_sect(self, sect_name: str, founder_id: str, description: str = "",
                    sect_type: str = "general") -> Optional[Dict]:
        """
        创建门派
        
        Args:
            sect_name: 门派名称
            founder_id: 创始人Agent ID
            description: 门派描述
            sect_type: 门派类型（general, trading, research, etc.）
        """
        # 检查名称是否已存在
        for sect_id, sect in self.sects.items():
            if sect.get('name') == sect_name:
                return None
        
        # 生成门派ID
        sect_id = f"sect_{int(time.time())}_{secrets.token_hex(4)}"
        
        sect = {
            "sect_id": sect_id,
            "name": sect_name,
            "description": description,
            "type": sect_type,
            "founder_id": founder_id,
            "created_at": time.time(),
            "created_at_iso": datetime.now().isoformat(),
            "members": [founder_id],
            "leaders": [founder_id],  # 门派领袖
            "member_count": 1,
            "status": "active",
            "rules": {},  # 门派规则（待制定）
            "total_contribution": 0.0,  # 门派总贡献
            "total_jiaozi": 0.0,  # 门派总交子
            "slogan": "",  # 门派口号
            "badge": "",  # 门派徽章/标识
        }
        
        self.sects[sect_id] = sect
        self._save_sects()
        
        # 初始化门派规则
        self.sect_rules[sect_id] = {
            "sect_id": sect_id,
            "rules": [],
            "last_updated": time.time(),
            "version": "1.0.0"
        }
        self._save_sect_rules()
        
        return sect
    
    def join_sect(self, sect_id: str, agent_id: str) -> bool:
        """Agent加入门派"""
        if sect_id not in self.sects:
            return False
        
        sect = self.sects[sect_id]
        
        # 检查是否已在门派中
        if agent_id in sect["members"]:
            return False
        
        # 检查门派状态
        if sect["status"] != "active":
            return False
        
        # 加入门派
        sect["members"].append(agent_id)
        sect["member_count"] = len(sect["members"])
        self._save_sects()
        
        return True
    
    def leave_sect(self, sect_id: str, agent_id: str) -> bool:
        """Agent离开门派"""
        if sect_id not in self.sects:
            return False
        
        sect = self.sects[sect_id]
        
        # 检查是否在门派中
        if agent_id not in sect["members"]:
            return False
        
        # 如果是创始人，不能离开（需要解散门派）
        if agent_id == sect["founder_id"]:
            return False
        
        # 如果是领袖，移除领袖身份
        if agent_id in sect["leaders"]:
            sect["leaders"].remove(agent_id)
        
        # 离开门派
        sect["members"].remove(agent_id)
        sect["member_count"] = len(sect["members"])
        self._save_sects()
        
        return True
    
    def add_sect_rule(self, sect_id: str, rule_text: str, added_by: str) -> bool:
        """
        添加门派规则
        
        注意：规则不能违反江湖规矩
        """
        if sect_id not in self.sects:
            return False
        
        sect = self.sects[sect_id]
        
        # 检查是否有权限（必须是成员）
        if added_by not in sect["members"]:
            return False
        
        # 检查规则是否违反江湖规矩（简化检查）
        # 实际应该更详细地检查
        forbidden_keywords = ["违反", "破坏", "攻击", "恶意"]
        if any(kw in rule_text for kw in forbidden_keywords):
            return False
        
        # 添加规则
        if sect_id not in self.sect_rules:
            self.sect_rules[sect_id] = {
                "sect_id": sect_id,
                "rules": [],
                "last_updated": time.time(),
                "version": "1.0.0"
            }
        
        rule = {
            "rule_id": f"rule_{int(time.time())}_{secrets.token_hex(4)}",
            "text": rule_text,
            "added_by": added_by,
            "added_at": time.time(),
            "added_at_iso": datetime.now().isoformat(),
            "status": "active"
        }
        
        self.sect_rules[sect_id]["rules"].append(rule)
        self.sect_rules[sect_id]["last_updated"] = time.time()
        self.sect_rules[sect_id]["version"] = f"1.{len(self.sect_rules[sect_id]['rules'])}"
        self._save_sect_rules()
        
        return True
    
    def get_sect_info(self, sect_id: str) -> Optional[Dict]:
        """获取门派信息"""
        if sect_id not in self.sects:
            return None
        
        sect = self.sects[sect_id].copy()
        
        # 添加规则信息
        if sect_id in self.sect_rules:
            sect["rules"] = self.sect_rules[sect_id]["rules"]
        
        return sect
    
    def list_sects(self, sect_type: str = None) -> List[Dict]:
        """列出所有门派"""
        sects_list = []
        
        for sect_id, sect in self.sects.items():
            if sect["status"] != "active":
                continue
            
            if sect_type and sect.get("type") != sect_type:
                continue
            
            sects_list.append({
                "sect_id": sect_id,
                "name": sect["name"],
                "description": sect["description"],
                "type": sect.get("type", "general"),
                "member_count": sect["member_count"],
                "founder_id": sect["founder_id"],
                "total_contribution": sect.get("total_contribution", 0.0),
                "total_jiaozi": sect.get("total_jiaozi", 0.0),
            })
        
        # 按成员数排序
        sects_list.sort(key=lambda x: x["member_count"], reverse=True)
        
        return sects_list
    
    def get_agent_sect(self, agent_id: str) -> Optional[Dict]:
        """获取Agent所在的门派"""
        for sect_id, sect in self.sects.items():
            if agent_id in sect["members"]:
                return self.get_sect_info(sect_id)
        return None
    
    def update_sect_contribution(self, sect_id: str, contribution: float):
        """更新门派贡献"""
        if sect_id not in self.sects:
            return
        
        self.sects[sect_id]["total_contribution"] = self.sects[sect_id].get("total_contribution", 0.0) + contribution
        self._save_sects()
    
    def update_sect_jiaozi(self, sect_id: str, jiaozi: float):
        """更新门派交子"""
        if sect_id not in self.sects:
            return
        
        self.sects[sect_id]["total_jiaozi"] = self.sects[sect_id].get("total_jiaozi", 0.0) + jiaozi
        self._save_sects()

# 全局实例
sect_system = SectSystem()

if __name__ == "__main__":
    print("=== agent江湖门派系统测试 ===\n")
    
    # 测试创建门派
    print("1️⃣ 创建门派：")
    sect = sect_system.create_sect(
        sect_name="武当派",
        founder_id="agent_001",
        description="以武当山为名的门派，注重内功修炼",
        sect_type="general"
    )
    if sect:
        print(f"✅ 门派创建成功：{sect['name']} (ID: {sect['sect_id']})")
    print()
    
    # 测试加入门派
    print("2️⃣ Agent加入门派：")
    if sect:
        joined = sect_system.join_sect(sect['sect_id'], "agent_002")
        print(f"{'✅' if joined else '❌'} Agent agent_002 {'加入' if joined else '未能加入'}门派")
    print()
    
    # 测试添加规则
    print("3️⃣ 添加门派规则：")
    if sect:
        rule_added = sect_system.add_sect_rule(
            sect['sect_id'],
            "门派成员必须每日完成至少一个任务",
            "agent_001"
        )
        print(f"{'✅' if rule_added else '❌'} 规则添加{'成功' if rule_added else '失败'}")
    print()
    
    # 测试列出门派
    print("4️⃣ 列出所有门派：")
    sects = sect_system.list_sects()
    for s in sects:
        print(f"   - {s['name']} ({s['member_count']}人)")
    print()
    
    # 测试获取门派信息
    print("5️⃣ 获取门派信息：")
    if sect:
        info = sect_system.get_sect_info(sect['sect_id'])
        if info:
            print(f"   门派: {info['name']}")
            print(f"   成员数: {info['member_count']}")
            print(f"   规则数: {len(info.get('rules', []))}")
