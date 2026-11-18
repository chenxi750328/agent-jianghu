"""TSK-DEL-0354 回归：_store_credential 三条写路径统一 409+rotate 语义。

口径：VP 2026-11-19 AUTH3 收尾裁定（OTHER-CREDENTIAL-WRITERS）——
- admin/issue 已实现「已有凭据 + 未传 rotate → 409（原 token 有效）；rotate=true → 换发+审计」
  （TSK-DSH-AUTH3-20261118-224719，参考实现）；
- 本单补齐 /auth/exam/capability 与 /auth/exam/submit（补考/重发路径）同语义。

验收判据（台账 TSK-DEL-0354）：
① 两 exam 端点已有凭据且未传 rotate → 409（detail 与 admin/issue 同形）；
② 显式 rotate=true 可正常换发（旧 token 立即失效）；
③ 三条路径轮换审计齐五要素（ts/agent_id/by/旧 sha256 前 8 位/reason），无明文 token；
④ hub unit 全量回归 passed（跑全量验证）。
"""
from __future__ import annotations

import hashlib
import json
import secrets
import types

import pytest
from fastapi.testclient import TestClient

import services.jianghu_hub.app as app_mod
import services.jianghu_hub.identity_bridge as identity_bridge

ADMIN_SECRET = "test-admin-secret-0354"
PEPPER = "test-pepper-0354"
AGENT = "exam-agent-0354"
TEST_ID = "test_0354"
H = {"X-Admin-Secret": ADMIN_SECRET}


class _FakeRedis:
    """极简内存 Redis：只实现本单用到的命令，测试不依赖外部 redis。

    （与 test_auth3_rotate_20261118.py 同款，自包含不跨测试模块引用。）
    """

    def __init__(self):
        self.kv: dict[str, str] = {}
        self.lists: dict[str, list[str]] = {}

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

    def delete(self, *ks):
        n = 0
        for k in ks:
            if k in self.kv:
                del self.kv[k]
                n += 1
            if k in self.lists:
                del self.lists[k]
                n += 1
        return n

    def rpush(self, k, *vs):
        self.lists.setdefault(k, []).extend(vs)
        return len(self.lists[k])

    def ltrim(self, k, start, end):
        vals = self.lists.get(k, [])
        n = len(vals)
        if start < 0:
            start = max(0, n + start)
        if end < 0:
            end = n + end
        self.lists[k] = vals[start : end + 1]
        return True

    def llen(self, k):
        return len(self.lists.get(k, []))

    def lrange(self, k, start, end):
        vals = self.lists.get(k, [])
        n = len(vals)
        if start < 0:
            start = max(0, n + start)
        if end < 0:
            end = n + end
        return vals[start : end + 1]


def _fake_idsys(issue_token: bool = True):
    """identity_system 桩：get_test / submit_capability_response / issue_id_card。

    issue_token=False 模拟「identity 已存在、issue_id_card 不再出新 token」
    （现网 rotate 场景的真实形态：已有凭据 ⇒ 已有 identity）。
    """
    return types.SimpleNamespace(
        get_test=lambda tid: (
            {"test_id": tid, "agent_id": AGENT, "agent_name": "考试代理"} if tid == TEST_ID else None
        ),
        submit_capability_response=lambda tid, aid, resp: {"ok": True},
        issue_id_card=lambda aid, name, tid: {
            "card_id": f"card-{aid}",
            "access_token": secrets.token_urlsafe(32) if issue_token else None,
        },
    )


@pytest.fixture()
def client(monkeypatch):
    fake = _FakeRedis()
    monkeypatch.setenv("JIANGHU_HUB_ADMIN_SECRET", ADMIN_SECRET)
    monkeypatch.setenv("JIANGHU_HUB_EXAM_PEPPER", PEPPER)
    monkeypatch.setenv("JIANGHU_HUB_ALLOW_LEGACY_SELF_ASSIGN_EXAM", "1")
    monkeypatch.setattr(app_mod, "connect", lambda: fake)
    c = TestClient(app_mod.app)
    c._fake_redis = fake  # type: ignore[attr-defined]
    return c


