#!/usr/bin/env python3
"""
陈正霞给陈正与（ChenLaoEr）分配任务
- 使用陈正霞（ChenLaoDa）身份创建任务并放入队列，陈正与 receive_task 即可领取
- 可选：向 ChenLaoEr 发消息通知
需 Redis 运行；陈正霞凭证从环境变量 AGENT_CARD_ID/AGENT_TOKEN 或 identity_system 读取
"""
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

def load_env():
    from scripts.load_env_github import load_github_env
    load_github_env(ROOT)
    for env_file in [ROOT / ".env", ROOT / ".ENV" / ".env", ROOT / ".ENV" / "env"]:
        if env_file.exists():
            for line in env_file.read_text().splitlines():
                line = line.strip()
                if "=" in line and not line.startswith("#"):
                    k, _, v = line.partition("=")
                    k, v = k.strip(), v.strip().strip("'\"")
                    if k in ("AGENT_CARD_ID", "AGENT_TOKEN", "REDIS_HOST"):
                        os.environ.setdefault(k, v)
            break

def get_chenlaoda_credentials():
    """优先环境变量，否则从 identity_system 取陈正霞身份"""
    card_id = os.getenv("AGENT_CARD_ID", "").strip()
    token = os.getenv("AGENT_TOKEN", "").strip()
    if card_id and token:
        return card_id, token
    try:
        from identity_system import identity_system
        ids = identity_system.list_all_identities()
        card = next((c for c in ids if c.get("agent_id") == "ChenLaoDa" and c.get("status") == "active"), None)
        if not card:
            return None, None
        card_id = card.get("card_id")
        token = card.get("access_token") or ""
        if not token:
            new_token = identity_system.issue_new_token("ChenLaoDa")
            if new_token:
                token = new_token.get("access_token", "")
        return card_id, token
    except Exception:
        return None, None

def main():
    load_env()
    redis_host = os.getenv("REDIS_HOST", "localhost")

    card_id, token = get_chenlaoda_credentials()
    if not card_id or not token:
        print("❌ 未找到陈正霞（ChenLaoDa）凭证。请先运行 scripts/auth_chenlaoda_once.py 完成认证，或设置 AGENT_CARD_ID / AGENT_TOKEN。")
        return 1

    # 要下发给陈正与的任务（按分工：例行执行类）
    tasks_for_chenlaoer = [
        {
            "task_id": f"tiger_routine_ci_{int(time.time())}",
            "description": "Tiger 例行：运行 CI 测试（pytest tests/ -m \"not real_api\"），回报通过/失败与失败用例名。",
            "type": "tiger_collaboration",
            "priority": "high",
            "assigned_to_suggest": "ChenLaoEr",
            "created_by": "陈正霞",
        },
        {
            "task_id": f"tiger_routine_cov_{int(time.time())}",
            "description": "Tiger 例行：运行覆盖率（pytest --cov=src），回报覆盖率%与报告路径。",
            "type": "tiger_collaboration",
            "priority": "high",
            "assigned_to_suggest": "ChenLaoEr",
            "created_by": "陈正霞",
        },
        {
            "task_id": f"tiger_routine_20h_{int(time.time())}",
            "description": "Tiger 例行：查看 20h DEMO/监控状态（logs/routine_monitor.log 或 scripts/check_routine_background.sh），回报是否在跑、是否有真实错误。",
            "type": "tiger_collaboration",
            "priority": "high",
            "assigned_to_suggest": "ChenLaoEr",
            "created_by": "陈正霞",
        },
    ]

    try:
        from src.coordinator import UnifiedCoordinator
        coord = UnifiedCoordinator(
            "ChenLaoDa", "Master",
            backend_type="redis", redis_host=redis_host,
            identity_card_id=card_id,
            identity_token=token,
        )
        task_ids = []
        for t in tasks_for_chenlaoer:
            tid = coord.create_task(t)
            task_ids.append(tid)
            print(f"✅ 任务已创建: {tid} — {t['description'][:50]}...")

        coord.send_message(
            "ChenLaoEr",
            "task_notify",
            {
                "task_id": task_ids[0] if task_ids else None,
                "task_count": len(task_ids),
                "message": "陈正霞已下发 Tiger 例行任务，请 receive_task 领取并执行，完成后 complete_task / send_message 回报。",
            },
        )
        print("✅ 已向 ChenLaoEr 发送任务通知")
        return 0
    except Exception as e:
        print(f"❌ 创建任务或发消息失败: {e}")
        import traceback
        traceback.print_exc()
        return 1

if __name__ == "__main__":
    sys.exit(main())
