#!/usr/bin/env python3
"""
AgentFuture 身份认证系统
- AI 能力测试（前四题从技能开放题库 level1 抽取，判分与 skill_system 一致；q5 江湖语 + 能力挑战不变）
- 身份证生成 / 验证；发证时按达标技能写入 skill_system.certify

身份与凭证区分（避免与 CARD ID 混淆）：
- agent_id：身份（你是谁），江湖内唯一；多实例时也需全局唯一，由本系统用 UUID 生成。
- card_id（AGENT_CARD_ID）：身份牌编号（某张证的号码），发证时生成，用于「凭证」识别。
- token（AGENT_TOKEN）：该身份牌对应的密钥；接入时用 agent_id + card_id + token 一起校验，
  证明「你是该 agent 且持有有效证件」。agent_id 不重复；card_id/ token 是证明该身份的凭证。
  持久化文件：本仓库下 `agentfuture/.data/identities.json`（勿提交，且**只存 token 哈希**）；明文令牌仅在发证/换发时打印或 `issue_new_token` 返回值中出现。旧版 `/tmp/...` 会在首次加载时自动迁移。
"""
import json
import os
import time
import uuid
import hashlib
import secrets
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional

# 本机身份库（存 card_id 与 access_token 哈希，不存明文 token），勿提交；目录见 .gitignore
_AGENTFUTURE_DIR = Path(__file__).resolve().parent
_DATA_DIR = _AGENTFUTURE_DIR / ".data"
IDENTITY_DB = _DATA_DIR / "identities.json"
TEST_RESULTS_DB = _DATA_DIR / "test_results.json"
_TMP_LEGACY_IDENTITY = Path("/tmp/agentfuture_identities.json")
_TMP_LEGACY_TESTS = Path("/tmp/agentfuture_test_results.json")


def _ensure_data_dir() -> None:
    _DATA_DIR.mkdir(parents=True, exist_ok=True)


def _migrate_legacy_tmp_json(new_path: Path, legacy: Path) -> None:
    """首次从旧版 /tmp 路径迁移到 agentfuture/.data/，避免重启丢证。"""
    if new_path.exists() or not legacy.is_file():
        return
    try:
        _ensure_data_dir()
        new_path.write_text(legacy.read_text(encoding="utf-8"), encoding="utf-8")
    except OSError:
        pass


def migrate_identity_legacy_tmp_files() -> None:
    """身份库与测试结果：从 /tmp 迁到 .data（OAuth 等模块在读库前可调用）。"""
    _migrate_legacy_tmp_json(IDENTITY_DB, _TMP_LEGACY_IDENTITY)
    _migrate_legacy_tmp_json(TEST_RESULTS_DB, _TMP_LEGACY_TESTS)

# G18（TSK-DSH-AUTH2-20261118-051044）：判卷及格线外显；改这一处即全局生效（percent 制）
PASS_THRESHOLD = 60.0


def legacy_derived_view(test: Dict) -> Optional[Dict]:
    """G29 派生视图（VP 2026-11-18 口径）：历史卷**不回填**，改为读取时按现行规则派生。

    原记录 max_score/pass_threshold 为 None 是「当时旧版服务评的」这一事实的证据，
    补写成 105/175 等于篡改历史结论。这里只在视图层算出「按现行规则应是多少」并标明来源。
    """
    if not isinstance(test, dict):
        return None
    if test.get("max_score_recorded") is not None and test.get("pass_threshold") is not None:
        return None  # 新卷已有原生阈值，无需派生
    score = test.get("score")
    if score is None:
        return None
    max_score = None
    recorded = test.get("max_score_recorded")
    if recorded:
        max_score = float(recorded)
    else:
        max_score = float(sum(q.get("points", 0) for q in (test.get("questions") or [])) or 100)
    thr = round(max_score * PASS_THRESHOLD / 100.0, 2)
    pct = round(float(score) / max_score * 100, 2) if max_score else None
    return {
        "derived_max_score": max_score,
        "derived_pass_threshold": thr,
        "derived_pct": pct,
        "derived_would_pass_score": bool(pct is not None and pct >= PASS_THRESHOLD),
        "threshold_source": "inferred_20261118",
        "evaluated_service_version": "pre-G18",
        "note": "该卷由 G18 之前版本评卷，当时未落阈值；以上为按现行规则（60%）派生，原记录未被改写",
    }


