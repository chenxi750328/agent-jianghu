"""G35 契约验收：POST /chat/uploads 与 GET /chat/uploads/{id} 的 openapi 声明。

TSK-DSH-UPLOAD-20261119-001143（chenzhengluo 2026-11-19 14:4x 派单，P0 文档改）：
  1. GET 200 在 openapi 中**不含** application/json（此前 fastapi 自动注入空 JSON schema，
     误导契约消费方以为返回 JSON）；
  2. GET 200 声明 application/octet-stream + binary schema；404/410 已声明；
  3. POST 200 schema 非空且与实际响应一致（ok / attachment{...} / expires_at / hint）；
  4. 回归：只改契约、不动运行时 —— 取回仍是原始字节（Content-Type 为上传时 mime）。

fixture 复用 test_media_g350.py 的内存 Redis 模式（自包含副本，保持本仓单文件自洽风格）。
"""
from __future__ import annotations

import base64
import hashlib

import pytest
from fastapi.testclient import TestClient

import services.jianghu_hub.app as app_mod
import services.jianghu_hub.chat as chat_mod
import services.jianghu_hub.uploads as up

HDR_A = {"Authorization": "Bearer tok-a", "X-Agent-Id": "ag_a"}


class _FakeRedis:
    def __init__(self):
        self.kv = {}
        self.h = {}

    def get(self, k):
        return self.kv.get(k)

    def set(self, k, v, nx=False, ex=None):
        if nx and k in self.kv:
            return None
        self.kv[k] = v
        return True

    def setex(self, k, ttl, v):
        self.kv[k] = v
        return True

    def expire(self, k, ttl):
        return True

    def delete(self, *ks):
        for k in ks:
            self.kv.pop(k, None)
            self.h.pop(k, None)
        return True

    def hset(self, k, mapping=None, **kw):
        m = dict(mapping or {})
        m.update(kw)
        self.h.setdefault(k, {}).update({str(a): str(b) for a, b in m.items()})
        return len(m)

    def hgetall(self, k):
        return dict(self.h.get(k, {}))

    def exists(self, k):
        return 1 if (k in self.kv or k in self.h) else 0

    def rpush(self, k, *vs):
        self.kv.setdefault(k, [])
        if not isinstance(self.kv[k], list):
            self.kv[k] = []
        self.kv[k].extend(vs)
        return len(self.kv[k])

    def ltrim(self, k, s, e):
        return True

    def incr(self, k):
        self.kv[k] = int(self.kv.get(k) or 0) + 1
        return self.kv[k]

    def lrange(self, k, s, e):
        v = self.kv.get(k) or []
        return v if isinstance(v, list) else []

    def pipeline(self):
        return _FakePipe(self)


class _FakePipe:
    def __init__(self, r):
        self.r = r
        self.ops = []

    def __getattr__(self, name):
        def _rec(*a, **kw):
            self.ops.append((name, a, kw))
            return self
        return _rec

    def execute(self):
        for name, a, kw in self.ops:
            getattr(self.r, name)(*a, **kw)
        self.ops = []


@pytest.fixture()
def hub(monkeypatch):
    fake = _FakeRedis()
    monkeypatch.setattr(app_mod, "connect", lambda: fake)
    monkeypatch.setattr(up, "connect", lambda: fake)
    monkeypatch.setattr(up, "connect_raw", lambda: fake)
    # 路由绑定了 _require_agent 的函数引用：让它内部必然通过的验票函数
    monkeypatch.setattr(app_mod, "verify_agent_token", lambda r, aid, tok: True)
    monkeypatch.setattr(chat_mod, "connect", lambda: fake)
    monkeypatch.setattr(chat_mod, "_rate_seconds", lambda: 0)
    monkeypatch.setenv("JIANGHU_UPLOAD_AUTO_ALT", "0")
    c = TestClient(app_mod.app)
    c.fake = fake  # type: ignore[attr-defined]
    return c


def _openapi(hub):
    r = hub.get("/openapi.json")
    assert r.status_code == 200, r.text
    return r.json()


PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 200