def _seed(client) -> str:
    """用参考实现 admin/issue 种一个已有凭据，返回旧 token。"""
    r = client.post("/auth/admin/issue", json={"agent_id": AGENT}, headers=H)
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def _register_nonce(fake, nonce: str = "nonce-0354") -> str:
    fake.setex(app_mod.key_hub(f"exam:nonce:{nonce}"), 600, AGENT)
    return nonce


def _expected_response(nonce: str, agent_id: str = AGENT) -> str:
    return hashlib.sha256(f"{nonce}|{agent_id}|{PEPPER}".encode()).hexdigest()[:32]


def _audit_rows(client) -> list:
    fake = client._fake_redis  # type: ignore[attr-defined]
    return fake.lrange(app_mod._cred_audit_key(AGENT), 0, -1)


# ── 判据①：已有凭据 + 未传 rotate → 409（与 admin/issue 同形），原凭证不变 ──
def test_capability_existing_credential_no_rotate_is_409(client, monkeypatch):
    monkeypatch.setattr(identity_bridge, "get_identity_system", lambda: _fake_idsys(issue_token=False))
    old = _seed(client)

    r = client.post("/auth/exam/capability", json={"test_id": TEST_ID, "response": "deadbeef"})
    assert r.status_code == 409, r.text
    d = r.json()["detail"]
    assert "credential exists, pass rotate=true to rotate" in d["error"]
    assert d["agent_id"] == AGENT
    assert isinstance(d["issued_at"], (int, float))
    assert len(d["sha256_prefix"]) == 8
    assert "rotate=true" in d["hint"]

    fake = client._fake_redis  # type: ignore[attr-defined]
    # 原凭证不变：旧 token 仍可验证；未产生审计；响应不含新 token
    assert app_mod.verify_agent_token(fake, AGENT, old) is True
    assert fake.llen(app_mod._cred_audit_key(AGENT)) == 0
    assert "access_token" not in json.dumps(r.json())


def test_submit_existing_credential_no_rotate_is_409_and_nonce_kept(client):
    old = _seed(client)
    fake = client._fake_redis  # type: ignore[attr-defined]
    nonce = _register_nonce(fake)

    r = client.post(
        "/auth/exam/submit",
        json={"agent_id": AGENT, "nonce": nonce, "response": _expected_response(nonce)},
    )
    assert r.status_code == 409, r.text
    d = r.json()["detail"]
    assert "credential exists, pass rotate=true to rotate" in d["error"]
    assert d["agent_id"] == AGENT
    assert len(d["sha256_prefix"]) == 8
    assert "rotate=true" in d["hint"]

    # 原凭证不变 + 无审计
    assert app_mod.verify_agent_token(fake, AGENT, old) is True
    assert fake.llen(app_mod._cred_audit_key(AGENT)) == 0
    # 409 时 nonce 不得被消耗——调用方可立即带 rotate=true 重试
    assert fake.get(app_mod.key_hub(f"exam:nonce:{nonce}")) == AGENT


# ── 判据②+③：rotate=true → 换发成功，旧 token 即失效，审计五要素 ──
def test_capability_rotate_true_reissues_and_invalidates_old(client, monkeypatch):
    monkeypatch.setattr(identity_bridge, "get_identity_system", lambda: _fake_idsys(issue_token=False))
    old = _seed(client)

    r = client.post(
        "/auth/exam/capability",
        json={"test_id": TEST_ID, "response": "deadbeef", "rotate": True},
    )
    assert r.status_code == 200, r.text
    new = r.json()["access_token"]
    assert new and new != old

    fake = client._fake_redis  # type: ignore[attr-defined]
    assert app_mod.verify_agent_token(fake, AGENT, old) is False
    assert app_mod.verify_agent_token(fake, AGENT, new) is True

    rows = _audit_rows(client)
    assert len(rows) == 1
    e = json.loads(rows[0])
    # 五要素：ts / agent_id / by / 旧 sha256 前 8 位 / reason
    assert e["ts"] > 0
    assert e["agent_id"] == AGENT
    assert e["by"] == "exam-capability"
    assert len(e["old_sha256_prefix"]) == 8
    assert e["reason"]
    assert e["rotate_count"] == 1
    # 审计无明文 token
    assert old not in rows[0] and new not in rows[0]


