"""飞书开放平台：tenant_access_token、群聊发文本。"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any

FEISHU_BASE = "https://open.feishu.cn/open-apis"


class FeishuClient:
    def __init__(self, app_id: str, app_secret: str) -> None:
        self.app_id = app_id.strip()
        self.app_secret = app_secret.strip()
        self._token: str | None = None
        self._token_expire_at: float = 0.0

    def get_tenant_access_token(self) -> str:
        now = time.time()
        if self._token and now < self._token_expire_at - 60:
            return self._token
        url = f"{FEISHU_BASE}/auth/v3/tenant_access_token/internal"
        body = json.dumps({"app_id": self.app_id, "app_secret": self.app_secret}).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if data.get("code") != 0:
            raise RuntimeError(f"feishu token error: {data}")
        self._token = data["tenant_access_token"]
        exp = int(data.get("expire", 7200))
        self._token_expire_at = now + exp
        return self._token

    def send_text_to_chat(self, chat_id: str, text: str) -> dict[str, Any]:
        """群聊发文本：receive_id_type=chat_id。"""
        token = self.get_tenant_access_token()
        # 文档：POST /open-apis/im/v1/messages?receive_id_type=chat_id
        q = "receive_id_type=chat_id"
        url = f"{FEISHU_BASE}/im/v1/messages?{q}"
        payload = {
            "receive_id": chat_id,
            "msg_type": "text",
            "content": json.dumps({"text": text}, ensure_ascii=False),
        }
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=raw,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json; charset=utf-8",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            err = e.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"feishu send HTTP {e.code}: {err}") from e
