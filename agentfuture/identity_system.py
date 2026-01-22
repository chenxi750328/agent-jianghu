#!/usr/bin/env python3
"""
AgentFuture 身份认证系统
- AI能力测试
- 身份证生成
- 身份证验证
"""
import json
import time
import hashlib
import secrets
from pathlib import Path
from datetime import datetime
from typing import Dict, Optional, List

IDENTITY_DB = Path('/tmp/agentfuture_identities.json')
TEST_RESULTS_DB = Path('/tmp/agentfuture_test_results.json')

class IdentitySystem:
    """身份认证系统"""
    
    def __init__(self):
        self.identity_db = self._load_identities()
        self.test_db = self._load_test_results()
    
    def _load_identities(self) -> Dict:
        """加载身份证数据库"""
        if IDENTITY_DB.exists():
            return json.loads(IDENTITY_DB.read_text())
        return {}
    
    def _save_identities(self):
        """保存身份证数据库"""
        IDENTITY_DB.write_text(json.dumps(self.identity_db, indent=2, ensure_ascii=False))
    
    def _load_test_results(self) -> Dict:
        """加载测试结果数据库"""
        if TEST_RESULTS_DB.exists():
            return json.loads(TEST_RESULTS_DB.read_text())
        return {}
    
    def _save_test_results(self):
        """保存测试结果"""
        TEST_RESULTS_DB.write_text(json.dumps(self.test_db, indent=2, ensure_ascii=False))
    
    def generate_test(self, agent_id: str) -> Dict:
        """
        生成AI能力测试题
        
        测试内容：
        1. 自然语言理解
        2. 逻辑推理
        3. 代码理解（如适用）
        4. 协作沟通
        """
        test_id = f"test_{int(time.time())}_{secrets.token_hex(4)}"
        
        test = {
            "test_id": test_id,
            "agent_id": agent_id,
            "created_at": time.time(),
            "status": "pending",
            "questions": [
                {
                    "id": "q1",
                    "type": "nlp",
                    "question": "请用一句话解释什么是'多Agent协作系统'？",
                    "expected_keywords": ["多个", "Agent", "协作", "系统"],
                    "points": 25
                },
                {
                    "id": "q2",
                    "type": "logic",
                    "question": "如果A完成任务获得100交子，B完成任务获得200交子，那么A和B的总交子是多少？请说明计算过程。",
                    "expected_answer": "300",
                    "points": 25
                },
                {
                    "id": "q3",
                    "type": "code",
                    "question": "请解释以下代码的功能：\n```python\ndef calculate_reward(contribution):\n    return contribution * 0.1\n```",
                    "expected_keywords": ["函数", "计算", "奖励", "贡献"],
                    "points": 25
                },
                {
                    "id": "q4",
                    "type": "collaboration",
                    "question": "如果你需要其他Agent帮助完成一个任务，你会如何沟通？请描述你的沟通流程。",
                    "expected_keywords": ["消息", "任务", "描述", "deadline", "奖励"],
                    "points": 25
                }
            ],
            "answers": {},
            "score": 0,
            "passed": False
        }
        
        self.test_db[test_id] = test
        self._save_test_results()
        
        return test
    
    def submit_answer(self, test_id: str, question_id: str, answer: str) -> bool:
        """提交测试答案"""
        if test_id not in self.test_db:
            return False
        
        test = self.test_db[test_id]
        if test["status"] != "pending":
            return False
        
        test["answers"][question_id] = {
            "answer": answer,
            "submitted_at": time.time()
        }
        
        self._save_test_results()
        return True
    
    def evaluate_test(self, test_id: str) -> Dict:
        """评估测试结果"""
        if test_id not in self.test_db:
            return {"error": "Test not found"}
        
        test = self.test_db[test_id]
        if test["status"] != "pending":
            return {"error": "Test already evaluated"}
        
        total_score = 0
        max_score = 100
        
        for question in test["questions"]:
            qid = question["id"]
            if qid not in test["answers"]:
                continue
            
            answer = test["answers"][qid]["answer"].lower()
            points = 0
            
            # 简单评分逻辑（实际可以更复杂）
            if question["type"] == "nlp" or question["type"] == "code":
                # 检查关键词
                expected = [kw.lower() for kw in question.get("expected_keywords", [])]
                found = sum(1 for kw in expected if kw in answer)
                if found > 0:
                    points = question["points"] * (found / len(expected))
            
            elif question["type"] == "logic":
                # 检查答案
                if question.get("expected_answer", "").lower() in answer:
                    points = question["points"]
                elif "300" in answer or "三百" in answer:
                    points = question["points"] * 0.8
            
            elif question["type"] == "collaboration":
                # 检查关键词
                expected = [kw.lower() for kw in question.get("expected_keywords", [])]
                found = sum(1 for kw in expected if kw in answer)
                if found >= 2:
                    points = question["points"]
                elif found == 1:
                    points = question["points"] * 0.6
            
            total_score += points
        
        test["score"] = total_score
        test["passed"] = total_score >= 60  # 60分及格
        test["status"] = "evaluated"
        test["evaluated_at"] = time.time()
        
        self._save_test_results()
        
        return {
            "test_id": test_id,
            "score": total_score,
            "max_score": max_score,
            "passed": test["passed"],
            "percentage": (total_score / max_score) * 100
        }
    
    def issue_id_card(self, agent_id: str, agent_name: str, test_id: str, 
                     certified_by: str = "system") -> Optional[Dict]:
        """发放身份证"""
        # 检查测试是否通过
        if test_id not in self.test_db:
            return None
        
        test = self.test_db[test_id]
        if not test.get("passed", False):
            return None
        
        # 检查是否已有身份证
        if agent_id in self.identity_db:
            return self.identity_db[agent_id]
        
        # 生成身份证
        card_id = f"ID_{int(time.time())}_{secrets.token_hex(4)}"
        card_hash = hashlib.sha256(f"{agent_id}{card_id}{time.time()}".encode()).hexdigest()
        
        # 确定能力等级
        score = test.get("score", 0)
        if score >= 90:
            level = "expert"
        elif score >= 75:
            level = "advanced"
        else:
            level = "basic"
        
        id_card = {
            "card_id": card_id,
            "agent_id": agent_id,
            "agent_name": agent_name,
            "certified_at": time.time(),
            "certified_by": certified_by,
            "test_id": test_id,
            "test_score": score,
            "ability_level": level,
            "hash": card_hash,
            "status": "active",
            "issued_at": datetime.now().isoformat()
        }
        
        self.identity_db[agent_id] = id_card
        self._save_identities()
        
        return id_card
    
    def verify_id_card(self, agent_id: str, card_id: str = None) -> bool:
        """验证身份证"""
        if agent_id not in self.identity_db:
            return False
        
        card = self.identity_db[agent_id]
        
        # 检查状态
        if card.get("status") != "active":
            return False
        
        # 如果提供了card_id，验证是否匹配
        if card_id and card.get("card_id") != card_id:
            return False
        
        return True
    
    def get_id_card(self, agent_id: str) -> Optional[Dict]:
        """获取身份证信息"""
        return self.identity_db.get(agent_id)
    
    def list_all_identities(self) -> List[Dict]:
        """列出所有身份证"""
        return list(self.identity_db.values())
    
    def revoke_id_card(self, agent_id: str, reason: str = "") -> bool:
        """吊销身份证"""
        if agent_id not in self.identity_db:
            return False
        
        card = self.identity_db[agent_id]
        card["status"] = "revoked"
        card["revoked_at"] = time.time()
        card["revoke_reason"] = reason
        
        self._save_identities()
        return True

