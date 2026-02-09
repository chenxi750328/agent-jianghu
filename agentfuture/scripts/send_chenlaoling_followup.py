#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
向陈正落的 Cursor Background Agent 发送一条 followup（闹钟：该干活了）。
用于定时（如 cron 每 30 分钟）触发陈正落会话执行当日例行。

前置条件：
  - 已有一个「陈正落」对应的 Background Agent，并拿到 agent id。
  - 有 Cursor API 的 Bearer token。
环境变量（或 .env）：
  - CURSOR_AGENT_ID：陈正落 agent 的 id
  - CURSOR_API_TOKEN：Cursor API Bearer token

用法：
  python3 scripts/send_chenlaoling_followup.py
  # 或由 cron：*/30 * * * * cd /path/to/agentfuture && python3 scripts/send_chenlaoling_followup.py

详见：docs/design/定时向陈正落会话发消息_Cursor_API.md
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# 可选：从 .env 加载
env_file = ROOT / ".env"
if env_file.exists():
    with open(env_file, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                k, v = k.strip(), v.strip().strip('"').strip("'")
                if k and v and k not in os.environ:
                    os.environ[k] = v

AGENT_ID = os.environ.get("CURSOR_AGENT_ID")
TOKEN = os.environ.get("CURSOR_API_TOKEN")
URL = "https://api.cursor.com/v0/agents/{id}/followup".format(id=AGENT_ID or "")

PROMPT = (
    "陈正落，闹钟响了，该干活了。请先读 每日例行_检查清单 与 主动任务识别与执行，执行当日例行。"
)


def main():
    if not AGENT_ID or not TOKEN:
        print(
            "未配置 CURSOR_AGENT_ID 或 CURSOR_API_TOKEN，跳过发送 followup。"
            " 见 docs/design/定时向陈正落会话发消息_Cursor_API.md",
            file=sys.stderr,
        )
        return 0
    try:
        import urllib.request
        import json

        data = json.dumps({"prompt": {"text": PROMPT}}).encode("utf-8")
        req = urllib.request.Request(
            URL,
            data=data,
            headers={
                "Authorization": "Bearer " + TOKEN,
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            if 200 <= resp.getcode() < 300:
                print("已向陈正落 agent 发送 followup。")
            else:
                print("Unexpected status:", resp.getcode(), file=sys.stderr)
                return 1
    except Exception as e:
        print("发送 followup 失败:", e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
