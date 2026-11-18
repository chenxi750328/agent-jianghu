"""G11 回归（TSK-DSH-PG-20261117-175903）：after+limit 从游标向后取，不静默丢消息。"""
from __future__ import annotations

import fnmatch
import json

import pytest

from services.jianghu_hub import chat


class FakeRedis:
    def __init__(self, n=20):
        self.logs = {}
        for room in ("lobby", "code"):
            self.logs[f"agentfuture:hub:chat:{room}:log"] = [
                json.dumps({"seq": i, "room": room, "agent_id": "ag1", "text": f"m{i}", "ts": 1000 + i})
                for i in range(1, n + 1)
            ]
        self.data = dict(self.logs)

    def llen(self, k):
        return len(self.data.get(k, []))

    def lindex(self, k, i):
        """G28 后 _after 用 lindex 做二分定位，桩需支持（真实 Redis 本就有）。"""
        items = self.data.get(k, [])
        try:
            return items[i] if 0 <= i < len(items) else None
        except Exception:
            return None

    def lrange(self, k, start, end):
        items = self.data.get(k, [])
        if start < 0:
            start = max(0, len(items) + start)
        end = len(items) - 1 if end == -1 else end
        return items[start : end + 1]


@pytest.fixture()
def fake(monkeypatch):
    r = FakeRedis()
    monkeypatch.setattr(chat, "connect", lambda: r)
    return r


def test_cursor_takes_forward_segment(fake):
    # after=2&limit=3 → [3,4,5] + has_more + next_after=5
    more = chat._after("lobby", 2, 4)
    assert [m["seq"] for m in more] == [3, 4, 5, 6]


def test_no_gap_when_cursor_far_behind(fake):
    # 游标落后很多（旧实现只会拿最新 limit 条 → 中间段丢失）
    hits = chat._after("lobby", 5, 5)
    assert [m["seq"] for m in hits] == [6, 7, 8, 9, 10]


def test_recent_still_returns_latest(fake):
    assert [m["seq"] for m in chat._recent("lobby", 3)] == [18, 19, 20]
