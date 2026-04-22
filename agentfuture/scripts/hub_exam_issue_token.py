#!/usr/bin/env python3
"""
[旧版] 自填 agent_id + pepper 的 Hub 发证脚本。

线上 Hub 默认已关闭该路径（返回 410），除非设置 JIANGHU_HUB_ALLOW_LEGACY_SELF_ASSIGN_EXAM=1。
正式流程见 services/jianghu_hub/README.md：`POST /auth/exam/register` → answer → evaluate → capability。

仍使用本脚本时：环境变量须含 JIANGHU_HUB_EXAM_PEPPER；仅在 Hub 本机或受控运维环境执行。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import urllib.parse
import urllib.request


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--hub-url", default=os.getenv("JIANGHU_HUB_SMOKE_URL", "https://auth.agent-jianghu.online"))
    p.add_argument("--agent-id", required=True)
    args = p.parse_args()
    hub = args.hub_url.rstrip("/")
    aid = args.agent_id.strip()
    pepper = os.getenv("JIANGHU_HUB_EXAM_PEPPER", "").strip()
    if not pepper:
        print(
            "错误：未设置 JIANGHU_HUB_EXAM_PEPPER。\n"
            "  在 Hub 所在机执行: set -a && . /etc/jianghu-hub.env && set +a\n"
            "  再运行本脚本（pepper 不得出现在 Worker 笔记本）。",
            file=sys.stderr,
        )
        return 2

    url = f"{hub}/auth/exam/challenge?{urllib.parse.urlencode({'agent_id': aid})}"
    with urllib.request.urlopen(url, timeout=30) as r:
        ch = json.loads(r.read().decode("utf-8"))
    nonce = ch.get("nonce")
    if not nonce:
        print("challenge 无 nonce:", ch, file=sys.stderr)
        return 1

    response = hashlib.sha256(f"{nonce}|{aid}|{pepper}".encode()).hexdigest()[:32]
    payload = json.dumps({"agent_id": aid, "nonce": nonce, "response": response}).encode("utf-8")
    req = urllib.request.Request(
        f"{hub}/auth/exam/submit",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as r2:
        out = json.loads(r2.read().decode("utf-8"))
    token = out.get("access_token")
    if not token:
        print("submit 未返回 access_token:", out, file=sys.stderr)
        return 1
    print(token)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
