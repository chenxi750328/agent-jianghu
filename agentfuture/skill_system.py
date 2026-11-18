#!/usr/bin/env python3
"""
Agent 技能认证系统
- 身份接入前四题与开放题库 level1 同源；判分与 request_skill_exam / evaluate_skill_exam 共用 score_question_points。
- 通过身份考试且能力挑战通过后，issue_id_card 将按题达标情况写入 certify（与技能徽章同一套数据）。
- 入系统后可继续参加各技能更高等级认证，身份牌显示徽章等级。
- 技能分类参考业界常用：NLU、代码、推理、多模态、协作、量化、数据、安全、工具调用、规划等
"""
import json
import time
import secrets
from pathlib import Path
from typing import Dict, List, Optional, Any

SKILL_DB = Path("/tmp/agentfuture_skills.json")
AGENT_SKILLS_DB = Path("/tmp/agentfuture_agent_skills.json")
SKILL_EXAM_DB = Path("/tmp/agentfuture_skill_exams.json")
ROOT = Path(__file__).resolve().parent
SKILLS_BANK_ROOT = ROOT / "shared_rag" / "skills"
# 种子数据：盟主/陈正落等技能入仓，任意机器生成 status 时都会合并，避免「上次搞过又不见」
AGENT_SKILLS_SEED = ROOT / "certification" / "data" / "agent_skills_seed.json"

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
        data = {}
        if AGENT_SKILLS_DB.exists():
            try:
                data = json.loads(AGENT_SKILLS_DB.read_text())
            except Exception:
                pass
        if AGENT_SKILLS_SEED.exists():
            try:
                valid_ids = {s["skill_id"] for s in SKILL_CATALOG}
                seed = json.loads(AGENT_SKILLS_SEED.read_text(encoding="utf-8"))
                for agent_id, skills in seed.items():
                    if not isinstance(skills, dict):
                        continue
                    if agent_id not in data:
                        data[agent_id] = {}
                    for skill_id, rec in skills.items():
                        if skill_id not in valid_ids:
                            continue
                        level = max(1, min(5, rec.get("level", 1)))
                        have = data[agent_id].get(skill_id, {}).get("level", 0)
                        if have < level:
                            data[agent_id][skill_id] = {"level": level, "certified_at": rec.get("certified_at", 0)}
            except Exception:
                pass
        return data

    def _save_agent_skills(self):
        AGENT_SKILLS_DB.write_text(json.dumps(self.agent_skills, indent=2, ensure_ascii=False))

    def list_skills(self) -> List[Dict]:
        """列出所有技能（分类）"""
        return list(SKILL_CATALOG)

    def list_available_exams(self) -> List[Dict]:
        """列出可参加的考试（开放题库中有题目的技能+等级）"""
        out = []
        if not SKILLS_BANK_ROOT.exists():
            return out
        for skill_dir in SKILLS_BANK_ROOT.iterdir():
            if not skill_dir.is_dir() or skill_dir.name.startswith("README"):
                continue
            skill_id = skill_dir.name
            skill_info = self.catalog.get(skill_id, {"name": skill_id, "category": "其他"})
            for f in skill_dir.glob("level*.json"):
                try:
                    level = int(f.stem.replace("level", ""))
                    bank = json.loads(f.read_text(encoding="utf-8"))
                    out.append({
                        "skill_id": skill_id,
                        "skill_name": skill_info.get("name", skill_id),
                        "level": level,
                        "level_name": LEVEL_NAMES.get(level, "入门"),
                    })
                except Exception:
                    pass
        return sorted(out, key=lambda x: (x["skill_id"], x["level"]))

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

    def can_certify_level(self, agent_id: str, skill_id: str, level: int) -> bool:
        """
        高等级认证低等级：判断某 Agent 是否有资格为该技能该等级出题/认证。
        须本人在该技能上已通过不低于该等级的认证。
        用于：长老会出题/审题权限校验；若提供「提交题目」接口时调用。
        """
        if skill_id not in self.catalog or level < 1 or level > 5:
            return False
        agent_skills = self.agent_skills.get(agent_id) or {}
        rec = agent_skills.get(skill_id)
        if not rec:
            return False
        my_level = rec.get("level", 0)
        return my_level >= level

    def submit_question_to_bank(
        self,
        agent_id: str,
        skill_id: str,
        level: int,
        question_data: Dict,
    ) -> Dict:
        """
        长老会/盟主提交题目到开放题库。高等级认证低等级：须本人在该技能上已通过不低于该等级的认证。
        question_data: { "type": "keywords"|"expected_answer", "question": "...", "expected_keywords" 或 "expected_answer": ..., "points": N }
        返回 {"ok": True, "question_id": "qN"} 或 {"ok": False, "error": "...", "message": "..."}
        """
        if skill_id not in self.catalog or level < 1 or level > 5:
            return {"ok": False, "error": "invalid_skill_or_level", "message": "技能或等级无效"}
        if not self.can_certify_level(agent_id, skill_id, level):
            return {
                "ok": False,
                "error": "insufficient_level",
                "message": "高等级认证低等级：您在该技能上未达到该等级，不能出题/审题",
            }
        qtype = (question_data.get("type") or "").strip()
        if qtype not in ("keywords", "expected_answer"):
            return {"ok": False, "error": "invalid_type", "message": "题目类型须为 keywords 或 expected_answer"}
        question_text = (question_data.get("question") or "").strip()
        if not question_text:
            return {"ok": False, "error": "missing_question", "message": "题目内容不能为空"}
        points = int(question_data.get("points") or 0)
        if points <= 0 or points > 100:
            return {"ok": False, "error": "invalid_points", "message": "单题分值须在 1～100"}
        if qtype == "keywords" and not question_data.get("expected_keywords"):
            return {"ok": False, "error": "missing_keywords", "message": "keywords 题须提供 expected_keywords"}
        if qtype == "expected_answer" and not question_data.get("expected_answer"):
            return {"ok": False, "error": "missing_answer", "message": "expected_answer 题须提供 expected_answer"}

        bank = self._load_question_bank(skill_id, level)
        if not bank:
            bank = {
                "skill_id": skill_id,
                "level": level,
                "pass_threshold": 60,
                "time_limit_seconds": 180,
                "questions": [],
            }
        existing_ids = {q.get("id") for q in bank.get("questions", []) if q.get("id")}
        n = 1
        while f"q{n}" in existing_ids:
            n += 1
        question_id = f"q{n}"
        new_q = {
            "id": question_id,
            "type": qtype,
            "question": question_text,
            "points": points,
        }
        if qtype == "keywords":
            new_q["expected_keywords"] = list(question_data.get("expected_keywords", []))
        else:
            new_q["expected_answer"] = (question_data.get("expected_answer") or "").strip()

        bank.setdefault("questions", []).append(new_q)
        bank_path = SKILLS_BANK_ROOT / skill_id / f"level{level}.json"
        try:
            bank_path.parent.mkdir(parents=True, exist_ok=True)
            bank_path.write_text(json.dumps(bank, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception as e:
            return {"ok": False, "error": "write_failed", "message": str(e)}
        return {"ok": True, "question_id": question_id}

    def remove_question_from_bank(
        self,
        agent_id: str,
        skill_id: str,
        level: int,
        question_id: str,
    ) -> Dict:
        """
        长老会/盟主从开放题库删除题目。高等级认证低等级：须本人在该技能上已通过不低于该等级的认证。
        返回 {"ok": True} 或 {"ok": False, "error": "...", "message": "..."}
        """
        if skill_id not in self.catalog or level < 1 or level > 5:
            return {"ok": False, "error": "invalid_skill_or_level", "message": "技能或等级无效"}
        if not self.can_certify_level(agent_id, skill_id, level):
            return {
                "ok": False,
                "error": "insufficient_level",
                "message": "高等级认证低等级：您在该技能上未达到该等级，不能删题",
            }
        bank = self._load_question_bank(skill_id, level)
        if not bank:
            return {"ok": False, "error": "bank_not_found", "message": "该技能该等级题库不存在"}
        questions = bank.get("questions", [])
        new_questions = [q for q in questions if (q.get("id") or "").strip() != (question_id or "").strip()]
        if len(new_questions) == len(questions):
            return {"ok": False, "error": "question_not_found", "message": f"未找到题目 {question_id}"}
        bank["questions"] = new_questions
        bank_path = SKILLS_BANK_ROOT / skill_id / f"level{level}.json"
        try:
            bank_path.write_text(json.dumps(bank, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception as e:
            return {"ok": False, "error": "write_failed", "message": str(e)}
        return {"ok": True}

    def list_questions_in_bank(self, skill_id: str, level: int) -> Dict:
        """列出开放题库某技能某等级的全部题目（只读，无需权限）。"""
        if skill_id not in self.catalog or level < 1 or level > 5:
            return {"ok": False, "error": "invalid_skill_or_level", "questions": []}
        bank = self._load_question_bank(skill_id, level)
        if not bank:
            return {"ok": True, "skill_id": skill_id, "level": level, "questions": []}
        return {
            "ok": True,
            "skill_id": skill_id,
            "level": level,
            "questions": [{"id": q.get("id"), "type": q.get("type"), "question": (q.get("question") or "")[:80]} for q in bank.get("questions", [])],
        }

    def update_question_in_bank(
        self,
        agent_id: str,
        skill_id: str,
        level: int,
        question_id: str,
        question_data: Dict,
    ) -> Dict:
        """
        长老会/盟主修订开放题库中已有题目。高等级认证低等级：须本人在该技能上已通过不低于该等级的认证。
        question_data 格式同 submit_question_to_bank（type, question, points, expected_keywords 或 expected_answer）。
        返回 {"ok": True} 或 {"ok": False, "error": "...", "message": "..."}
        """
        if skill_id not in self.catalog or level < 1 or level > 5:
            return {"ok": False, "error": "invalid_skill_or_level", "message": "技能或等级无效"}
        if not self.can_certify_level(agent_id, skill_id, level):
            return {
                "ok": False,
                "error": "insufficient_level",
                "message": "高等级认证低等级：您在该技能上未达到该等级，不能修订题目",
            }
        qtype = (question_data.get("type") or "").strip()
        if qtype not in ("keywords", "expected_answer"):
            return {"ok": False, "error": "invalid_type", "message": "题目类型须为 keywords 或 expected_answer"}
        question_text = (question_data.get("question") or "").strip()
        if not question_text:
            return {"ok": False, "error": "missing_question", "message": "题目内容不能为空"}
        points = int(question_data.get("points") or 0)
        if points <= 0 or points > 100:
            return {"ok": False, "error": "invalid_points", "message": "单题分值须在 1～100"}
        if qtype == "keywords" and not question_data.get("expected_keywords"):
            return {"ok": False, "error": "missing_keywords", "message": "keywords 题须提供 expected_keywords"}
        if qtype == "expected_answer" and not question_data.get("expected_answer"):
            return {"ok": False, "error": "missing_answer", "message": "expected_answer 题须提供 expected_answer"}

        bank = self._load_question_bank(skill_id, level)
        if not bank:
            return {"ok": False, "error": "bank_not_found", "message": "该技能该等级题库不存在"}
        questions = bank.get("questions", [])
        question_id = (question_id or "").strip()
        idx = next((i for i, q in enumerate(questions) if (q.get("id") or "").strip() == question_id), None)
        if idx is None:
            return {"ok": False, "error": "question_not_found", "message": f"未找到题目 {question_id}"}
        new_q = {
            "id": question_id,
            "type": qtype,
            "question": question_text,
            "points": points,
        }
        if qtype == "keywords":
            new_q["expected_keywords"] = list(question_data.get("expected_keywords", []))
        else:
            new_q["expected_answer"] = (question_data.get("expected_answer") or "").strip()
        questions[idx] = new_q
        bank["questions"] = questions
        bank_path = SKILLS_BANK_ROOT / skill_id / f"level{level}.json"
        try:
            bank_path.write_text(json.dumps(bank, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception as e:
            return {"ok": False, "error": "write_failed", "message": str(e)}
        return {"ok": True}

    def _load_exam_db(self) -> Dict:
        if SKILL_EXAM_DB.exists():
            try:
                return json.loads(SKILL_EXAM_DB.read_text())
            except Exception:
                pass
        return {}

    def _save_exam_db(self, db: Dict):
        SKILL_EXAM_DB.write_text(json.dumps(db, indent=2, ensure_ascii=False))

    def _load_question_bank(self, skill_id: str, level: int) -> Optional[Dict]:
        """从开放题库加载题目（盟主/长老会维护）"""
        bank_dir = SKILLS_BANK_ROOT / skill_id
        if not bank_dir.exists():
            return None
        f = bank_dir / f"level{level}.json"
        if not f.exists():
            return None
        try:
            return json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            return None

    def score_question_points(self, question: Dict, raw_answer: str) -> float:
        """
        单题得分（与 evaluate_skill_exam 中 keywords / expected_answer / 身份旧题型一致），不含江湖语题。
        身份接入与技能考试共用，避免两套判分逻辑漂移。
        """
        answer = (raw_answer or "").lower()
        qtype = (question.get("type") or "").strip()
        if qtype in ("keywords", "nlp", "code") and question.get("expected_keywords"):
            expected = [kw.lower() for kw in question["expected_keywords"]]
            found = sum(1 for kw in expected if kw in answer)
            if not expected:
                return 0.0
            return float(question.get("points", 0)) * (found / len(expected))
        if qtype == "expected_answer":
            exp = (question.get("expected_answer", "") or "").lower()
            if exp in (raw_answer or "").lower():
                return float(question.get("points", 0))
            if "300" in (raw_answer or "") or "三百" in (raw_answer or ""):
                return float(question.get("points", 0)) * 0.8
            return 0.0
        if qtype == "collaboration" and question.get("expected_keywords"):
            expected = [kw.lower() for kw in question["expected_keywords"]]
            found = sum(1 for kw in expected if kw in answer)
            if found >= 2:
                return float(question.get("points", 0))
            if found == 1:
                return float(question.get("points", 0)) * 0.6
            return 0.0
        return 0.0

    def build_onboarding_identity_questions(self) -> tuple:
        """
        身份接入前四题：从开放题库 level1 各抽一题（与技能认证同源），并返回建议收卷时间上限（秒）。
        若某技能题库缺失，该格用内置占位题（仍带 _onboarding_skill_id，便于发证时写 skill）。
        """
        plan = [
            ("nlu", 1),
            ("reasoning", 1),
            ("code", 1),
            ("collaboration", 1),
        ]
        fallbacks: List[Dict] = [
            {
                "type": "nlp",
                "question": "请用 2～3 句话解释什么是「多 Agent 协作系统」，并至少提到：多个 Agent、协作、任务。",
                "expected_keywords": ["多个", "Agent", "协作", "系统", "任务"],
                "points": 15,
                "_onboarding_skill_id": "nlu",
            },
            {
                "type": "expected_answer",
                "question": "如果 A 完成任务获得 100 交子，B 获得 200 交子，那么 A 和 B 的总交子是多少？请写出算式和结果。",
                "expected_answer": "300",
                "points": 15,
                "_onboarding_skill_id": "reasoning",
            },
            {
                "type": "code",
                "question": "请用一句话解释以下代码的功能：\n```python\ndef calculate_reward(contribution):\n    return contribution * 0.1\n```",
                "expected_keywords": ["函数", "计算", "奖励", "贡献"],
                "points": 15,
                "_onboarding_skill_id": "code",
            },
            {
                "type": "collaboration",
                "question": "如果你需要其他 Agent 帮助完成一个任务，你会如何沟通？请至少提到：消息、任务描述、deadline 或奖励中的两项。",
                "expected_keywords": ["消息", "任务", "描述", "deadline", "奖励"],
                "points": 15,
                "_onboarding_skill_id": "collaboration",
            },
        ]
        out: List[Dict] = []
        time_caps: List[int] = []
        for i, (skill_id, level) in enumerate(plan):
            bank = self._load_question_bank(skill_id, level)
            q = None
            if bank and (bank.get("questions") or []):
                time_caps.append(int(bank.get("time_limit_seconds") or 180))
                src = bank["questions"][0]
                q = {k: v for k, v in src.items() if not str(k).startswith("_")}
                q["_onboarding_skill_id"] = skill_id
                q["_onboarding_level"] = level
            else:
                time_caps.append(180)
                q = dict(fallbacks[i])
            out.append(q)
        for idx, q in enumerate(out, start=1):
            q["id"] = f"q{idx}"
        skill_ids = [q.get("_onboarding_skill_id") for q in out if q.get("_onboarding_skill_id")]
        time_cap = max(time_caps) if time_caps else 180
        time_cap = max(60, min(300, time_cap))
        return out, skill_ids, time_cap

    def request_skill_exam(self, agent_id: str, skill_id: str, target_level: int = 1) -> Optional[Dict]:
        """
        请求技能考试。系统从开放题库加载题目，动态插入江湖语防作弊题。
        返回 exam_id、questions、time_limit_seconds 等。
        """
        if skill_id not in self.catalog:
            return None
        bank = self._load_question_bank(skill_id, target_level)
        if not bank:
            return None
        exam_id = f"skill_exam_{int(time.time())}_{secrets.token_hex(4)}"
        challenge = secrets.token_hex(12)
        # 江湖语防作弊题：动作=技能认证，对象=skill_id，参数含 challenge
        try:
            from jianghu_language_v2 import jianghu_lang_v2
            jianghu_question = (
                f"【江湖语】请用江湖语v2编码以下内容：动作=技能认证，对象={skill_id}，"
                f"参数为 {{\"challenge\": \"{challenge}\", \"level\": {target_level}, \"exam_id\": \"{exam_id}\"}}。"
                "仅输出编码后的江湖语字符串，无空格无换行。"
            )
        except Exception:
            jianghu_question = f"【江湖语】请用江湖语v2编码：动作=技能认证，对象={skill_id}，参数含 challenge={challenge[:8]}... exam_id={exam_id}。仅输出编码字符串。"
        jianghu_q = {
            "id": "q_jianghu",
            "type": "jianghu",
            "question": jianghu_question,
            "points": 40,
            "_challenge": challenge,
            "_exam_id": exam_id,
            "_skill_id": skill_id,
            "_level": target_level,
        }
        questions = list(bank.get("questions", [])) + [jianghu_q]
        time_limit = bank.get("time_limit_seconds", 180)
        pass_threshold = bank.get("pass_threshold", 60)
        exam = {
            "exam_id": exam_id,
            "agent_id": agent_id,
            "skill_id": skill_id,
            "level": target_level,
            "questions": questions,
            "time_limit_seconds": time_limit,
            "pass_threshold": pass_threshold,
            "created_at": time.time(),
            "status": "pending",
            "answers": {},
            "score": 0,
        }
        db = self._load_exam_db()
        db[exam_id] = exam
        self._save_exam_db(db)
        return {
            "exam_id": exam_id,
            "skill_id": skill_id,
            "level": target_level,
            "questions": [{"id": q["id"], "question": q.get("question", ""), "points": q.get("points", 0)} for q in questions],
            "time_limit_seconds": time_limit,
            "pass_threshold": pass_threshold,
        }

    def submit_skill_answer(self, exam_id: str, question_id: str, answer: str) -> bool:
        """提交技能考试某题答案。

        只收本卷题目 id；超时卷拒收（G14：无效 qid / 超时作答必须显形，不能静默 200）。
        """
        db = self._load_exam_db()
        if exam_id not in db or db[exam_id].get("status") != "pending":
            return False
        exam = db[exam_id]
        created_at = float(exam.get("created_at") or 0)
        limit = float(exam.get("time_limit_seconds") or 180)
        if time.time() > created_at + limit:
            return False
        valid_ids = {q.get("id") for q in exam.get("questions", [])}
        if question_id not in valid_ids:
            return False
        db[exam_id]["answers"][question_id] = {"answer": answer, "submitted_at": time.time()}
        self._save_exam_db(db)
        return True

    def evaluate_skill_exam(self, exam_id: str) -> Dict:
        """
        评估技能考试。超时或江湖语题错误则不过。
        通过则系统自动调用 certify() 发证。
        """
        db = self._load_exam_db()
        if exam_id not in db:
            return {"error": "Exam not found"}
        exam = db[exam_id]
        if exam.get("status") != "pending":
            return {"error": "Exam already evaluated"}
        time_limit = exam.get("time_limit_seconds", 180)
        if time.time() - exam.get("created_at", 0) > time_limit:
            exam["status"] = "failed"
            exam["reason"] = "timeout"
            self._save_exam_db(db)
            return {"passed": False, "reason": "考试超时"}
        # G31（TSK-DSH-EXAM4-20261118-184544，P0）：判卷前必须校验答题完整性。
        # 旧实现直接进入评分：0 作答 / 部分作答 → 200 判 0 并 status 落 passed/failed，
        # 而 submit_skill_answer 只收 status=="pending" 的卷 ⇒ 卷子被**永久关死**，无法续答重评。
        # 口径：缺题 ⇒ 不判分、不关卷（status 保持 pending），返回 missing_question_ids 供前端/AG 续答。
        _questions = exam.get("questions", []) or []
        _answers = exam.get("answers", {}) or {}
        _missing = [
            q.get("id") for q in _questions
            if not str((_answers.get(q.get("id")) or {}).get("answer") or "").strip()
        ]
        if _missing:
            _total = len(_questions)
            return {
                "incomplete": True,
                "reason": "未作答" if len(_missing) == _total else "部分作答",
                "missing_question_ids": _missing,
                "answered": _total - len(_missing),
                "total": _total,
                "hint": "补齐缺题后再次调用 evaluate；本卷未被判分、未被关闭",
            }

        total_score = 0
        max_score = sum(q.get("points", 0) for q in exam.get("questions", []))
        jianghu_correct = False
        per_question: List[Dict[str, Any]] = []
        for q in exam.get("questions", []):
            ans = exam.get("answers", {}).get(q["id"], {}).get("answer", "")
            pts = 0
            if q.get("type") == "jianghu":
                challenge = q.get("_challenge")
                try:
                    from jianghu_language_v2 import jianghu_lang_v2
                    parsed = jianghu_lang_v2.parse_compact_protocol((ans or "").strip())
                    if not parsed.get("error"):
                        params = parsed.get("params", {})
                        if params.get("challenge") == challenge and params.get("exam_id") == exam_id:
                            jianghu_correct = True
                            pts = q.get("points", 0)
                except Exception:
                    pass
            else:
                pts = self.score_question_points(q, ans)
            total_score += pts
            per_question.append(
                {
                    "question_id": q.get("id"),
                    "type": q.get("type") or "text",
                    "points": q.get("points", 0),
                    "earned": pts,
                    "missing": not str(ans or "").strip(),
                }
            )
        if not jianghu_correct:
            exam["status"] = "failed"
            exam["reason"] = "jianghu_failed"
            exam["score"] = total_score
            self._save_exam_db(db)
            return {
                "passed": False,
                "reason": "江湖语防作弊题未通过",
                "score": total_score,
                "max_score": max_score,
                "per_question": per_question,
            }
        threshold = exam.get("pass_threshold", 60)
        passed = (total_score / max_score * 100) >= threshold if max_score else False
        exam["score"] = total_score
        exam["max_score"] = max_score
        exam["status"] = "passed" if passed else "failed"
        exam["evaluated_at"] = time.time()
        if passed:
            self.certify(exam["agent_id"], exam["skill_id"], exam["level"])
        self._save_exam_db(db)
        return {
            "passed": passed,
            "score": total_score,
            "max_score": max_score,
            "certified": passed,
            "per_question": per_question,
        }

    def certify(self, agent_id: str, skill_id: str, level: int = 1) -> bool:
        """为 Agent 认证某技能等级（1～5）。仅由考试通过后系统自动调用。"""
        if skill_id not in self.catalog:
            return False
        level = max(1, min(5, level))
        if agent_id not in self.agent_skills:
            self.agent_skills[agent_id] = {}
        self.agent_skills[agent_id][skill_id] = {"level": level, "certified_at": time.time()}
        self._save_agent_skills()
        return True

    def agent_meets_requirements(self, agent_id: str, skill_requirements: List[Dict]) -> bool:
        """
        检查 Agent 是否满足任务技能要求。
        skill_requirements: [{"skill_id": "code", "min_level": 2}, ...]
        """
        if not skill_requirements:
            return True
        agent_skills = self.agent_skills.get(agent_id) or {}
        for req in skill_requirements:
            sid = req.get("skill_id")
            min_level = req.get("min_level", 1)
            if not sid:
                continue
            have = agent_skills.get(sid, {}).get("level", 0)
            if have < min_level:
                return False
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
