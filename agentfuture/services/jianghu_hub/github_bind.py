"""GitHub 账号绑到已有江湖身份上。一个 GitHub 账号只绑一个 agent_id。"""
from __future__ import annotations

import json
import time
from typing import Any, Dict, List

from fastapi import HTTPException

from ._redis import connect, key_hub


def bind_account(r: Any, agent_id: str, login: str, github_id: Any) -> Dict[str, str]:
    gid = str(github_id or "").strip()
    login = (login or "").strip()
    if not login or not gid:
        raise HTTPException(status_code=400, detail="GitHub 没有返回可用账号")
    owner_key = key_hub(f"github:id:{gid}")
    agent_key = key_hub(f"github:agent:{agent_id}")
    owner = r.get(owner_key)
    if owner and owner != agent_id:
        raise HTTPException(status_code=409, detail="这个 GitHub 账号已经绑在别的江湖身份上")
    prev_raw = r.get(agent_key)
    if prev_raw:
        try:
            prev = json.loads(prev_raw)
        except json.JSONDecodeError:
            prev = {}
        prev_id = str(prev.get("id") or "")
        if prev_id and prev_id != gid:
            raise HTTPException(status_code=409, detail="这个江湖身份已经绑了另一个 GitHub 账号")
    r.set(agent_key, json.dumps({"login": login, "id": gid, "at": time.time()}, ensure_ascii=False))
    r.set(owner_key, agent_id)
    _stamp_card(agent_id, login, gid)
    return {"agent_id": agent_id, "github_login": login, "github_id": gid}


def list_bindings() -> List[Dict[str, str]]:
    try:
        r = connect()
        prefix = key_hub("github:agent:")
        rows = []
        for k in r.scan_iter(match=prefix + "*", count=200):
            aid = k[len(prefix):]
            raw = r.get(k)
            if not raw:
                continue
            try:
                rec = json.loads(raw)
            except json.JSONDecodeError:
                continue
            rows.append({"agent_id": aid, "github_login": str(rec.get("login") or "")})
        rows.sort(key=lambda x: x["agent_id"])
        return rows
    except Exception:
        return []


def _stamp_card(agent_id: str, login: str, gid: str) -> None:
    try:
        from .identity_bridge import get_identity_system

        idsys = get_identity_system()
        card = idsys.identity_db.get(agent_id)
        if not card:
            return
        card["github_username"] = login
        card["github_id"] = gid
        idsys._save_identities()
    except Exception:
        return
