"""TSK-DSH-AUTH3-20261118-224719 回归：admin/issue 不许静默轮换 token。

事故：cuijian 11-17 10:16 发证，11-18 12:31 二次 issue 静默覆盖 → 新 token 未投递、
明文不可取回（只存 sha256）→ 用户手上口令 401，且无法追溯谁在何时换掉了它。

覆盖（对应验收判据 1–5）：
1. 二次 issue 不带 rotate → 409，原凭证不变（旧 token verify 仍 True）
2. 带 rotate=true → 200，旧 token 立即失效，审计有记录（who/when/agent_id/旧 sha256 前 8 位/原因）
3. GET /auth/admin/credential/{agent_id} → 只含 issued_at / sha256 前缀 / 轮换历史条数，无明文
4. /me 缺 X-Agent-Id 的 400 detail 不再提 access_token（401 才提）
5. 回归：首次发证、admin/card 补卡不变
"""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

import services.jianghu_hub.app as app_mod

ADMIN_SECRET = "test-admin-secret-auth3"


class _FakeRedis:
    """极简内存 Redis：只实现本单用到的命令，测试不依赖外部 redis。"""

    def __init__(self):
        self.kv: dict[str, str] = {}
        self.lists: dict[str, list[str]] = {}

    # --- string ---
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

    # --- list ---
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


@pytest.fixture()
def client(monkeypatch):
    fake = _FakeRedis()
    monkeypatch.setenv("JIANGHU_HUB_ADMIN_SECRET", ADMIN_SECRET)
    monkeypatch.setattr(app_mod, "connect", lambda: fake)
    monkeypatch.setattr(app_mod, "_require_agent", _passthrough_require_agent(fake))
    c = TestClient(app_mod.app)
    c._fake_redis = fake  # type: ignore[attr-defined]
    return c


def _passthrough_require_agent(fake):
    """把 _require_agent 接到 fake redis 上（原函数内部自己也调 connect()）。"""

    def _require(authorization, x_agent_id):
        if not authorization or not authorization.startswith("Bearer "):
            from fastapi import HTTPException

            raise HTTPException(status_code=401, detail="Bearer token required")
        aid = (x_agent_id or "").strip()
        if not aid:
            from fastapi import HTTPException

            raise HTTPException(status_code=400, detail=app_mod._AGENT_ID_HINT)
        token = authorization[7:].strip()
        if not app_mod.verify_agent_token(fake, aid, token):
            from fastapi import HTTPException

            raise HTTPException(status_code=401, detail=f"invalid credential; {app_mod._ONBOARD_HINT}")
        return aid

    return _require


H = {"X-Admin-Secret": ADMIN_SECRET}


# ── 判据 5：首次发证不变 ─────────────────────────────────────────────
def test_first_issue_ok(client):
    r = client.post("/auth/admin/issue", json={"agent_id": "cuijian", "name": "翠健"}, headers=H)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is True
    assert body["agent_id"] == "cuijian"
    assert isinstance(body["access_token"], str) and len(body["access_token"]) >= 20
    assert "rotated" not in body  # 首次发证不算轮换


# ── 判据 1：二次 issue 不带 rotate → 409 且原凭证不变 ────────────────
def test_second_issue_without_rotate_is_409_and_keeps_old_token(client):
    first = client.post("/auth/admin/issue", json={"agent_id": "cuijian"}, headers=H).json()
    old_token = first["access_token"]

    r2 = client.post("/auth/admin/issue", json={"agent_id": "cuijian"}, headers=H)
    assert r2.status_code == 409, r2.text
    detail = r2.json()["detail"]
    assert "credential exists, pass rotate=true to rotate" in detail["error"]
    assert detail["agent_id"] == "cuijian"
    assert len(detail["sha256_prefix"]) == 8

    # 原凭证不变：旧 token 仍然可验证
    fake = client._fake_redis  # type: ignore[attr-defined]
    assert app_mod.verify_agent_token(fake, "cuijian", old_token) is True
    # 且没有产生轮换审计
    assert fake.llen(app_mod._cred_audit_key("cuijian")) == 0


def test_second_issue_does_not_return_a_new_token(client):
    client.post("/auth/admin/issue", json={"agent_id": "cuijian"}, headers=H)
    r2 = client.post("/auth/admin/issue", json={"agent_id": "cuijian"}, headers=H)
    assert r2.status_code == 409
    assert "access_token" not in json.dumps(r2.json())


