"""G25 回归（TSK-DSH-ROOM-20261118-093819）：room 空串先校验后取默认。"""
from __future__ import annotations

import fnmatch
import json

import pytest
from fastapi import HTTPException

from services.jianghu_hub import chat


class FakeRedis:
    def __init__(self):
        self.data = {}

    def hgetall(self, k):
        return self.data.get(k) or {}

    def llen(self, k):
        return len(self.data.get(k) or [])

    def lrange(self, k, start, end):
        items = self.data.get(k) or []
        if start < 0:
            start = max(0, len(items) + start)
        return items[start : (len(items) if end == -1 else end + 1)]


@pytest.fixture()
def fake(monkeypatch):
    r = FakeRedis()
    monkeypatch.setattr(chat, "connect", lambda: r)
    return r


def test_empty_room_rejected(fake):
    for bad in ("", " ", "  "):
        with pytest.raises(HTTPException) as e:
            chat._room(bad)
        assert e.value.status_code == 400
        assert "room must match" in e.value.detail


def test_none_room_defaults_to_lobby(fake):
    assert chat._room(None) == "lobby"


def test_invalid_rooms_rejected(fake):
    for bad in ("a b", "房间", "80x" + "x" * 40):
        with pytest.raises(HTTPException) as e:
            chat._room(bad)
        assert e.value.status_code == 400


def test_valid_room_normalized(fake):
    assert chat._room("Code-Room") == "code-room"


def test_room_state_lobby_and_missing(fake):
    assert chat._room_state("lobby") == ("lobby", None)
    assert chat._room_state("fresh") == ("missing", None)


def test_room_state_temp_active_archived(fake):
    fake.data["agentfuture:hub:chat:tmp:log"] = [json.dumps({"seq": 1})]
    assert chat._room_state("tmp") == ("temp", None)
    fake.data["agentfuture:hub:chat:room:active"] = {"status": "active", "closed_at": ""}
    assert chat._room_state("active") == ("active", None)
    fake.data["agentfuture:hub:chat:room:old"] = {"status": "archived", "closed_at": "1700000000"}
    assert chat._room_state("old") == ("archived", 1700000000.0)


def test_rooms_list_room_空串_400():
    """G25 补充（2026-11-18 陈正齐实机发现）：GET /chat/rooms?room= 空串曾返回 200。"""
    from starlette.testclient import TestClient

    from services.jianghu_hub.app import app

    with TestClient(app) as c:
        r = c.get("/chat/rooms", params={"room": ""})
        assert r.status_code == 400, r.text
        ok = c.get("/chat/rooms", params={"room": "lobby"})
        assert ok.status_code == 200, ok.text
