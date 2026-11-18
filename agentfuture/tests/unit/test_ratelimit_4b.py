"""G4 4b 回归：非法 POST 也消耗限流配额，超窗返回 429（带 Retry-After）。"""
from __future__ import annotations

import types

import services.jianghu_hub.app as app_mod


def test_invalid_body_consumes_quota_and_429():
    keys = {}

    class R:
        def set(self, k, v, nx=False, ex=None):
            if nx and k in keys:
                return None
            keys[k] = v
            return True

    r = R()
    orig = (app_mod.connect, app_mod.verify_agent_token)
    app_mod.connect = lambda: r
    app_mod.verify_agent_token = lambda _r, aid, tok: aid == "ag1" and tok == "t"
    try:
        import asyncio

        req = types.SimpleNamespace(
            method="POST",
            url=types.SimpleNamespace(path="/chat/messages"),
            headers={"x-agent-id": "ag1", "authorization": "Bearer t"},
        )
        exc = types.SimpleNamespace(errors=lambda: [{"loc": ["body", "text"], "msg": "too short"}])
        resp1 = asyncio.get_event_loop().run_until_complete(app_mod._validation_as_400(req, exc))
        resp2 = asyncio.get_event_loop().run_until_complete(app_mod._validation_as_400(req, exc))
        assert resp1.status_code == 400
        assert resp2.status_code == 429
        assert resp2.headers.get("retry-after") == "1"
    finally:
        app_mod.connect, app_mod.verify_agent_token = orig
