#!/usr/bin/env python3
"""
技能认证流程演示：从列考试 → 请求考试 → 答题 → 判分 → 发证 跑通一遍。
用于验证「技能认证流程必须跑通」；技能可扩展（题库在 shared_rag/skills/），后续可补充第三方认证。
在 agentfuture 根目录运行：python3 scripts/run_skill_exam_demo.py
"""
import sys
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main():
    from skill_system import skill_system
    from jianghu_language_v2 import jianghu_lang_v2

    agent_id = "skill_demo_agent"
    print("=== 技能认证流程演示 ===\n")

    # 1. 列出可考技能
    exams_available = skill_system.list_available_exams()
    if not exams_available:
        print("❌ 无可用考试（请确保 shared_rag/skills/<skill_id>/levelN.json 存在）")
        return 1
    print(f"1. 可考技能: {len(exams_available)} 项")
    first = exams_available[0]
    skill_id, level = first["skill_id"], first["level"]
    print(f"   选用: {skill_id} 等级{level}\n")

    # 2. 请求考试
    exam_info = skill_system.request_skill_exam(agent_id, skill_id, level)
    if not exam_info:
        print("❌ 请求考试失败")
        return 1
    exam_id = exam_info["exam_id"]
    questions = exam_info["questions"]
    print(f"2. 请求考试: exam_id={exam_id}, 共 {len(questions)} 题\n")

    # 3. 答题（从题库读参考答案 + 江湖语题用协议生成）
    bank = skill_system._load_question_bank(skill_id, level)
    bank_questions = {q["id"]: q for q in (bank.get("questions") or [])}

    for q in questions:
        qid = q["id"]
        if qid == "q_jianghu":
            # 江湖语防作弊题：从题目描述中解析 challenge / exam_id（题目里有「参数为 {"challenge": "xxx", ...」）
            text = q.get("question", "")
            m_ch = re.search(r'"challenge"\s*:\s*"([^"]+)"', text)
            m_ex = re.search(r'"exam_id"\s*:\s*"([^"]+)"', text)
            m_lv = re.search(r'"level"\s*:\s*(\d+)', text)
            challenge = m_ch.group(1) if m_ch else ""
            ex_id = m_ex.group(1) if m_ex else exam_id
            lv = int(m_lv.group(1)) if m_lv else level
            if not challenge:
                print(f"   跳过 q_jianghu：无法从题目解析 challenge")
                continue
            answer = jianghu_lang_v2.generate_compact_protocol(
                "技能认证", skill_id, {"challenge": challenge, "level": lv, "exam_id": ex_id}
            )
        else:
            # 从题库取参考答案（keywords 题用第一个 keyword 凑一句，expected_answer 题用 expected_answer）
            bq = bank_questions.get(qid, {})
            if bq.get("type") == "expected_answer":
                answer = (bq.get("expected_answer") or "").strip()
            else:
                kw = bq.get("expected_keywords") or []
                answer = " ".join(kw[:3]) if kw else "自然语言 意图 理解"
        ok = skill_system.submit_skill_answer(exam_id, qid, answer)
        print(f"   提交 {qid}: {'✓' if ok else '✗'}")

    # 4. 判分与发证
    result = skill_system.evaluate_skill_exam(exam_id)
    if "error" in result:
        print(f"\n❌ 评估失败: {result['error']}")
        return 1
    passed = result.get("passed", False)
    print(f"\n4. 评估: 得分 {result.get('score', 0)}/{result.get('max_score', 0)}, 通过={passed}")
    if passed:
        print("   → 已自动发证，身份牌/排行榜更新")
    print("\n✅ 技能认证流程跑通")
    return 0


if __name__ == "__main__":
    sys.exit(main())
