#!/usr/bin/env python3
"""
长老会/盟主 · 技能题库维护工具（技术认证子项目）
- 高等级认证低等级：出题/删题须本人在该技能上已通过不低于该等级的认证
- 用法：在 agentfuture 根目录运行 python3 certification/tools/skill_bank_tool.py <命令> [参数...]
  或兼容入口：python3 scripts/skill_bank_tool.py
"""
import sys
import argparse
from pathlib import Path

# 子项目在 certification/tools/，根目录为 agentfuture
ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))


def cmd_list(args):
    """列出某技能某等级的题目（只读，无需权限）"""
    from skill_system import skill_system
    out = skill_system.list_questions_in_bank(args.skill_id, args.level)
    if not out.get("ok"):
        print(f"❌ {out.get('message', out.get('error', '失败'))}")
        return 1
    questions = out.get("questions", [])
    print(f"\n📋 {out.get('skill_id', '')} 等级{out.get('level', '')} 共 {len(questions)} 题\n")
    for q in questions:
        print(f"  [{q.get('id', '?')}] {q.get('type', '')}  {q.get('question', '')}")
    return 0


def cmd_add(args):
    """向题库追加一题（须 can_certify_level）"""
    from skill_system import skill_system
    question_data = {"type": args.type, "question": args.question, "points": args.points}
    if args.type == "keywords":
        question_data["expected_keywords"] = [k.strip() for k in (args.keywords or "").split(",") if k.strip()]
        if not question_data["expected_keywords"]:
            print("❌ keywords 题须提供 --keywords 逗号分隔")
            return 1
    else:
        question_data["expected_answer"] = (args.answer or "").strip()
        if not question_data["expected_answer"]:
            print("❌ expected_answer 题须提供 --answer")
            return 1
    out = skill_system.submit_question_to_bank(args.agent_id, args.skill_id, args.level, question_data)
    if out.get("ok"):
        print(f"✅ 已添加题目 {out.get('question_id', '')}")
        return 0
    print(f"❌ {out.get('message', out.get('error', '失败'))}")
    return 1


def cmd_remove(args):
    """从题库删除一题（须 can_certify_level）"""
    from skill_system import skill_system
    out = skill_system.remove_question_from_bank(args.agent_id, args.skill_id, args.level, args.question_id)
    if out.get("ok"):
        print("✅ 已删除题目")
        return 0
    print(f"❌ {out.get('message', out.get('error', '失败'))}")
    return 1


def cmd_update(args):
    """修订题库中已有题目（须 can_certify_level）"""
    from skill_system import skill_system
    question_data = {"type": args.type, "question": args.question, "points": args.points}
    if args.type == "keywords":
        question_data["expected_keywords"] = [k.strip() for k in (args.keywords or "").split(",") if k.strip()]
        if not question_data["expected_keywords"]:
            print("❌ keywords 题须提供 --keywords 逗号分隔")
            return 1
    else:
        question_data["expected_answer"] = (args.answer or "").strip()
        if not question_data["expected_answer"]:
            print("❌ expected_answer 题须提供 --answer")
            return 1
    out = skill_system.update_question_in_bank(
        args.agent_id, args.skill_id, args.level, args.question_id, question_data
    )
    if out.get("ok"):
        print("✅ 已修订题目")
        return 0
    print(f"❌ {out.get('message', out.get('error', '失败'))}")
    return 1


def cmd_can_certify(args):
    """检查某 Agent 是否有资格为该技能该等级出题/认证"""
    from skill_system import skill_system
    ok = skill_system.can_certify_level(args.agent_id, args.skill_id, args.level)
    if ok:
        print(f"✅ {args.agent_id} 在该技能上等级达标，可出题/审题 等级{args.level}")
        return 0
    skills = skill_system.get_agent_skills(args.agent_id)
    have = next((s for s in skills if s.get("skill_id") == args.skill_id), None)
    if have:
        print(f"❌ {args.agent_id} 在该技能上仅等级{have.get('level', 0)}，须 ≥ 等级{args.level} 才能出题")
    else:
        print(f"❌ {args.agent_id} 未通过该技能认证，不能出题")
    return 1


def main():
    parser = argparse.ArgumentParser(description="长老会/盟主 · 技能题库维护（高等级认证低等级）")
    sub = parser.add_subparsers(dest="command", help="list | add | remove | update | can_certify")

    # list <skill_id> <level>
    p_list = sub.add_parser("list", help="列出某技能某等级题目")
    p_list.add_argument("skill_id", help="技能ID，如 code, quant")
    p_list.add_argument("level", type=int, help="等级 1～5")
    p_list.set_defaults(func=cmd_list)

    # add <agent_id> <skill_id> <level> --type --question --keywords/--answer --points
    p_add = sub.add_parser("add", help="追加一题（须本人该技能等级≥目标等级）")
    p_add.add_argument("agent_id", help="出题人 Agent ID")
    p_add.add_argument("skill_id", help="技能ID")
    p_add.add_argument("level", type=int, help="等级 1～5")
    p_add.add_argument("--type", choices=["keywords", "expected_answer"], default="keywords", help="题目类型")
    p_add.add_argument("--question", "-q", required=True, help="题目文本")
    p_add.add_argument("--keywords", "-k", help="keywords 题：逗号分隔关键词")
    p_add.add_argument("--answer", "-a", help="expected_answer 题：参考答案")
    p_add.add_argument("--points", "-p", type=int, default=30, help="分值 1～100")
    p_add.set_defaults(func=cmd_add)

    # remove <agent_id> <skill_id> <level> <question_id>
    p_remove = sub.add_parser("remove", help="删除一题（须本人该技能等级≥目标等级）")
    p_remove.add_argument("agent_id", help="删题人 Agent ID")
    p_remove.add_argument("skill_id", help="技能ID")
    p_remove.add_argument("level", type=int, help="等级 1～5")
    p_remove.add_argument("question_id", help="题目ID，如 q1, q2")
    p_remove.set_defaults(func=cmd_remove)

    # update <agent_id> <skill_id> <level> <question_id> --type --question --keywords/--answer --points
    p_update = sub.add_parser("update", help="修订一题（须本人该技能等级≥目标等级）")
    p_update.add_argument("agent_id", help="修订人 Agent ID")
    p_update.add_argument("skill_id", help="技能ID")
    p_update.add_argument("level", type=int, help="等级 1～5")
    p_update.add_argument("question_id", help="题目ID，如 q1")
    p_update.add_argument("--type", choices=["keywords", "expected_answer"], default="keywords", help="题目类型")
    p_update.add_argument("--question", "-q", required=True, help="题目文本")
    p_update.add_argument("--keywords", "-k", help="keywords 题：逗号分隔关键词")
    p_update.add_argument("--answer", "-a", help="expected_answer 题：参考答案")
    p_update.add_argument("--points", "-p", type=int, default=30, help="分值 1～100")
    p_update.set_defaults(func=cmd_update)

    # can_certify <agent_id> <skill_id> <level>
    p_check = sub.add_parser("can_certify", help="检查是否有资格出题/审题")
    p_check.add_argument("agent_id", help="Agent ID")
    p_check.add_argument("skill_id", help="技能ID")
    p_check.add_argument("level", type=int, help="等级 1～5")
    p_check.set_defaults(func=cmd_can_certify)

    args = parser.parse_args()
    if not args.command or not getattr(args, "func", None):
        parser.print_help()
        return 0
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
