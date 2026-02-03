#!/usr/bin/env python3
"""本机即 master：在生成状态页前打一次 master_001 心跳，使状态页显示 master 在线。"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def get_master_credentials():
    card_id = os.getenv("AGENT_CARD_ID", "").strip() or os.getenv("CARD_ID", "").strip()
    token = os.getenv("AGENT_TOKEN", "").strip() or os.getenv("AGENT_ACCESS_TOKEN", "").strip()
    if card_id and token:
        return card_id, token
    try:
        from identity_system import identity_system
        ids = identity_system.list_all_identities()
        card = next((c for c in ids if c.get("agent_id") == "master_001" and c.get("status") == "active"), None)
        if not card:
            return None, None
        token = card.get("access_token") or ""
        if not token:
            new = identity_system.issue_new_token("master_001")
            token = (new or {}).get("access_token", "")
        if card.get("card_id") and token:
            return card["card_id"], token
    except Exception:
        pass
    return None, None


def main():
    card_id, token = get_master_credentials()
    if not card_id or not token:
        return 0  # 无 master 凭证时静默跳过，不报错
    redis_host = os.environ.get("REDIS_HOST", "localhost")
    try:
        from src.coordinator import UnifiedCoordinator
        c = UnifiedCoordinator(
            "master_001", "Master",
            backend_type="redis", redis_host=redis_host,
            identity_card_id=card_id, identity_token=token,
        )
        c.register()
        c.update_heartbeat()
        c.cleanup()
    except Exception as e:
        print("master 心跳一次失败:", e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
