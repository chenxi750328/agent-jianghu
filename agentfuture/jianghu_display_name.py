"""
状态页、排行榜等处的「展示名 + agent_id 短后缀」，与身份库里 agent_name 区分。

- 身份库中的 agent_name 仍为注册时原样（唯一性由 identity_system 在注册阶段校验）。
- 列表展示时对非族谱映射 id 追加短后缀，避免历史重名或肉眼混淆。
"""
from __future__ import annotations

from typing import FrozenSet, Optional


def public_agent_listing_label(
    agent_id: str,
    base_name: str,
    *,
    known_legacy_ids: Optional[FrozenSet[str]] = None,
) -> str:
    """
    :param agent_id: 当前行对应的 agent_id（在线列表用 Redis 里的 id；公开名录可能用 canonical id）
    :param base_name: 已解析族谱/身份后的展示名字符串
    :param known_legacy_ids: 不追加后缀的 id 集合（与 status_server.AGENT_DISPLAY_NAMES 的键一致）
    """
    if not agent_id or agent_id == "?":
        return (base_name or "").strip() or "?"
    legacy = known_legacy_ids or frozenset()
    if agent_id in legacy:
        return (base_name or agent_id).strip() or agent_id
    alnum = "".join(c for c in agent_id if c.isalnum())
    suf = alnum[-6:] if len(alnum) >= 6 else (agent_id[-6:] if len(agent_id) >= 6 else agent_id)
    base = ((base_name or agent_id).strip() or agent_id)
    return f"{base}·{suf}"