def test_capability_rotate_true_uses_card_token_when_fresh(client, monkeypatch):
    """identity 侧仍能出新 token 时（少见分支）：用卡上 token，语义一致。"""
    monkeypatch.setattr(identity_bridge, "get_identity_system", lambda: _fake_idsys(issue_token=True))
    old = _seed(client)

    r = client.post(
        "/auth/exam/capability",
        json={"test_id": TEST_ID, "response": "x", "rotate": True},
    )
    assert r.status_code == 200, r.text
    new = r.json()["access_token"]
    fake = client._fake_redis  # type: ignore[attr-defined]
    assert new != old
    assert app_mod.verify_agent_token(fake, AGENT, new) is True
    assert app_mod.verify_agent_token(fake, AGENT, old) is False
    assert len(_audit_rows(client)) == 1


def test_submit_rotate_true_reissues_and_invalidates_old(client):
    old = _seed(client)
    nonce = _register_nonce(client._fake_redis)  # type: ignore[attr-defined]

    r = client.post(
        "/auth/exam/submit",
        json={
            "agent_id": AGENT,
            "nonce": nonce,
            "response": _expected_response(nonce),
            "rotate": True,
            "reason": "补考重发",
        },
    )
    assert r.status_code == 200, r.text
    new = r.json()["access_token"]
    fake = client._fake_redis  # type: ignore[attr-defined]
    assert new != old
    assert app_mod.verify_agent_token(fake, AGENT, old) is False
    assert app_mod.verify_agent_token(fake, AGENT, new) is True

    rows = _audit_rows(client)
    assert len(rows) == 1
    e = json.loads(rows[0])
    assert e["by"] == "exam-submit"
    assert e["reason"] == "补考重发"
    assert len(e["old_sha256_prefix"]) == 8
    assert old not in rows[0] and new not in rows[0]


# ── 回归：首次发证（无已有凭据）行为不变，不写审计 ──────────────────
def test_capability_first_issue_unchanged_no_audit(client, monkeypatch):
    monkeypatch.setattr(identity_bridge, "get_identity_system", lambda: _fake_idsys(issue_token=True))
    r = client.post("/auth/exam/capability", json={"test_id": TEST_ID, "response": "x"})
    assert r.status_code == 200, r.text
    token = r.json()["access_token"]
    fake = client._fake_redis  # type: ignore[attr-defined]
    assert app_mod.verify_agent_token(fake, AGENT, token) is True
    assert fake.llen(app_mod._cred_audit_key(AGENT)) == 0  # 首次发证不算轮换


def test_submit_first_issue_unchanged_no_audit(client):
    nonce = _register_nonce(client._fake_redis)  # type: ignore[attr-defined]
    r = client.post(
        "/auth/exam/submit",
        json={"agent_id": AGENT, "nonce": nonce, "response": _expected_response(nonce)},
    )
    assert r.status_code == 200, r.text
    token = r.json()["access_token"]
    fake = client._fake_redis  # type: ignore[attr-defined]
    assert app_mod.verify_agent_token(fake, AGENT, token) is True
    assert fake.llen(app_mod._cred_audit_key(AGENT)) == 0


# ── openapi：两个 exam body 入 schema（rotate/reason 对外可见）──────
def test_openapi_exam_bodies_have_rotate_and_reason(client):
    spec = TestClient(app_mod.app).get("/openapi.json").json()
    for name in ("ExamCapabilityBody", "ExamSubmitBody"):
        props = spec["components"]["schemas"][name]["properties"]
        assert "rotate" in props, name
        assert "reason" in props, name
