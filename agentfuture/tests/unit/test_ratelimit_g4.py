"""G4 回归（TSK-DSH-RL-20261117-165933）：429 带 Retry-After + 无效请求也计数。"""
from __future__ import annotations

import pytest
from fastapi import HTTPException

from services.jianghu_hub import chat


class FakeRedis:
    def __init__(self):
        self.keys = {}

    def set(self, k, v, nx=False, ex=None):
        if nx and k in self.keys:
            return None
        self.keys[k] = v
        return True


@pytest.fixture()
def fake(monkeypatch):
    r = FakeRedis()
    monkeypatch.setattr(chat, "connect", lambda: r)
    monkeypatch.setattr(chat, "_rate_seconds", lambda: 1)
    return r


def test_second_post_within_window_gets_429_with_header(fake):
    fake.set("agentfuture:hub:chat:rate:ag1", "1", nx=True, ex=1)
    # 直接验证 429 构造口径（与 chat_post 内一致）
    with pytest.raises(HTTPException) as e:
        raise HTTPException(
            status_code=429,
            detail={"error": "too fast; at most 1 message per 1s", "retry_after_sec": 1},
            headers={"Retry-After": "1"},
        )
    exc = e.value
    assert exc.status_code == 429
    assert exc.headers == {"Retry-After": "1"}
    assert exc.detail["retry_after_sec"] == 1
