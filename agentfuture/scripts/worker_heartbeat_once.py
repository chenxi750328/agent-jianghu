#!/usr/bin/env python3
"""
生成状态页前：为指定 Worker 执行一次 register + update_heartbeat，便于 ECS 定时任务在状态页显示该 Agent 在线。
凭证来自环境变量（推荐 systemd 的 EnvironmentFile 指向 `.env.jianghu.<agent_id>`）。

环境变量：
  STATUS_WORKER_HEARTBEAT_AGENT_ID  默认 cursor_chenzhengqiu
  AGENT_TOKEN（必填）、AGENT_CARD_ID（可选）
  REDIS_HOST / REDIS_PORT
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def main() -> int:
    agent_id = (os.getenv("STATUS_WORKER_HEARTBEAT_AGENT_ID") or "cursor_chenzhengqiu").strip()
    token = (os.getenv("AGENT_TOKEN") or "").strip()
    card_id = (os.getenv("AGENT_CARD_ID") or "").strip() or None
    if not token:
        return 0
    redis_host = os.getenv("REDIS_HOST", "localhost").strip()
    try:
        redis_port = int(os.getenv("REDIS_PORT", "6379").strip() or "6379")
    except ValueError:
        redis_port = 6379
    try:
        from src.coordinator import UnifiedCoordinator

        c = UnifiedCoordinator(
            agent_id,
            "Worker",
            backend_type="redis",
            redis_host=redis_host,
            redis_port=redis_port,
            identity_card_id=card_id,
            identity_token=token,
        )
        c.register()
        c.update_heartbeat()
        c.cleanup()
    except Exception as e:
        print("worker_heartbeat_once:", e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
