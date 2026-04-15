#!/usr/bin/env python3
"""将 IM 文本转发为江湖公共讨论（与 send_discussion --broadcast 一致）。"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

# agentfuture 根目录
ROOT = Path(__file__).resolve().parent.parent.parent


def relay_broadcast(
    topic: str,
    content: str,
    *,
    sender_agent_id: str | None = None,
    notify_online: bool = False,
) -> tuple[bool, str]:
    """
    调用本目录上一级的 send_discussion.py，提交到 discussions:pending（白板）。
    返回 (成功, 日志或 stderr 摘要)。
    """
    sender = (sender_agent_id or os.environ.get("IM_BRIDGE_AGENT_ID") or "master_001").strip()
    topic = (topic or "[IM]").strip()[:500]
    content = (content or "").strip()
    if not content:
        return False, "empty content"

    cmd = [
        sys.executable,
        str(ROOT / "scripts" / "send_discussion.py"),
        "--sender",
        sender,
        "--broadcast",
        "--topic",
        topic,
        "--content",
        content,
    ]
    if notify_online:
        cmd.append("--notify")

    env = os.environ.copy()
    # 与 send_discussion 一致：从 agentfuture/.env 注入（子进程继承当前已 export 的变量）
    proc = subprocess.run(
        cmd,
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    out = (proc.stdout or "") + (proc.stderr or "")
    if proc.returncode == 0:
        return True, out.strip() or "ok"
    return False, out.strip() or f"exit {proc.returncode}"
