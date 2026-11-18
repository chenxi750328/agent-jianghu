"""G30 回归（TSK-DSH-GOV-20261118-170145）：governance closes_at 范围 + 回显 + schema。

不连 Redis：用 TestClient + monkeypatch 的 connect()/鉴权替身，只验校验分支与 schema。
"""
from __future__ import annotations

import time

import pytest
from starlette.testclient import TestClient

import services.jianghu_hub.app as app_mod


class FakeRedis:
    def __init__(self):
        self.h = {}
        self.z = {}

    def hset(self, k, mapping=None, **kw):
        self.h.setdefault(k, {}).update(mapping or {})
        return 1

    def zadd(self, k, mapping):
        self.z.setdefault(k, {}).update(mapping)
        return 1

    def exists(self, k):
        return 1 if k in self.h else 0

    def hgetall(self, k):
        return dict(self.h.get(k, {}))


@pytest.fixture()
def client(monkeypatch):
    fake = FakeRedis()
    monkeypatch.setattr(app_mod, "connect", lambda: fake)
    monkeypatch.setattr(app_mod, "_require_agent", lambda a, x: "probe_g30")
    return TestClient(app_mod.app)


def _body(closes_at, **kw):
    d = {"title": "t", "options": ["a", "b"], "closes_at": closes_at, "creator_id": "probe_g30"}
    d.update(kw)
    return d


def test_closes_at_milliseconds_400(client):
    r = client.post("/governance/proposals", json=_body(int(time.time()) * 1000),
                    headers={"Authorization": "Bearer x", "X-Agent-Id": "probe_g30"})
    assert r.status_code == 400, r.text
    assert "milliseconds" in r.json()["detail"]


def test_closes_at_past_400(client):
    r = client.post("/governance/proposals", json=_body(int(time.time()) - 3600),
                    headers={"Authorization": "Bearer x", "X-Agent-Id": "probe_g30"})
    assert r.status_code == 400, r.text
    assert "past" in r.json()["detail"]


def test_closes_at_too_far_400(client):
    r = client.post("/governance/proposals", json=_body(int(time.time()) + 400 * 86400),
                    headers={"Authorization": "Bearer x", "X-Agent-Id": "probe_g30"})
    assert r.status_code == 400, r.text
    assert "too far" in r.json()["detail"]


def test_closes_at_ok_echoes_fields(client):
    c = int(time.time()) + 600
    r = client.post("/governance/proposals", json=_body(c),
                    headers={"Authorization": "Bearer x", "X-Agent-Id": "probe_g30"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["closes_at"] == float(c)
    assert d["status"] == "open"
    assert d["creator_id"] == "probe_g30"


def test_openapi_closes_at_bounds_and_p1():
    spec = app_mod.app.openapi()
    pr = spec["components"]["schemas"]["ProposalCreate"]["properties"]
    now = time.time()
    assert pr["closes_at"]["minimum"] <= now - 60 + 5
    assert pr["closes_at"]["maximum"] >= now + 365 * 86400 - 5
    assert "毫秒" in pr["closes_at"]["description"]
    assert pr["title"].get("maxLength") == 200
    assert pr["options"].get("maxItems") == 20
    for path, method in (("/governance/proposals", "post"),
                         ("/governance/proposals/{proposal_id}/vote", "post")):
        op = spec["paths"][path][method]
        for code in ("400", "401", "403"):
            assert code in op["responses"], (path, code)
        assert all(p.get("required") is True for p in (op.get("parameters") or []) if p.get("in") == "header")