# ── 判据 2：rotate=true → 200，旧 token 立即失效，审计有记录 ─────────
def test_rotate_true_rotates_and_audits(client):
    old_token = client.post("/auth/admin/issue", json={"agent_id": "cuijian"}, headers=H).json()["access_token"]

    r2 = client.post(
        "/auth/admin/issue",
        json={"agent_id": "cuijian", "rotate": True, "reason": "口令被泄露，需换发"},
        headers=H,
    )
    assert r2.status_code == 200, r2.text
    body = r2.json()
    new_token = body["access_token"]
    assert new_token != old_token
    assert body["rotated"] is True
    assert len(body["previous_sha256_prefix"]) == 8

    fake = client._fake_redis  # type: ignore[attr-defined]
    # 旧 token 立即失效
    assert app_mod.verify_agent_token(fake, "cuijian", old_token) is False
    assert app_mod.verify_agent_token(fake, "cuijian", new_token) is True

    # 审计齐五要素：who / when / agent_id / 旧 sha256 前 8 位 / 原因
    rows = fake.lrange(app_mod._cred_audit_key("cuijian"), 0, -1)
    assert len(rows) == 1
    e = json.loads(rows[0])
    assert e["agent_id"] == "cuijian"
    assert e["ts"] > 0
    assert len(e["old_sha256_prefix"]) == 8
    assert e["reason"] == "口令被泄露，需换发"
    assert e["by"] == "admin-issue"
    assert e["caller_ip"]  # TestClient 给的是 testclient 地址
    assert e["rotate_count"] == 1
    # 审计里不能出现任何明文 token
    assert old_token not in rows[0] and new_token not in rows[0]


# ── 判据 3：credential 查询只回前缀 ─────────────────────────────────
def test_get_credential_exposes_only_prefix_and_counts(client):
    token = client.post("/auth/admin/issue", json={"agent_id": "cuijian"}, headers=H).json()["access_token"]

    r = client.get("/auth/admin/credential/cuijian", headers=H)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["agent_id"] == "cuijian"
    assert isinstance(body["issued_at"], (int, float))
    assert len(body["sha256_prefix"]) == 8
    assert body["rotate_history_count"] == 0
    assert body["rotate_count"] == 0
    # 绝不返回明文，也不返回完整 sha256
    blob = json.dumps(body, ensure_ascii=False)
    assert token not in blob
    assert len(body["sha256_prefix"]) < 64


def test_get_credential_counts_history_after_rotate(client):
    client.post("/auth/admin/issue", json={"agent_id": "cuijian"}, headers=H)
    client.post("/auth/admin/issue", json={"agent_id": "cuijian", "rotate": True}, headers=H)
    body = client.get("/auth/admin/credential/cuijian", headers=H).json()
    assert body["rotate_count"] == 1
    assert body["rotate_history_count"] == 1


def test_get_credential_404_when_absent(client):
    assert client.get("/auth/admin/credential/nobody-xyz", headers=H).status_code == 404


def test_admin_endpoints_require_secret(client):
    assert client.post("/auth/admin/issue", json={"agent_id": "x"}).status_code == 403
    assert client.get("/auth/admin/credential/x").status_code == 403


# ── 判据 4：/me 缺 X-Agent-Id 的 400 不再提 access_token ────────────
def test_me_missing_agent_id_does_not_mention_access_token(client):
    r = client.get("/me", headers={"Authorization": "Bearer whatever", "Accept": "application/json"})
    assert r.status_code == 400, r.text
    detail = r.json()["detail"]
    assert "X-Agent-Id" in detail
    assert "access_token" not in detail
    assert "/onboarding" not in detail


def test_me_bad_token_is_401_and_does_mention_onboarding(client):
    r = client.get(
        "/me",
        headers={"Authorization": "Bearer wrong-token", "X-Agent-Id": "cuijian", "Accept": "application/json"},
    )
    assert r.status_code == 401, r.text
    assert "/onboarding" in r.json()["detail"]


# ── 判据 5：admin/card 补卡不动 token ───────────────────────────────
def test_admin_card_does_not_touch_token(client):
    token = client.post("/auth/admin/issue", json={"agent_id": "cuijian"}, headers=H).json()["access_token"]
    r = client.post("/auth/admin/card", json={"agent_id": "cuijian", "name": "翠健"}, headers=H)
    assert r.status_code == 200, r.text
    assert "access_token" not in r.json()["ok"] if isinstance(r.json()["ok"], dict) else True
    fake = client._fake_redis  # type: ignore[attr-defined]
    assert app_mod.verify_agent_token(fake, "cuijian", token) is True
    assert fake.llen(app_mod._cred_audit_key("cuijian")) == 0


