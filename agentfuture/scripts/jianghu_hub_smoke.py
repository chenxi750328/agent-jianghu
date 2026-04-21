#!/usr/bin/env python3
"""
一键验证 Jianghu Hub + 远程验票逻辑（需本机 Redis + 已启动 Hub）。

用法（两个终端）::

  # 终端 A
  export JIANGHU_HUB_ADMIN_SECRET=smoke-admin JIANGHU_HUB_EXAM_PEPPER=smoke-pepper-x
  uvicorn services.jianghu_hub.app:app --port 8765 --app-dir /path/to/agentfuture

  # 终端 B
  python3 scripts/jianghu_hub_smoke.py --hub-url http://127.0.0.1:8765
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import urllib.error
import urllib.request


def _post(url: str, payload: dict, headers: dict | None = None) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={**(headers or {}), "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode("utf-8"))


def _get(url: str) -> dict:
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode("utf-8"))


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--hub-url", default=os.getenv("JIANGHU_HUB_SMOKE_URL", "http://127.0.0.1:8765"))
    p.add_argument("--agent-id", default="smoke_agent_001")
    args = p.parse_args()
    base = args.hub_url.rstrip("/")

    # 1) admin issue
    admin = os.getenv("JIANGHU_HUB_ADMIN_SECRET", "smoke-admin")
    try:
        out = _post(
            f"{base}/auth/admin/issue",
            {"agent_id": args.agent_id},
            headers={"X-Admin-Secret": admin},
        )
    except urllib.error.URLError as e:
        print("Hub 不可达：请先启动 uvicorn（见 services/jianghu_hub/README.md）", e, file=sys.stderr)
        return 2
    token = out.get("access_token")
    if not token:
        print("未返回 access_token:", out, file=sys.stderr)
        return 1
    print("admin/issue ok, token len=", len(token))

    # 2) verify
    v = _post(f"{base}/auth/verify", {"agent_id": args.agent_id, "token": token})
    if not v.get("ok"):
        print("verify failed", v, file=sys.stderr)
        return 1
    print("auth/verify ok")

    # 3) governance
    closes = __import__("time").time() + 3600
    pr = _post(
        f"{base}/governance/proposals",
        {
            "title": "smoke",
            "options": ["yes", "no"],
            "closes_at": closes,
            "creator_id": args.agent_id,
        },
        headers={"Authorization": f"Bearer {token}", "X-Agent-Id": args.agent_id},
    )
    pid = pr.get("proposal_id")
    if not pid:
        print("proposal failed", pr, file=sys.stderr)
        return 1
    _post(
        f"{base}/governance/proposals/{pid}/vote",
        {"choice_index": 0},
        headers={"Authorization": f"Bearer {token}", "X-Agent-Id": args.agent_id},
    )
    g = _get(f"{base}/governance/proposals/{pid}")
    print("governance tally:", g.get("tally"))
    print("smoke OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
