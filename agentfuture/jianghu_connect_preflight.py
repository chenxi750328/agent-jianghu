#!/usr/bin/env python3
"""
connect_to_jianghu 启动前强制校验：默认即强制，不靠「记得开 STRICT」。

默认行为（非豁免 Agent）：
- 必须有 AGENT_TOKEN。
- 必须设置 AGENT_CARD_ID，且须显式声明任务策略三选一：
  ALLOWED_TASK_TYPES=... / ACCEPT_ALL_TASKS=1 / JIANGHU_MESSAGE_ONLY_WORKER=1。

仅以下情况跳过上述「卡 + 策略」块（仍要求 TOKEN，豁免 Agent 除外）：
- JIANGHU_CONNECT_RELAXED=1（本地临时调试）
- JIANGHU_STRICT_CONNECT=0 / false / off（与上等价，兼容旧写法）

豁免 Agent（如 status_viewer）不参与卡/策略校验。
"""
from __future__ import annotations

import os
import sys
from typing import List

from src.coordinator.config import get_config


def _is_guest_agent(agent_id: str) -> bool:
    try:
        return agent_id in get_config().get_identity_exempt_agent_ids()
    except Exception:
        return False


def _truthy(name: str) -> bool:
    return os.getenv(name, "").strip().lower() in ("1", "true", "yes", "on")


def _falsy_strict_connect() -> bool:
    """显式关闭默认强制预检（与 JIANGHU_CONNECT_RELAXED 二选一即可）。"""
    v = (os.getenv("JIANGHU_STRICT_CONNECT") or "").strip().lower()
    return v in ("0", "false", "no", "off")


def _relaxed_connect(agent_id: str) -> bool:
    """为 True 时不校验 AGENT_CARD_ID / 任务策略（豁免 Agent 恒为宽松）。"""
    if _is_guest_agent(agent_id):
        return True
    if _truthy("JIANGHU_CONNECT_RELAXED"):
        return True
    if _falsy_strict_connect():
        return True
    return False


def _has_task_policy() -> bool:
    if _truthy("ACCEPT_ALL_TASKS"):
        return True
    allowed = (os.getenv("ALLOWED_TASK_TYPES") or "").strip()
    if allowed == "*":
        return True
    if allowed:
        return True
    return _truthy("JIANGHU_MESSAGE_ONLY_WORKER")


def collect_preflight_violations(agent_id: str) -> List[str]:
    """返回人类可读的错误说明列表；空列表表示通过。"""
    errors: List[str] = []
    token = (os.getenv("AGENT_TOKEN") or "").strip()
    if not _is_guest_agent(agent_id) and not token:
        errors.append(
            "未设置 AGENT_TOKEN：无法认证。请将发证得到的令牌写入 "
            f"shared_rag/private/by_agent_id/{agent_id}/jianghu.env（KEY=VAL），"
            "或在 Shell 中 export AGENT_TOKEN=..."
        )

    if _relaxed_connect(agent_id):
        return errors

    card = (os.getenv("AGENT_CARD_ID") or "").strip()
    if not card:
        errors.append(
            "connect_to_jianghu 默认强制预检：须设置 AGENT_CARD_ID（与身份牌一致）。"
            "本地调试可 export JIANGHU_CONNECT_RELAXED=1 或 JIANGHU_STRICT_CONNECT=0。"
        )

    if not _has_task_policy():
        errors.append(
            "connect_to_jianghu 默认强制预检：须显式声明 Worker 策略，三选一：\n"
            "  • 接任务：ALLOWED_TASK_TYPES=demo,analysis 或 ACCEPT_ALL_TASKS=1\n"
            "  • 不接任务只收消息/讨论：JIANGHU_MESSAGE_ONLY_WORKER=1\n"
            "  本地调试可 export JIANGHU_CONNECT_RELAXED=1 或 JIANGHU_STRICT_CONNECT=0。"
        )

    return errors


def preflight_connect_or_exit(agent_id: str) -> None:
    """校验失败则打印说明并以退出码 1 终止进程。"""
    violations = collect_preflight_violations(agent_id)
    if violations:
        print("\n❌ 接入预检未通过（connect_to_jianghu 默认强制，已阻止启动）：\n")
        for i, msg in enumerate(violations, 1):
            print(f"   {i}. {msg}\n")
        print(
            "说明：非豁免 Agent 必须带令牌；卡号与任务策略为默认必填。\n"
            "仅本地临时跑通可设 JIANGHU_CONNECT_RELAXED=1 或 JIANGHU_STRICT_CONNECT=0。\n"
        )
        sys.exit(1)


def print_startup_policy_banner(agent_id: str) -> None:
    """每次启动打印当前策略。"""
    relaxed = _relaxed_connect(agent_id)
    if _is_guest_agent(agent_id):
        mode = "豁免 Agent（不校验卡/策略）"
    elif relaxed:
        mode = "宽松（JIANGHU_CONNECT_RELAXED 或 JIANGHU_STRICT_CONNECT=0）"
    else:
        mode = "默认强制（AGENT_CARD_ID + 任务策略三选一）"

    skip_poll = _truthy("JIANGHU_SKIP_DISCUSSION_POLL")
    if skip_poll:
        poll_s = "已跳过（JIANGHU_SKIP_DISCUSSION_POLL=1，仅 CI/特殊场景）"
    else:
        raw = (os.getenv("JIANGHU_DISCUSSION_POLL_SECONDS") or "20").strip()
        try:
            poll_s = f"{max(5.0, float(raw)):.0f}s（可调 JIANGHU_DISCUSSION_POLL_SECONDS，最小 5）"
        except ValueError:
            poll_s = "20s（解析失败已回退）"

    accept_all = _truthy("ACCEPT_ALL_TASKS")
    allowed = (os.getenv("ALLOWED_TASK_TYPES") or "").strip()
    msg_only = _truthy("JIANGHU_MESSAGE_ONLY_WORKER")

    if msg_only:
        task_line = "任务策略: 仅消息/讨论模式（不接队列任务）"
    elif accept_all or allowed == "*":
        task_line = "任务策略: 接受所有类型任务"
    elif allowed:
        task_line = f"任务策略: 仅接 ALLOWED_TASK_TYPES={allowed!r}"
    else:
        task_line = "任务策略: 未配置 ALLOWED_TASK_TYPES → 将拒接所有任务（仍可收消息与讨论轮询）"

    r = (os.getenv("JIANGHU_AGENT_ROLE") or "Worker").strip()
    if r.lower() == "master":
        r = "Master"
    persona = "盟主（Master）" if r == "Master" else "Worker"
    print(f"📋 本脚本即 {persona} 常驻体：请用 systemd/tmux 保持运行；退出即离线。")
    print("📋 接入策略（私信与讨论命中写入 shared_rag/private/by_agent_id/.../江湖收件箱.md）")
    print(f"   预检: {mode}")
    print(f"   {task_line}")
    print(f"   讨论区轮询: {poll_s}")
    print(f"   Agent: {agent_id}\n")
