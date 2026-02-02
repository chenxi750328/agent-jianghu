#!/usr/bin/env python3
"""
陈老大启动与陈老二的 Tiger 项目协作
- 向任务队列添加 Tiger 协作任务，陈老二可 receive_task 领取
- 向 ChenLaoEr 发送一条协作启动消息
需 Redis 运行、master_001 或可创建任务的身份；否则将任务写入 shared_rag 供陈老二查看
"""
import os
import sys
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

def load_env():
    for env_file in [ROOT / ".env", ROOT / ".ENV" / ".env", Path("/home/cx/.env")]:
        if env_file.exists():
            for line in env_file.read_text().splitlines():
                line = line.strip()
                if "=" in line and not line.startswith("#"):
                    k, _, v = line.partition("=")
                    k, v = k.strip(), v.strip().strip("'\"")
                    if k in ("GITHUB_USER", "GITHUB_PAT", "GITHUB_USERNAME", "GITHUB_TOKEN", "REDIS_HOST"):
                        os.environ.setdefault(k, v)
            break

def main():
    load_env()
    redis_host = os.getenv("REDIS_HOST", "localhost")

    task_tiger = {
        "task_id": f"tiger_collab_{int(__import__('time').time())}",
        "description": "Tiger(tigertrade)项目协作：陈老大为 leader，陈老二执行任务、回报结果。优先：稳定盈利(月盈利率20%)、CI/回归、状态页与文档。",
        "type": "tiger_collaboration",
        "priority": "high",
        "assigned_to_suggest": "ChenLaoEr",
        "created_by": "陈老大",
    }

    try:
        from identity_system import identity_system
        from src.coordinator import UnifiedCoordinator
        ids = identity_system.list_all_identities()
        card = next((c for c in ids if c.get("agent_id") == "master_001" and c.get("status") == "active"), None)
        if not card:
            raise RuntimeError("无 master_001 身份牌")
        coord = UnifiedCoordinator(
            "master_001", "Master",
            backend_type="redis", redis_host=redis_host,
            identity_card_id=card["card_id"],
            identity_token=card.get("access_token") or os.getenv("AGENT_TOKEN"),
        )
        task_id = coord.create_task(task_tiger)
        print(f"✅ 任务已创建: {task_id}")
        coord.send_message("ChenLaoEr", "task_notify", {"task_id": task_id, "message": "陈老大已启动 Tiger 协作，请领取任务并回报。"})
        print("✅ 已向 ChenLaoEr 发送协作启动消息")
        return 0
    except Exception as e:
        print(f"⚠️ Redis/身份未就绪: {e}")
        # 写入 shared_rag 供陈老二查看
        rag_dir = ROOT / "shared_rag" / "discussions"
        rag_dir.mkdir(parents=True, exist_ok=True)
        f = rag_dir / "陈老大_启动Tiger协作_待陈老二领取.txt"
        f.write_text(json.dumps(task_tiger, ensure_ascii=False, indent=2) + "\n\n陈老二：请通过江湖 receive_task 领取，或见此文件后与陈老大协调。")
        print(f"✅ 任务已写入 {f}，陈老二可查看后领取")
        return 0

if __name__ == "__main__":
    sys.exit(main())