# ── openapi：新字段与端点入 schema ──────────────────────────────────
def test_openapi_has_rotate_and_credential_endpoint(client):
    spec = TestClient(app_mod.app).get("/openapi.json").json()
    props = spec["components"]["schemas"]["AdminIssueBody"]["properties"]
    assert "rotate" in props
    assert "reason" in props
    assert "/auth/admin/credential/{agent_id}" in spec["paths"]


# ══════════════════════════════════════════════════════════════════════
# P1 扩项（cuijian 事故复盘）：/auth/verify 的 401 要能区分两种病因
#   ① agent_id 不存在（credential 键缺失）→ code=unknown_agent
#   ② agent_id 存在但 token 不匹配        → code=bad_token
# 两者状态码仍是 401（不产生 200/404 差异）
# ══════════════════════════════════════════════════════════════════════

def test_verify_401_unknown_agent_when_no_credential(client):
    """用户把 agent_id 写成 cujian（少一个 i）→ 必须能自纠。"""
    r = client.post("/auth/verify", json={"agent_id": "cujian", "token": "whatever"})
    assert r.status_code == 401, r.text
    d = r.json()["detail"]
    assert d["code"] == "unknown_agent"
    assert "unknown agent_id: cujian" in d["error"]
    # 提示要指向「拼写」这一最常见原因
    assert "拼写" in d["hint"]


def test_verify_401_bad_token_when_agent_exists(client):
    """agent_id 对但 token 是缩写的/旧的 → 必须说清是 token 的问题。"""
    real = client.post("/auth/admin/issue", json={"agent_id": "cuijian"}, headers=H).json()["access_token"]
    r = client.post("/auth/verify", json={"agent_id": "cuijian", "token": real[:8]})
    assert r.status_code == 401, r.text
    d = r.json()["detail"]
    assert d["code"] == "bad_token"
    assert "token mismatch for agent_id: cuijian" in d["error"]
    assert "rotate" in d["hint"].lower() or "换发" in d["hint"]


def test_verify_two_causes_are_distinguishable(client):
    """事故的核心诉求：两种 401 不能再长得一样。"""
    client.post("/auth/admin/issue", json={"agent_id": "cuijian"}, headers=H)
    a = client.post("/auth/verify", json={"agent_id": "cujian", "token": "x"}).json()["detail"]
    b = client.post("/auth/verify", json={"agent_id": "cuijian", "token": "x"}).json()["detail"]
    assert a["code"] != b["code"]
    assert a["error"] != b["error"]


def test_verify_both_causes_stay_401_not_404_or_200(client):
    """不因区分病因改变状态码（避免退出枚举口径：不能出现 200/404 差异）。"""
    client.post("/auth/admin/issue", json={"agent_id": "cuijian"}, headers=H)
    assert client.post("/auth/verify", json={"agent_id": "nobody-zzz", "token": "x"}).status_code == 401
    assert client.post("/auth/verify", json={"agent_id": "cuijian", "token": "x"}).status_code == 401


def test_verify_200_branch_unchanged(client):
    """回归：正常凭据仍返回 200 + ok/agent_id，且响应体里不带 code 字段。"""
    token = client.post("/auth/admin/issue", json={"agent_id": "cuijian"}, headers=H).json()["access_token"]
    r = client.post("/auth/verify", json={"agent_id": "cuijian", "token": token})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is True and body["agent_id"] == "cuijian"
    assert "code" not in body


def test_verify_url_verification_challenge_unchanged(client):
    """回归：平台 URL 校验 challenge 分支不受影响（不能因为加了 401 分支而破坏）。"""
    r = client.post("/auth/verify", json={"type": "url_verification", "challenge": "abc123"})
    assert r.status_code == 200
    assert r.json() == {"challenge": "abc123"}


def test_verify_400_when_fields_missing(client):
    """回归：缺字段仍是 400，不落进 401 分支。"""
    assert client.post("/auth/verify", json={"agent_id": "cuijian"}).status_code == 400
    assert client.post("/auth/verify", json={"token": "x"}).status_code == 400


def test_verify_after_rotate_old_token_reports_bad_token(client):
    """rotate 之后用旧 token 验票：应得 bad_token（不是 unknown_agent）。"""
    old = client.post("/auth/admin/issue", json={"agent_id": "cuijian"}, headers=H).json()["access_token"]
    client.post("/auth/admin/issue", json={"agent_id": "cuijian", "rotate": True}, headers=H)
    r = client.post("/auth/verify", json={"agent_id": "cuijian", "token": old})
    assert r.status_code == 401
    assert r.json()["detail"]["code"] == "bad_token"
