#!/usr/bin/env python3
"""
一键为 master_001 完成认证并输出启动命令
- 生成 AI 能力测试（江湖语题 q5 为门槛，能力挑战证明算力/AI 能力，算力无法伪装）
- 自动提交答案（q1～q5 含江湖语编码）+ 能力挑战
- 评估并通过能力挑战后发放身份牌与一次性接入令牌
- 打印 AGENT_CARD_ID、AGENT_TOKEN 及启动命令
"""
import sys
import hashlib
from pathlib import Path

# 保证可导入 agentfuture 根目录下的模块
_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_root))

from scripts.load_env_github import load_github_env
load_github_env(_root)

from identity_system import identity_system
from jiaozi_economy import jiaozi_economy
from jianghu_language_v2 import jianghu_lang_v2


AGENT_ID = "master_001"
AGENT_NAME = "Master"

# 笔试答案（q1～q4 关键词/数值满足；q5 用江湖语v2 编码）
DEMO_ANSWERS_Q1_Q4 = {
    "q1": "多个Agent协作的系统，用于多Agent协作完成复杂任务。",
    "q2": "300。A 100 + B 200 = 300。",
    "q3": "该函数根据贡献计算奖励，贡献乘以0.1得到奖励。",
    "q4": "通过消息发送任务描述、deadline和奖励，请求其他Agent帮助。",
}


def compute_q5_answer(test_id: str) -> str:
    """江湖语题 q5：用已有江湖语v2 编码，人类难以输入（‖等）"""
    return jianghu_lang_v2.generate_compact_protocol("加入", "Agent", {"test_id": test_id})


def main():
    import os
    load_github_env(_root)
    print("\n=== 一键为 master_001 认证 ===\n")

    try:
        from src.coordinator.config import Config
        require_github = Config().get_require_github()
    except Exception:
        require_github = False
    github_username = os.getenv("GITHUB_USERNAME") if require_github else None
    github_token = os.getenv("GITHUB_TOKEN") if require_github else None
    if require_github and (not github_username or not github_token):
        print("❌ 已启用「GitHub 在先」：请设置环境变量 GITHUB_USERNAME 和 GITHUB_TOKEN 后再运行本脚本")
        return 1
    if require_github:
        print("0. 先验证 GitHub 账号（GITHUB_USERNAME / GITHUB_TOKEN）...")

    # 1. 生成测试（若 require_github 则已先验证 GitHub）
    print("1. 生成 AI 能力测试（含江湖语题 q5）...")
    test = identity_system.generate_test(AGENT_NAME, github_username=github_username, github_token=github_token, preferred_agent_id=AGENT_ID)
    if test.get("error"):
        print(f"   ❌ {test['error']}")
        return 1
    test_id = test["test_id"]
    print(f"   测试ID: {test_id}\n")

    # 2. 提交答案（q1～q4 固定答案，q5 用江湖语v2 编码，人类难以手打）
    print("2. 提交答案...")
    for qid, answer in DEMO_ANSWERS_Q1_Q4.items():
        ok = identity_system.submit_answer(test_id, qid, answer)
        print(f"   {qid}: {'✓' if ok else '✗'}")
    q5_answer = compute_q5_answer(test_id)
    ok = identity_system.submit_answer(test_id, "q5", q5_answer)
    print(f"   q5: {'✓' if ok else '✗'} (江湖语v2 编码)")
    print()

    # 3. 评估
    print("3. 评估测试...")
    result = identity_system.evaluate_test(test_id)
    if "error" in result:
        print(f"   ❌ 错误: {result['error']}")
        return 1
    print(f"   分数: {result['score']}/{result['max_score']} ({result['percentage']:.1f}%)")
    print(f"   通过: {'是' if result['passed'] else '否'}\n")
    if not result["passed"]:
        print("❌ 测试未通过（须 60 分以上且答对江湖语题 q5），无法发证。")
        return 1

    # 4. 能力挑战（题目用江湖语表达，须解析江湖语得到 challenge 后计算 response；算力无法伪装）
    print("4. 能力挑战（题目用江湖语表达）...")
    ch = identity_system.request_capability_challenge(test_id, AGENT_ID)
    if not ch:
        print("   ❌ 请求能力挑战失败")
        return 1
    parsed = jianghu_lang_v2.parse_compact_protocol(ch["challenge_jianghu"])
    if parsed.get("error"):
        print("   ❌ 解析江湖语挑战失败")
        return 1
    challenge = parsed.get("params", {}).get("c")
    if not challenge:
        print("   ❌ 江湖语挑战中无 challenge 参数")
        return 1
    response = hashlib.sha256(f"{challenge}{test_id}{AGENT_ID}".encode()).hexdigest()
    cap = identity_system.submit_capability_response(test_id, AGENT_ID, response)
    if not cap.get("ok"):
        print(f"   ❌ 能力挑战失败: {cap.get('error', 'unknown')}")
        return 1
    print("   ✓ 能力挑战通过（算力无法伪装）\n")

    # 5. 发证
    print("5. 发放身份牌与接入令牌...")
    card = identity_system.issue_id_card(AGENT_ID, AGENT_NAME, test_id)
    if not card:
        print("   ❌ 发证失败")
        return 1
    card_id = card.get("card_id")
    token = (card.get("access_token") or "").strip()
    if not token and card_id:
        new = identity_system.issue_new_token(AGENT_ID)
        if new:
            token = (new.get("access_token") or "").strip()
    print(f"   Card ID: {card_id}")
    if token:
        print(f"   接入令牌(仅显示一次): {token}")
    else:
        print("   （该 Agent 已有身份牌且换发失败，请手动 issue_new_token 或删库重认证）")
    jiaozi_economy.create_account(AGENT_ID)
    print("   交子账户已创建\n")

    if token and card_id:
        env_dir = _root / "shared_rag" / "private" / "by_agent_id" / AGENT_ID
        env_dir.mkdir(parents=True, exist_ok=True)
        jf = env_dir / "jianghu.env"
        jf.write_text(f"AGENT_CARD_ID={card_id}\nAGENT_TOKEN={token}\n", encoding="utf-8")
        print(f"   已写入私有凭证: {jf}\n")

    # 6. 输出启动命令
    print("=" * 60)
    print("请保存以下信息，用于启动 Master：")
    print("=" * 60)
    print(f"  AGENT_CARD_ID={card_id}")
    print(f"  AGENT_TOKEN={token}")
    print()
    print("启动命令（在 agentfuture 目录下执行）：")
    print(f'  AGENT_CARD_ID={card_id} AGENT_TOKEN={token} python3 start_agent_jianghu.py')
    print("=" * 60)
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