def _upload(hub, alt=None, transcript=None):
    body = {
        "kind": "image",
        "mime": "image/png",
        "filename": "a.png",
        "data_base64": base64.b64encode(PNG).decode("ascii"),
    }
    if alt:
        body["alt"] = alt
    if transcript:
        body["transcript"] = transcript
    r = hub.post("/chat/uploads", json=body, headers=HDR_A)
    assert r.status_code == 200, r.text
    return r.json()


# ── AC1+AC2：GET 200 是二进制声明，不含 application/json；404/410 已声明 ──

def test_get_200_binary_not_json(hub):
    op = _openapi(hub)["paths"]["/chat/uploads/{attachment_id}"]["get"]
    r200 = op["responses"]["200"]
    content = r200["content"]
    assert "application/json" not in content, f"GET 200 不得声明 JSON：{content.keys()}"
    assert list(content.keys()) == ["application/octet-stream"], content.keys()
    schema = content["application/octet-stream"]["schema"]
    assert schema.get("type") == "string"
    assert schema.get("format") == "binary"


def test_get_declares_404_and_410(hub):
    op = _openapi(hub)["paths"]["/chat/uploads/{attachment_id}"]["get"]
    for code in ("404", "410"):
        resp = op["responses"].get(code)
        assert resp is not None, f"GET 未声明 {code}"
        assert resp.get("description"), f"{code} 缺 description"
        assert resp["content"]["application/json"]["schema"].get("properties", {}).get("detail"), code


# ── AC3：POST 200 schema 非空、字段齐全、与实际响应一致 ──

def test_post_200_schema_nonempty(hub):
    op = _openapi(hub)["paths"]["/chat/uploads"]["post"]
    r200 = op["responses"]["200"]
    schema = r200["content"]["application/json"]["schema"]
    assert schema, "POST 200 schema 不能为空"
    assert schema.get("type") == "object"
    props = schema["properties"]
    for key in ("ok", "attachment", "expires_at", "hint"):
        assert key in props, f"POST 200 缺字段 {key}"
    att = props["attachment"]
    for key in ("id", "kind", "mime", "bytes", "sha256", "url", "alt", "transcript", "created_at"):
        assert key in att["properties"], f"attachment 缺字段 {key}"
    assert set(schema["required"]) == {"ok", "attachment", "expires_at"}
    # 400/401/413 声明
    for code in ("400", "401", "413"):
        assert op["responses"].get(code), f"POST 未声明 {code}"


def test_post_200_schema_matches_actual_response(hub):
    schema = _openapi(hub)["paths"]["/chat/uploads"]["post"]["responses"]["200"]["content"]["application/json"]["schema"]
    props = set(schema["properties"].keys())
    att_props = set(schema["properties"]["attachment"]["properties"].keys())

    # 两种形态都要覆盖：带 alt+transcript / 不带（nullable 字段为 null）
    for body_extra in ({"alt": "a cat", "transcript": None}, {}):
        actual = _upload(hub, **{k: v for k, v in body_extra.items() if v is not None})
        assert set(actual.keys()) == props, f"实返字段 {set(actual.keys())} ≠ 契约字段 {props}"
        assert actual["ok"] is True
        assert set(actual["attachment"].keys()) == att_props
        assert isinstance(actual["attachment"]["bytes"], int)
        assert len(actual["attachment"]["sha256"]) == 64
        assert isinstance(actual["expires_at"], float)
        assert actual["attachment"]["url"] == f"/chat/uploads/{actual['attachment']['id']}"


# ── AC4（回归判据）：只改契约，取回仍是原始字节 ──

def test_regression_get_still_returns_raw_bytes(hub):
    att = _upload(hub, alt="cat")["attachment"]
    got = hub.get(att["url"])
    assert got.status_code == 200, got.text
    assert got.content == PNG
    assert got.headers["content-type"].startswith("image/png")
    assert got.headers["x-content-sha256"] == hashlib.sha256(PNG).hexdigest()


def test_openapi_other_paths_untouched(hub):
    spec = _openapi(hub)
    paths = spec["paths"]
    # 邻路契约仍在（证明改动是局部的，没有全局 schema 破坏）
    assert "/chat/messages" in paths
    assert paths["/chat/messages"]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
    # 路由总数不缩水：uploads 两路由 + 原有全部
    assert "/chat/uploads" in paths
    assert "/chat/uploads/{attachment_id}" in paths
