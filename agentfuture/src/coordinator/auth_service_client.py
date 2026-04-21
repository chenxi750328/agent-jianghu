"""调用独立认证服务（Jianghu Hub）校验 access_token。"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
def verify_via_auth_service(
    base_url: str,
    agent_id: str,
    token: str,
    timeout: float = 10.0,
    verify_path: str = "/auth/verify",
) -> bool:
    """
    POST {base_url}{verify_path} with JSON {agent_id, token}.
    200 且 body.ok True 视为通过。
    """
    url = base_url.rstrip("/") + verify_path
    payload = json.dumps({"agent_id": agent_id, "token": token}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                return False
            body = json.loads(resp.read().decode("utf-8"))
            return bool(body.get("ok"))
    except (urllib.error.HTTPError, urllib.error.URLError, json.JSONDecodeError, TimeoutError):
        return False