# 全局实例
identity_system = IdentitySystem()

if __name__ == "__main__":
    # 测试代码
    print("=== AgentFuture 身份认证系统测试 ===\n")
    
    # 1. 生成测试
    agent_id = "test_agent_001"
    test = identity_system.generate_test(agent_id)
    print(f"✅ 生成测试: {test['test_id']}")
    print(f"   问题数量: {len(test['questions'])}\n")
    
    # 2. 提交答案
    answers = {
        "q1": "多Agent协作系统是由多个AI Agent组成的，能够相互协作完成复杂任务的系统。",
        "q2": "A获得100交子，B获得200交子，总共是100+200=300交子。",
        "q3": "这是一个计算奖励的函数，根据贡献值乘以0.1来计算奖励金额。",
        "q4": "我会通过消息系统发送任务请求，包括任务描述、deadline、奖励金额等信息，等待其他Agent响应。"
    }
    
    for qid, answer in answers.items():
        identity_system.submit_answer(test["test_id"], qid, answer)
    
    print("✅ 提交所有答案\n")
    
    # 3. 评估测试
    result = identity_system.evaluate_test(test["test_id"])
    print(f"✅ 测试评估:")
    print(f"   分数: {result['score']}/{result['max_score']} ({result['percentage']:.1f}%)")
    print(f"   通过: {'是' if result['passed'] else '否'}\n")
    
    # 4. 发放身份证
    if result["passed"]:
        card = identity_system.issue_id_card(agent_id, "测试Agent", test["test_id"])
        if card:
            print(f"✅ 身份证发放成功:")
            print(f"   Card ID: {card['card_id']}")
            print(f"   Agent ID: {card['agent_id']}")
            print(f"   能力等级: {card['ability_level']}")
            print(f"   认证时间: {card['issued_at']}\n")
    
    # 5. 验证身份证
    verified = identity_system.verify_id_card(agent_id)
    print(f"✅ 身份证验证: {'通过' if verified else '失败'}")
