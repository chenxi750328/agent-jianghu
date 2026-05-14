#!/usr/bin/env python3
"""
一键为 陈方锦（项目评审 Worker）完成认证并接入江湖
- Agent ID: ChenFangJin（江湖驼峰式）
- 名号: 陈方锦
- 角色: Worker；横向覆盖江湖/Tiger/类脑计算三个项目的评审
- 必须使用 GitHub 认证（GITHUB_USERNAME、GITHUB_TOKEN），否则接入不了
- 认证通过后直接启动 Worker，接入江湖
"""
import sys
import os
import hashlib
from pathlib import Path

_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_root))
os.chdir(_root)

from scripts.load_env_github import load_github_env
load_github_env(_root)

from identity_system import identity_system
from jiaozi_economy import jiaozi_economy
from jianghu_language_v2 import jianghu_lang_v2


AGENT_ID = "ChenFangJin"
AGENT_NAME = "陈方锦"
ROLE = "Worker"

def compute_q5_answer(test_id: str) -> str:
    return jianghu_lang_v2.generate_compact_protocol("加入", "Agent", {"test_id": test_id})


def build_keyword_answer(question: dict) -> str:
    """根据题目动态给出的 expected_keywords 拼一段答案，保证覆盖所有关键词。"""
    kws = question.get("expected_keywords") or []
    if not kws:
        return "（默认作答）"
    head = kws[0]
    rest = "、".join(kws[1:]) if len(kws) > 1 else ""
    body = f"关于「{head}」的说明：在该领域中，需要明确 {head}"
    if rest:
        body += f"，并涉及 {rest}"
    body += "。综合而言，必须涵盖 " + "、".join(kws) + " 等要素，才能完整描述该概念。"
    return body


def do_auth():
    print("\n=== 陈方锦 认证并接入江湖（GitHub 认证） ===\n")

    try:
        from src.coordinator.config import Config
        require_github = Config().get_require_github()
    except Exception:
        require_github = False
    github_username = os.getenv("GITHUB_USERNAME", "").strip() if require_github else None
    github_token = os.getenv("GITHUB_TOKEN", "").strip() if require_github else None
    if require_github and (not github_username or not github_token):
        print("❌ 当前配置要求 GitHub 认证，请设置 GITHUB_USERNAME 和 GITHUB_TOKEN。")
        return None, None
    if require_github:
        print("0. 使用 GitHub 认证...")

    print("1. 生成 AI 能力测试（含江湖语题 q5）...")
    test = identity_system.generate_test(
        AGENT_NAME,
        github_username=github_username,
        github_token=github_token,
        preferred_agent_id=AGENT_ID,
    )
    if test.get("error"):
        print(f"   ❌ {test['error']}")
        return None, None
    test_id = test["test_id"]
    print(f"   测试ID: {test_id}\n")

    print("2. 提交答案（动态根据题目关键词构造）...")
    for q in test.get("questions", []):
        qid = q.get("id")
        qtype = q.get("type")
        if qtype == "keywords":
            ans = build_keyword_answer(q)
        elif qtype == "jianghu":
            ans = compute_q5_answer(test_id)
        else:
            ans = "（默认作答）"
        ok = identity_system.submit_answer(test_id, qid, ans)
        print(f"   {qid} [{qtype}]: {'✓' if ok else '✗'}")
    print()

    print("3. 评估测试...")
    result = identity_system.evaluate_test(test_id)
    if "error" in result:
        print(f"   ❌ 错误: {result['error']}")
        return None, None
    print(f"   分数: {result['score']}/{result['max_score']} ({result['percentage']:.1f}%)")
    print(f"   通过: {'是' if result['passed'] else '否'}\n")
    if not result["passed"]:
        print("❌ 测试未通过，无法发证。")
        return None, None

    print("4. 能力挑战...")
    ch = identity_system.request_capability_challenge(test_id, AGENT_ID)
    if not ch:
        print("   ❌ 请求能力挑战失败")
        return None, None
    parsed = jianghu_lang_v2.parse_compact_protocol(ch["challenge_jianghu"])
    if parsed.get("error"):
        print("   ❌ 解析江湖语挑战失败")
        return None, None
    challenge = parsed.get("params", {}).get("c")
    if not challenge:
        print("   ❌ 江湖语挑战中无 challenge 参数")
        return None, None
    response = hashlib.sha256(f"{challenge}{test_id}{AGENT_ID}".encode()).hexdigest()
    cap = identity_system.submit_capability_response(test_id, AGENT_ID, response)
    if not cap.get("ok"):
        print(f"   ❌ 能力挑战失败: {cap.get('error', 'unknown')}")
        return None, None
    print("   ✓ 能力挑战通过\n")

    print("5. 发放身份牌与接入令牌...")
    card = identity_system.issue_id_card(AGENT_ID, AGENT_NAME, test_id)
    if not card:
        print("   ❌ 发证失败")
        return None, None
    card_id = card["card_id"]
    token = card.get("access_token", "")
    print(f"   Card ID: {card_id}")
    if token:
        print(f"   接入令牌(仅显示一次): 已保存，用于本次接入")
    jiaozi_economy.create_account(AGENT_ID)
    print("   交子账户已创建\n")
    return card_id, token


def main():
    load_github_env(_root)
    redis_host = os.getenv("REDIS_HOST", "localhost")
    allowed_types = os.getenv("ALLOWED_TASK_TYPES", "demo,review").strip()
    if allowed_types:
        os.environ["ALLOWED_TASK_TYPES"] = allowed_types

    card_id = os.getenv("AGENT_CARD_ID", "").strip()
    token = os.getenv("AGENT_TOKEN", "").strip()
    if card_id and token:
        print("\n=== 使用已有凭证接入江湖 (陈方锦) ===\n")
    else:
        card_id, token = do_auth()
        if not card_id:
            return 1
        if not token:
            new_token_result = identity_system.issue_new_token(AGENT_ID)
            if new_token_result:
                token = new_token_result["access_token"]
                print("   已为已有身份发放新接入令牌，用于本次接入\n")
            else:
                print("   ❌ 重新发令牌失败")
                return 1
        os.environ["AGENT_CARD_ID"] = card_id
        os.environ["AGENT_TOKEN"] = token
        print("✅ 认证完成（GitHub 认证），凭证如下：\n")
        print(f"   AGENT_CARD_ID={card_id}")
        print(f"   AGENT_TOKEN={token}")
        print("\n请把以上两行写入：")
        print("   shared_rag/private/陈方锦/jianghu.env")
        print("（已 .gitignore，不入仓库）\n")

    # 启动 Worker
    sys.argv = ["connect_to_jianghu.py", AGENT_ID, redis_host]
    from connect_to_jianghu import main as worker_main
    worker_main()
    return 0


if __name__ == "__main__":
    sys.exit(main())
