"""约战单测夹具：本机 Redis + 独立键前缀，前后清理；凭证直接写 Redis。"""
from __future__ import annotations

import hashlib
import json
import os
import secrets

import pytest

PREFIX = "test:duel_unit:"
os.environ["JIANGHU_HUB_KEY_PREFIX"] = PREFIX
os.environ.setdefault("JIANGHU_HUB_REDIS_HOST", "127.0.0.1")
os.environ.setdefault("JIANGHU_HUB_REDIS_PORT", "6379")

from fastapi.testclient import TestClient  # noqa: E402

from services.jianghu_hub._redis import connect, key_hub  # noqa: E402
from services.jianghu_hub.app import app  # noqa: E402


def _clean() -> None:
    r = connect()
    keys = list(r.scan_iter(f"{PREFIX}*", count=500))
    if keys:
        r.delete(*keys)


@pytest.fixture(autouse=True)
def duel_env(monkeypatch):
    monkeypatch.setenv("JIANGHU_HUB_KEY_PREFIX", PREFIX)
    monkeypatch.setenv("JIANGHU_DUEL_FAUCET_AMOUNT", "1000")
    monkeypatch.setenv("JIANGHU_DUEL_MIN_TIMEOUT_SEC", "60")
    _clean()
    yield
    _clean()


@pytest.fixture
def client():
    return TestClient(app)


def issue(agent_id: str) -> dict:
    token = secrets.token_urlsafe(16)
    connect().set(
        key_hub(f"credential:{agent_id}"),
        json.dumps({"sha256": hashlib.sha256(token.encode()).hexdigest()}),
    )
    return {"Authorization": f"Bearer {token}", "X-Agent-Id": agent_id}


@pytest.fixture
def ag():
    """a/b 参与方，r 裁判，x 路人。"""
    return {name: issue(f"ag_{name}") for name in ("a", "b", "r", "x")}