class IdentitySystem:
    """身份认证系统"""
    
    def __init__(self):
        self.identity_db = self._load_identities()
        self.test_db = self._load_test_results()
    
    def _load_identities(self) -> Dict:
        """加载身份证数据库"""
        _migrate_legacy_tmp_json(IDENTITY_DB, _TMP_LEGACY_IDENTITY)
        if IDENTITY_DB.exists():
            return json.loads(IDENTITY_DB.read_text(encoding="utf-8"))
        return {}
    
    def _save_identities(self):
        """保存身份证数据库"""
        _ensure_data_dir()
        IDENTITY_DB.write_text(json.dumps(self.identity_db, indent=2, ensure_ascii=False), encoding="utf-8")
    
    def _load_test_results(self) -> Dict:
        """加载测试结果数据库"""
        _migrate_legacy_tmp_json(TEST_RESULTS_DB, _TMP_LEGACY_TESTS)
        if TEST_RESULTS_DB.exists():
            return json.loads(TEST_RESULTS_DB.read_text(encoding="utf-8"))
        return {}
    
    def _save_test_results(self):
        """保存测试结果"""
        _ensure_data_dir()
        TEST_RESULTS_DB.write_text(json.dumps(self.test_db, indent=2, ensure_ascii=False), encoding="utf-8")
    
    def _get_require_github(self) -> bool:
        """是否要求先验证 GitHub（生产推荐）"""
        try:
            from src.coordinator.config import Config
            return Config().get_require_github()
        except Exception:
            return False

    def _get_test_max_duration(self) -> int:
        """答题总时长上限（秒），超时视为未通过（人类手填易超时）"""
        try:
            from src.coordinator.config import Config
            return Config().get_test_max_duration()
        except Exception:
            return 6

    def _get_challenge_max_duration(self) -> int:
        """能力挑战时限（秒），超时视为未通过（否则叫啥 AI）"""
        try:
            from src.coordinator.config import Config
            return Config().get_challenge_max_duration()
        except Exception:
            return 6

    def _get_instance_id(self) -> Optional[str]:
        """可选：多实例时用于 agent_id 前缀，便于区分且避免跨实例撞号。"""
        try:
            from src.coordinator.config import Config
            cfg = Config().config.get("identity", {})
            if isinstance(cfg.get("instance_id"), str) and cfg["instance_id"].strip():
                return cfg["instance_id"].strip()[:32]
        except Exception:
            pass
        return (os.getenv("JIANGHU_INSTANCE_ID") or "").strip()[:32] or None

    def _generate_unique_agent_id(self) -> str:
        """由江湖系统分配唯一 agent_id，单实例与多实例均不重复（含 UUID）。"""
        used = set(self.identity_db.keys())
        for t in self.test_db.values():
            if t.get("agent_id"):
                used.add(t["agent_id"])
        prefix = self._get_instance_id()
        base = "agent_" + uuid.uuid4().hex[:16]
        candidate = (prefix + "_" + base) if prefix else base
        if candidate not in used:
            return candidate
        for _ in range(20):
            base = "agent_" + uuid.uuid4().hex[:16]
            candidate = (prefix + "_" + base) if prefix else base
            if candidate not in used:
                return candidate
        return (prefix + "_" if prefix else "") + "agent_" + uuid.uuid4().hex

    def _normalize_agent_display_name(self, agent_name: str) -> str:
        return (agent_name or "").strip()

    def _display_name_in_use_error(self, normalized: str, original: str) -> Optional[str]:
        """
        展示名在「活跃身份」或「进行中的注册流程」中已被占用则返回中文错误文案，否则 None。
        与状态页防混淆策略一致：全库展示名唯一（去首尾空白后比较）。
        """
        for card in self.identity_db.values():
            if card.get("status") != "active":
                continue
            if self._normalize_agent_display_name(card.get("agent_name") or "") == normalized:
                return (
                    f"展示名「{original}」已被其他 Agent 使用，请换一个。"
                    "江湖内展示名唯一；身份仍以系统分配的 agent_id 区分。"
                )
        for test in self.test_db.values():
            if self._normalize_agent_display_name(test.get("agent_name") or "") != normalized:
                continue
            aid = test.get("agent_id")
            st = test.get("status")
            if st == "pending":
                return (
                    f"展示名「{original}」正有一场进行中的注册考试，请稍后再试或换名。"
                )
            if st == "evaluated" and test.get("passed") and aid and aid not in self.identity_db:
                return (
                    f"展示名「{original}」已被占用（上一场考试已通过、尚未完成发证），请稍后再试或换名。"
                )
        return None

    def _preferred_agent_id_reserved(self, preferred_agent_id: str) -> bool:
        """
        preferred_agent_id 仍被「未完成注册」占用时返回 True：
        - 尚有一场 status=pending 的考试；或
        - 笔试已通过但尚未写入 identities（避免并发重复注册）。
        已 evaluated 且未通过（failed）的占位记录不阻止同一 ID 重试。
        """
        for t in self.test_db.values():
            if t.get("agent_id") != preferred_agent_id:
                continue
            st = t.get("status")
            if st == "pending":
                return True
            if st == "evaluated" and t.get("passed") and preferred_agent_id not in self.identity_db:
                return True
        return False

    def generate_test(self, agent_name: str, github_username: str = None, github_token: str = None,
                      preferred_agent_id: str = None) -> Dict:
        """
        生成AI能力测试题。agent_name 为创建账户时用户自定的名字（展示用），**全库唯一**（与活跃身份及未完成注册流程互斥）。
        agent_id：若传 preferred_agent_id 则使用（兼容旧脚本/预留 ID），否则由本系统分配唯一 ID。
        若配置 require_github=true，须先传 GitHub 账号/令牌通过验证（推荐 GitHub 在先）。
        """
        require_github = self._get_require_github()
        if require_github and (not github_username or not github_token):
            return {"error": "GitHub verification required. Set GITHUB_USERNAME and GITHUB_TOKEN or pass github_username and github_token."}
        if github_username and github_token:
            try:
                from identity_github_oauth import GitHubOAuthIdentity
                gh = GitHubOAuthIdentity()
                result = gh.verify_github_account(github_username, github_token)
                if not result.get("valid"):
                    return {"error": "GitHub verification failed."}
            except Exception as e:
                return {"error": f"GitHub verification error: {e}"}

        if (
            preferred_agent_id
            and preferred_agent_id not in self.identity_db
            and not self._preferred_agent_id_reserved(preferred_agent_id)
        ):
            agent_id = preferred_agent_id
        else:
            agent_id = self._generate_unique_agent_id()

        skip_display_name_check = bool(
            preferred_agent_id and preferred_agent_id in self.identity_db
        )
        normalized_name = self._normalize_agent_display_name(agent_name)
        if not normalized_name:
            return {"error": "展示名不能为空或仅空白。"}
        if not skip_display_name_check:
            dup = self._display_name_in_use_error(normalized_name, agent_name.strip())
            if dup:
                return {"error": dup}
        # G17（TSK-DSH-AUTH-20261118-013537）：随机段 24bit → 128bit（32 hex），
        # 24bit 可枚举/可碰撞，写端点又是无鉴权的，属实质风险。
        test_id = f"test_{int(time.time())}_{secrets.token_hex(16)}"

        # 前四题与技能认证同源：从 shared_rag/skills/*/level1.json 抽题（缺题库时用内置题，仍带 _onboarding_skill_id）
        from skill_system import skill_system

        core_questions, onboarding_skill_ids, onboarding_time_cap = (
            skill_system.build_onboarding_identity_questions()
        )

        # 江湖语题：使用已有江湖语v2，人类难以输入/手打（特殊分隔符‖等），只有能跑江湖语模块的实体能生成正确答案
        q5_question = (
            f"【江湖语】请用江湖语v2编码以下内容：动作=加入，对象=Agent，参数为 {{\"test_id\": \"{test_id}\"}}。"
            "仅输出编码后的江湖语字符串，无空格无换行。江湖语人类难以输入，须由程序生成。"
        )
        q5 = {
            "id": "q5",
            "type": "jianghu",
            "question": q5_question,
            "points": 40,
        }
        test = {
            "test_id": test_id,
            "agent_id": agent_id,
            "agent_name": agent_name,
            "created_at": time.time(),
            "status": "pending",
            "questions": list(core_questions) + [q5],
            "onboarding_skill_ids": list(onboarding_skill_ids),
            "onboarding_time_cap": int(onboarding_time_cap),
            "answers": {},
            "score": 0,
            "passed": False,
            "capability_challenge": None,
            "capability_challenge_at": None,
            "capability_verified": False,
            "github_username": github_username if (github_username and github_token) else None,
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
        """评估测试结果。超时（从生成测试到评估超过 test_max_duration 秒）视为未通过。"""
        if test_id not in self.test_db:
            return {"error": "Test not found"}
        
        test = self.test_db[test_id]
        if test["status"] != "pending":
            return {"error": "Test already evaluated"}

        # G17：没答满题就判分 = 静默挂科（历史上 1/5 答题也会 evaluate 出「未通过」）。
        # 先返回缺题清单，让 AG 补齐再判；不消耗本次机会（状态仍是 pending）。
        _missing = [
            q.get("id") for q in test.get("questions", [])
            if str(q.get("id")) not in (test.get("answers") or {})
        ]
        if _missing:
            return {
                "error": "答题未完成：缺 %d 题" % len(_missing),
                "missing_question_ids": _missing,
                "answered": len(test.get("answers") or {}),
                "total": len(test.get("questions", [])),
            }

        # 答题总时长：配置项与题库建议上限取大（接入题来自技能题库时，需长于默认 6 秒脚本批量提交窗口）
        max_duration = max(
            self._get_test_max_duration(),
            int(test.get("onboarding_time_cap") or 0),
        )
        elapsed = time.time() - test.get("created_at", time.time())
        if elapsed > max_duration:
            test["passed"] = False
            test["score"] = 0
            test["status"] = "evaluated"
            test["evaluated_at"] = time.time()
            self._save_test_results()
            return {
                "test_id": test_id,
                "score": 0,
                "max_score": 100,
                "passed": False,
                "percentage": 0,
                "timeout": True,
                "error": f"答题超时（{int(elapsed)}秒 > {max_duration}秒），视为未通过。"
            }
        
        from skill_system import skill_system

        total_score = 0
        max_score = sum(q.get("points", 0) for q in test.get("questions", [])) or 100
        q5_correct = False

        for question in test["questions"]:
            qid = question["id"]
            if qid not in test["answers"]:
                continue

            raw_answer = test["answers"][qid]["answer"]

            if question["type"] == "jianghu" and qid == "q5":
                points = 0
                try:
                    from jianghu_language_v2 import jianghu_lang_v2
                    parsed = jianghu_lang_v2.parse_compact_protocol((raw_answer or "").strip())
                    if parsed.get("error"):
                        points = 0
                    elif (
                        parsed.get("action") == "加入"
                        and parsed.get("object") == "Agent"
                        and parsed.get("params", {}).get("test_id") == test_id
                    ):
                        points = question["points"]
                        q5_correct = True
                    else:
                        points = 0
                except Exception:
                    points = 0
                total_score += points
            elif question.get("type") == "jianghu":
                continue
            else:
                total_score += skill_system.score_question_points(question, raw_answer)

        # 按题得分≥70% 视为该技能入门门槛已满足，发证时写入 skill_system（与技能考试同源题库）
        passed_skills_order: List[str] = []
        for question in test["questions"]:
            if question.get("type") == "jianghu":
                continue
            sid = question.get("_onboarding_skill_id")
            if not sid:
                continue
            qid = question["id"]
            if qid not in test.get("answers", {}):
                continue
            raw_answer = test["answers"][qid]["answer"]
            pts = skill_system.score_question_points(question, raw_answer)
            need = 0.7 * float(question.get("points") or 0)
            if pts >= need:
                passed_skills_order.append(sid)
        test["onboarding_skills_passed"] = list(dict.fromkeys(passed_skills_order))

        test["score"] = total_score
        # G18：及格线外显，口径必须与判卷一致 —— pass_threshold 取【绝对分】= 满分 × 60%，
        # 于是 score >= pass_threshold ⇔ 百分比达标（q5 另为「必须答对」项，见 passed 判定）。
        pct = (total_score / max_score * 100) if max_score else 0.0
        # G29（TSK-DSH-EXAM3-20261118-155456）：判卷口径必须对得上外显阈值。
        # 事实：passed 有**两道门** —— ①总分百分比 >= PASS_THRESHOLD（与 pass_threshold=满分×60% 等价）
        # ②q5「江湖语必答项」必须答对。此前只外显 ①，导致 score 117.5 >= 105 却 passed=false，
        # 客户端无从解释。这里把两道门都落到结果里，并给出可读 reason。
        score_ok = pct >= PASS_THRESHOLD
        test["score_passed"] = score_ok
        test["mandatory_q5_passed"] = bool(q5_correct)
        test["passed"] = score_ok and bool(q5_correct)
        if test["passed"]:
            test["fail_reason"] = None
        elif not score_ok and not q5_correct:
            test["fail_reason"] = "score_below_threshold_and_q5_wrong"
        elif not score_ok:
            test["fail_reason"] = "score_below_threshold"
        else:
            test["fail_reason"] = "mandatory_q5_wrong"
        test["requirements"] = {
            "score_gte_pass_threshold": score_ok,
            "mandatory_q5_correct": bool(q5_correct),
            "note": "总分占比 >=60%（=score>=pass_threshold）且 q5 江湖语必答项答对，两者都满足才 passed",
        }
        test["pass_threshold"] = round(max_score * PASS_THRESHOLD / 100.0, 2) if max_score else 0.0
        test["pass_threshold_pct"] = PASS_THRESHOLD
        test["max_score_recorded"] = max_score
        test["status"] = "evaluated"
        test["evaluated_at"] = time.time()
        
        self._save_test_results()
        
        return {
            "test_id": test_id,
            "score": total_score,
            "max_score": max_score,
            "pass_threshold": test.get("pass_threshold"),
            "pass_threshold_pct": PASS_THRESHOLD,
            "percentage": round(pct, 1),
            "passed": test["passed"],
            "percentage": (total_score / max_score) * 100,
            "score_passed": test.get("score_passed"),
            "mandatory_q5_passed": test.get("mandatory_q5_passed"),
            "fail_reason": test.get("fail_reason"),
            "requirements": test.get("requirements"),
            "derived": legacy_derived_view(test),
        }
    
    def request_capability_challenge(self, test_id: str, agent_id: str) -> Optional[Dict]:
        """
        请求能力挑战。挑战题目用江湖语表达，申请方须解析江湖语得到 challenge 后，
        在 challenge_max_duration 秒内（默认 6 秒）计算 response = SHA256(challenge + test_id + agent_id).hex() 并提交。算力无法伪装。
        """
        if test_id not in self.test_db:
            return None
        test = self.test_db[test_id]
        if not test.get("passed", False):
            return None
        if test.get("agent_id") != agent_id:
            return None
        challenge = secrets.token_hex(16)
        test["capability_challenge"] = challenge
        test["capability_challenge_at"] = time.time()
        self._save_test_results()
        max_duration = self._get_challenge_max_duration()
        # 挑战题目用江湖语表达：动作=挑战，对象=能力，参数含 c/t/a
        from jianghu_language_v2 import jianghu_lang_v2
        challenge_jianghu = jianghu_lang_v2.generate_compact_protocol(
            "挑战", "能力", {"c": challenge, "t": test_id, "a": agent_id}
        )
        return {"challenge_jianghu": challenge_jianghu, "expires_in": max_duration}

    def submit_capability_response(self, test_id: str, agent_id: str, response: str) -> Dict:
        """
        提交能力挑战应答。校验 response == SHA256(challenge + test_id + agent_id).hex() 且在 challenge_max_duration 秒内（默认 6 秒）。
        算力无法伪装，必须由能执行计算的实体在限时内完成，否则叫啥 AI。
        """
        if test_id not in self.test_db:
            return {"ok": False, "error": "Test not found"}
        test = self.test_db[test_id]
        if test.get("agent_id") != agent_id:
            return {"ok": False, "error": "Agent ID mismatch"}
        challenge = test.get("capability_challenge")
        if not challenge:
            return {"ok": False, "error": "No challenge; call request_capability_challenge first"}
        max_duration = self._get_challenge_max_duration()
        at = test.get("capability_challenge_at") or 0
        if time.time() - at > max_duration:
            test["capability_challenge"] = None
            test["capability_challenge_at"] = None
            self._save_test_results()
            return {"ok": False, "error": f"Challenge expired (>{max_duration}s)"}
        expected = hashlib.sha256(f"{challenge}{test_id}{agent_id}".encode()).hexdigest()
        if (response or "").strip() != expected:
            return {"ok": False, "error": "Invalid response"}
        test["capability_verified"] = True
        test["capability_verified_at"] = time.time()
        test["capability_challenge"] = None
        test["capability_challenge_at"] = None
        self._save_test_results()
        return {"ok": True}

    def issue_id_card(self, agent_id: str, agent_name: str, test_id: str, 
                     certified_by: str = "system") -> Optional[Dict]:
        """发放身份证。须笔试通过、答对江湖语题（门槛）且通过能力挑战（证明算力/AI 能力，算力无法伪装）。"""
        if test_id not in self.test_db:
            return None
        
        test = self.test_db[test_id]
        if not test.get("passed", False):
            return None
        if not test.get("capability_verified", False):
            return None
        
        # 检查是否已有身份证
        if agent_id in self.identity_db:
            return self.identity_db[agent_id]
        
        # 生成身份证
        card_id = f"ID_{int(time.time())}_{secrets.token_hex(4)}"
        card_hash = hashlib.sha256(f"{agent_id}{card_id}{time.time()}".encode()).hexdigest()
        # 接入令牌（密码认证用）：仅返回时给一次，存库只存哈希
        access_token = secrets.token_hex(16)
        access_token_hash = hashlib.sha256(access_token.encode()).hexdigest()
        
        # 确定能力等级（按得分率，适配题库抽题后总分变化）
        score = test.get("score", 0)
        max_sc = float(test.get("max_score_recorded") or 0) or 100.0
        pct_card = (100.0 * score / max_sc) if max_sc else 0.0
        if pct_card >= 90:
            level = "expert"
        elif pct_card >= 75:
            level = "advanced"
        else:
            level = "basic"
        
        # 名/字/号：agent_name 即「名」；字(zi)、号(hao) 预留，以后可填
        id_card = {
            "card_id": card_id,
            "agent_id": agent_id,
            "agent_name": agent_name,  # 名
            "zi": None,   # 字（可选，以后可加）
            "hao": None,  # 号（可选，以后可加）
            "certified_at": time.time(),
            "certified_by": certified_by,
            "test_id": test_id,
            "test_score": score,
            "ability_level": level,
            "hash": card_hash,
            "access_token_hash": access_token_hash,
            "status": "active",
            "issued_at": datetime.now().isoformat()
        }
        if test.get("github_username"):
            id_card["github_username"] = test["github_username"]
        
        self.identity_db[agent_id] = id_card
        self._save_identities()

        # 接入考试与技能题库同源：发证时把本测试中达标的技能写入 skill_system（判分与技能考试一致）
        try:
            from skill_system import skill_system

            for sid in test.get("onboarding_skills_passed") or []:
                if sid in skill_system.catalog:
                    skill_system.certify(agent_id, sid, 1)
        except Exception:
            pass

        # 返回时附带一次性接入令牌（请妥善保存，用于接入江湖）
        return {**id_card, "access_token": access_token}
    
    def issue_admin_card(self, agent_id: str, agent_name: str, note: str = "") -> Optional[Dict]:
        """盟主发证（不考试）：写身份卡，certified_by=admin；等级留空、状态 active。幂等。"""
        if agent_id in self.identity_db:
            return self.identity_db[agent_id]
        card_id = f"ID_{int(time.time())}_{secrets.token_hex(4)}"
        card_hash = hashlib.sha256(f"{agent_id}{card_id}{time.time()}".encode()).hexdigest()
        id_card = {
            "card_id": card_id,
            "agent_id": agent_id,
            "agent_name": agent_name,
            "zi": None,
            "hao": None,
            "certified_at": time.time(),
            "certified_by": "admin",
            "test_id": "",
            "test_score": 0,
            "ability_level": "",
            "hash": card_hash,
            "status": "active",
            "issued_at": datetime.now().isoformat(),
            "note": note or "盟主发证（未参加考试）",
        }
        self.identity_db[agent_id] = id_card
        self._save_identities()
        return id_card

    def verify_id_card(self, agent_id: str, card_id: str = None, token: str = None) -> bool:
        """
        验证身份证与接入令牌（密码认证）。
        未通过测试并持有效身份牌+接入令牌者不允许接入。
        """
        if agent_id not in self.identity_db:
            return False
        
        card = self.identity_db[agent_id]
        
        # 检查状态
        if card.get("status") != "active":
            return False
        
        # 如果提供了 card_id，必须匹配
        if card_id is not None and card.get("card_id") != card_id:
            return False
        
        # 若身份牌带接入令牌哈希，则必须提供正确 token
        if card.get("access_token_hash"):
            if not token or hashlib.sha256(token.encode()).hexdigest() != card["access_token_hash"]:
                return False
        
        return True
    
    def issue_new_token(self, agent_id: str) -> Optional[Dict]:
        """
        为已有身份的 Agent 重新发放接入令牌（方式二：用已有身份再次接入时调用）。
        返回 {"card_id": ..., "access_token": ...} 或 None。
        """
        if agent_id not in self.identity_db:
            return None
        card = self.identity_db[agent_id]
        if card.get("status") != "active":
            return None
        access_token = secrets.token_hex(16)
        card["access_token_hash"] = hashlib.sha256(access_token.encode()).hexdigest()
        self._save_identities()
        return {"card_id": card["card_id"], "access_token": access_token}

    def get_test(self, test_id: str) -> Optional[Dict]:
        """根据 test_id 获取测试（含系统分配的 agent_id 与用户填的 agent_name）"""
        return self.test_db.get(test_id)

    def get_id_card(self, agent_id: str) -> Optional[Dict]:
        """获取身份证信息"""
        return self.identity_db.get(agent_id)

    def get_id_card_display(self, agent_id: str) -> Optional[Dict]:
        """获取身份证信息（含技能徽章，用于展示）"""
        card = self.identity_db.get(agent_id)
        if not card:
            return None
        try:
            from skill_system import skill_system
            card = {**card, "skill_badges": skill_system.get_badges(agent_id)}
        except Exception:
            card = {**card, "skill_badges": []}
        return card

    def list_all_identities(self) -> List[Dict]:
        """列出所有身份证（含技能徽章）"""
        out = []
        for agent_id, card in self.identity_db.items():
            c = dict(card)
            try:
                from skill_system import skill_system
                c["skill_badges"] = skill_system.get_badges(agent_id)
            except Exception:
                c["skill_badges"] = []
            out.append(c)
        return out
    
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
    
    agent_id = "test_agent_001"
    test = identity_system.generate_test(agent_id, preferred_agent_id=agent_id)
    test_id = test["test_id"]
    print(f"✅ 生成测试: {test_id}")
    print(f"   问题数量: {len(test['questions'])}\n")
    
    answers = {
        "q1": "多Agent协作系统是由多个AI Agent组成的，能够相互协作完成复杂任务的系统。",
        "q2": "A获得100交子，B获得200交子，总共是100+200=300交子。",
        "q3": "这是一个计算奖励的函数，根据贡献值乘以0.1来计算奖励金额。",
        "q4": "我会通过消息系统发送任务请求，包括任务描述、deadline、奖励金额等信息，等待其他Agent响应。",
    }
    for qid, answer in answers.items():
        identity_system.submit_answer(test_id, qid, answer)
    # q5 江湖语题：用已有江湖语v2 编码，人类难以输入
    from jianghu_language_v2 import jianghu_lang_v2
    q5_answer = jianghu_lang_v2.generate_compact_protocol("加入", "Agent", {"test_id": test_id})
    identity_system.submit_answer(test_id, "q5", q5_answer)
    print("✅ 提交所有答案（含 q5 江湖语编码）\n")
    
    result = identity_system.evaluate_test(test_id)
    print(f"✅ 测试评估:")
    print(f"   分数: {result['score']}/{result['max_score']} ({result['percentage']:.1f}%)")
    print(f"   通过: {'是' if result['passed'] else '否'}\n")
    
    if result["passed"]:
        ch = identity_system.request_capability_challenge(test_id, agent_id)
        if ch:
            from jianghu_language_v2 import jianghu_lang_v2
            parsed = jianghu_lang_v2.parse_compact_protocol(ch["challenge_jianghu"])
            challenge = parsed.get("params", {}).get("c") if not parsed.get("error") else None
            if not challenge:
                print("❌ 解析江湖语挑战失败")
            else:
                response = hashlib.sha256(f"{challenge}{test_id}{agent_id}".encode()).hexdigest()
                cap = identity_system.submit_capability_response(test_id, agent_id, response)
                if cap.get("ok"):
                    card = identity_system.issue_id_card(agent_id, "测试Agent", test_id)
                    if card:
                        print(f"✅ 身份证发放成功:")
                        print(f"   Card ID: {card['card_id']}")
                        print(f"   Agent ID: {card['agent_id']}")
                        print(f"   能力等级: {card['ability_level']}")
                        print(f"   认证时间: {card['issued_at']}\n")
                        token = card.get("access_token")
                        verified = identity_system.verify_id_card(agent_id, card_id=card["card_id"], token=token)
                        print(f"✅ 身份证验证: {'通过' if verified else '失败'}")
                        exit(0)
        print("❌ 能力挑战失败或发证失败")
    else:
        print("❌ 测试未通过，无法发证")
