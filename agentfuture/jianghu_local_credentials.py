#!/usr/bin/env python3
"""
江湖接入凭证（按 Agent 分文件）。

- 项目根 `agentfuture/.env`：只放机器级/共享配置（如 REDIS_PASSWORD、GitHub PAT），**不要**放各 AG 的 AGENT_TOKEN。
- 每个 AG 的令牌放在私有 RAG：`shared_rag/private/by_agent_id/<agent_id>/jianghu.env`
  或（与身份证 `agent_name` 一致时）`shared_rag/private/<名称>/jianghu.env`。
- 可选覆盖：`AGENT_JIANGHU_ENV_FILE=/绝对路径/jianghu.env`（优先读取）。
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import FrozenSet, Optional

AGENTFUTURE_ROOT = Path(__file__).resolve().parent

# 从项目根 .env 合并时跳过（应由各 AG 的 jianghu.env 提供）
SKIP_AGENT_SECRET_KEYS: FrozenSet[str] = frozenset(
    {
        "AGENT_CARD_ID",
        "CARD_ID",
        "AGENT_TOKEN",
        "AGENT_ACCESS_TOKEN",
    }
)


def merge_dotenv_file(
    path: Path,
    *,
    skip_keys: Optional[FrozenSet[str]] = None,
    only_if_unset: bool = True,
) -> int:
    """解析 KEY=VAL 风格 .env 并入 os.environ。返回新写入的键数量。"""
    skip_keys = skip_keys or frozenset()
    if not path.is_file():
        return 0
    n = 0
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, _, v = line.partition("=")
            k = k.strip()
            if k in skip_keys:
                continue
            v = v.strip().strip('"').strip("'")
            if not k:
                continue
            if only_if_unset and os.environ.get(k, "").strip():
                continue
            os.environ[k] = v
            n += 1
    return n


def load_project_dotenv_skip_agent_secrets() -> None:
    """加载 agentfuture/.env，但不从该文件注入各 AG 的 CARD/TOKEN（避免多人共用一仓时混用）。"""
    path = AGENTFUTURE_ROOT / ".env"
    if path.is_file():
        merge_dotenv_file(path, skip_keys=SKIP_AGENT_SECRET_KEYS, only_if_unset=True)


def credential_file_candidates(agent_id: str) -> list[Path]:
    paths: list[Path] = []
    override = (os.getenv("AGENT_JIANGHU_ENV_FILE") or "").strip()
    if override:
        paths.append(Path(override).expanduser())
    paths.append(
        AGENTFUTURE_ROOT
        / "shared_rag"
        / "private"
        / "by_agent_id"
        / agent_id
        / "jianghu.env"
    )
    try:
        from identity_system import identity_system

        rec = identity_system.get_id_card(agent_id)
        name = (rec or {}).get("agent_name")
        if isinstance(name, str) and name.strip():
            p = (
                AGENTFUTURE_ROOT
                / "shared_rag"
                / "private"
                / name.strip()
                / "jianghu.env"
            )
            if p not in paths:
                paths.append(p)
    except Exception:
        pass
    return paths


def load_agent_jianghu_credentials(agent_id: str) -> Optional[Path]:
    """
    从私有 RAG 加载该 Agent 的 AGENT_CARD_ID / AGENT_TOKEN 等。
    返回第一个命中的文件路径；均未命中返回 None。
    """
    for p in credential_file_candidates(agent_id):
        if p.is_file():
            merge_dotenv_file(p, skip_keys=frozenset(), only_if_unset=True)
            return p.resolve()
    return None
