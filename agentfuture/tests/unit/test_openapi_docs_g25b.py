"""G25 扩项回归：openapi 文档如实（meeting_id pattern/maxLength；auth 头 required）。"""
from __future__ import annotations

from fastapi.testclient import TestClient

import services.jianghu_hub.app as app_mod


def _spec():
    return TestClient(app_mod.app).get("/openapi.json").json()


def test_room_create_meeting_id_schema():
    sch = _spec()["components"]["schemas"]["RoomCreate"]["properties"]["meeting_id"]
    assert sch.get("pattern") == "^[a-z0-9_-]{1,32}$"
    assert sch.get("maxLength") == 32
    assert sch.get("minLength") == 1


def test_auth_headers_marked_required():
    paths = _spec()["paths"]
    for p in ("/chat/rooms", "/chat/rooms/{room_id}/close"):
        params = paths[p]["post"].get("parameters") or []
        heads = {str(x.get("name") or "").lower(): x for x in params}
        assert heads["authorization"]["required"] is True, p
        assert heads["x-agent-id"]["required"] is True, p
