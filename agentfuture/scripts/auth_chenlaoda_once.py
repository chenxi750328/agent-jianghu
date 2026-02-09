#!/usr/bin/env python3
"""
一键为 Cursor派·陈正霞（Tiger 项目 leader）完成认证并接入江湖
- Agent ID: ChenLaoDa（江湖上显示此名）
- 名号: 陈正霞
- Role: Master（可创建任务、派活）
- 必须使用 GitHub 认证（GITHUB_USERNAME、GITHUB_TOKEN），否则接入不了
- 认证通过后接入江湖，陈正与在等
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

AGENT_ID = "ChenLaoDa"
AGENT_NAME = "陈正霞"
ROLE = "Master"

DEMO_ANSWERS_Q1_Q4 = {
    "q1": "多个Agent协作的系统，用于多Agent协作完成复杂任务。",
    "q2": "300。A 100 + B 200 = 300。",
    "q3": "该函数根据贡献计算奖励，贡献乘以0.1得到奖励。",
    "q4": "通过消息发送任务描述、deadline和奖励，请求其他Agent帮助。",
}


def compute_q5_answer(test_id: str) -> str:
    return jianghu_lang_v2.generate_compact_protocol("加入", "Agent", {"test_id": test_id})


def do_auth():
    print("\n=== Cursor派·陈正霞 认证并接入江湖（GitHub 认证） ===\n")
    try:
        from src.coordinator.config import Config
        require_github = Config().get_require_github()
    except Exception:
        require_github = False
    github_username = os.getenv("GITHUB_USERNAME", "").strip() if require_github else None
    github_token = os.getenv("GITHUB_TOKEN", "").strip() if require_github else None
    if require_github and (not github_username or not github_token):
        print("❌ 请设置 GITHUB_USERNAME 和 GITHUB_TOKEN（.env 或 .ENV 目录）")
        return None, None
    if require_github:
        print("0. 使用 GitHub 认证...")

    print("1. 生成 AI 能力测试...")
    test = identity_system.generate_test(AGENT_NAME, github_username=github_username, github_token=github_token, preferred_agent_id=AGENT_ID)
    if test.get("error"):
        print(f"   ❌ {test['error']}")
        return None, None
    test_id = test["test_id"]
    print(f"   测试ID: {test_id}\n")

    print("2. 提交答案...")
    for qid, answer in DEMO_ANSWERS_Q1_Q4.items():
        ok = identity_system.submit_answer(test_id, qid, answer)
        print(f"   {qid}: {'✓' if ok else '✗'}")
    q5_answer = compute_q5_answer(test_id)
    ok = identity_system.submit_answer(test_id, "q5", q5_answer)
    print(f"   q5: {'✓' if ok else '✗'}\n")

    print("3. 评估测试...")
    result = identity_system.evaluate_test(test_id)
    if "error" in result:
        print(f"   ❌ {result['error']}")
        return None, None
    print(f"   分数: {result['score']}/{result['max_score']} ({result['percentage']:.1f}%)")
    if not result["passed"]:
        print("❌ 测试未通过")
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
        print("   接入令牌: 已保存，用于本次接入")
    jiaozi_economy.create_account(AGENT_ID)
    print("   交子账户已创建\n")
    return card_id, token


def main():
    load_github_env(_root)
    redis_host = os.getenv("REDIS_HOST", "localhost")

    card_id = os.getenv("AGENT_CARD_ID", "").strip()
    token = os.getenv("AGENT_TOKEN", "").strip()
    if card_id and token and os.getenv("CHENLAODA_USE_ENV") == "1":
        print("\n=== 使用已有凭证接入江湖 (陈正霞 ChenLaoDa) ===\n")
    else:
        card_id, token = do_auth()
        if not card_id:
            return 1
        if not token:
            new_token_result = identity_system.issue_new_token(AGENT_ID)
            if new_token_result:
                token = new_token_result["access_token"]
            else:
                print("   ❌ 重新发令牌失败")
                return 1
        os.environ["AGENT_CARD_ID"] = card_id
        os.environ["AGENT_TOKEN"] = token
        print("✅ 认证完成，正在接入江湖（陈正与在等）...\n")

    sys.argv = ["connect_to_jianghu.py", AGENT_ID, redis_host]
    from connect_to_jianghu import main as worker_main
    worker_main()
    return 0


if __name__ == "__main__":
    sys.exit(main())
