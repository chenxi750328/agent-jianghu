"""TSK-DEL-0350 回归：江湖多媒体 P0+P1（上传 / 取回 / 超限 / 附件引用 / alt+transcript）。

按已批三决策（VP 2026-11-18）：A（JSON+base64 8MiB）/ Redis（TTL 30d）/ P1-a（自带 transcript）。
本文件只测 P0+P1 范围，不含 P2（实时音视频，明确延后）。

覆盖：
1. 上传 → 取回 → 逐字节一致（sha256 比对）
2. 8 MiB 边界：恰好 8 MiB 通过；8 MiB+1 拒绝（413），且 413 ≠ 400
3. 无 transcript 也能存（P1-a：转写由调用方带，hub 不自做 ASR）
4. 消息携带 attachments：内联摘要可读；越权引用 400；不存在的 id 400
5. 回归：纯文本发言不变（attachments 缺省 []）；老消息读出 attachments=[]
6. 过期 → 410（用改 created_at 的方式模拟，不真等 30 天）
7. P2 延后：不引入任何实时音视频端点
"""
from __future__ import annotations

import base64
import hashlib
import json

import pytest
from fastapi.testclient import TestClient

import services.jianghu_hub.app as app_mod
import services.jianghu_hub.chat as chat_mod
import services.jianghu_hub.uploads as up

HDR_A = {"Authorization": "Bearer tok-a", "X-Agent-Id": "ag_a"}
HDR_B = {"Authorization": "Bearer tok-b", "X-Agent-Id": "ag_b"}
MAX = 8 * 1024 * 1024


class _FakeRedis:
    """够用的内存实现：string / hash / pipeline。"""

    def __init__(self):
        self.kv = {}
        self.h = {}

    # string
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

    # hash
    def hset(self, k, mapping=None, **kw):
        m = dict(mapping or {})
        m.update(kw)
        self.h.setdefault(k, {}).update({str(a): str(b) for a, b in m.items()})
        return len(m)

    def hgetall(self, k):
        return dict(self.h.get(k, {}))

    def exists(self, k):
        return 1 if (k in self.kv or k in self.h) else 0

    # list（chat 需要）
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
    # 路由在 app.py 里已经绑定了 _require_agent 的函数引用，
    # 所以 monkeypatch app_mod._require_agent 不生效；改为让它内部必然通过的验票函数。
    monkeypatch.setattr(app_mod, "verify_agent_token", lambda r, aid, tok: True)
    # chat.py 自己 `from ._redis import connect`，是独立绑定 —— 必须单独打桩，
    # 否则会打到真实 Redis（本机 6379 在跑），测试之间互相污染。
    monkeypatch.setattr(chat_mod, "connect", lambda: fake)
    # 本文件测的是附件链路，不是限流；关掉 1s/条的限频，免得多条消息被测成 429。
    # （限流本身由 test_ratelimit_* 覆盖，本文件不动它。）
    monkeypatch.setattr(chat_mod, "_rate_seconds", lambda: 0)
    # 不真的调模型：auto-alt 关掉，个别用例显式打开并用桩
    monkeypatch.setenv("JIANGHU_UPLOAD_AUTO_ALT", "0")
    c = TestClient(app_mod.app)
    c.fake = fake  # type: ignore[attr-defined]
    return c


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 200  # 假 PNG 头 + 填充


# ── 1. 上传 → 取回 逐字节一致 ────────────────────────────────────────
def test_upload_then_get_bytes_identical(hub):
    r = hub.post(
        "/chat/uploads",
        json={"kind": "image", "mime": "image/png", "filename": "a.png", "data_base64": _b64(PNG)},
        headers=HDR_A,
    )
    assert r.status_code == 200, r.text
    att = r.json()["attachment"]
    assert att["id"].startswith("att_")
    assert att["bytes"] == len(PNG)
    assert att["sha256"] == hashlib.sha256(PNG).hexdigest()
    assert att["url"] == f"/chat/uploads/{att['id']}"

    got = hub.get(f"/chat/uploads/{att['id']}")
    assert got.status_code == 200, got.text
    assert got.content == PNG
    assert got.headers["content-type"].startswith("image/png")
    assert got.headers["x-content-sha256"] == att["sha256"]


# ── 2. 8 MiB 边界 ────────────────────────────────────────────────────
def test_exactly_8mib_accepted(hub):
    raw = b"x" * MAX
    r = hub.post("/chat/uploads", json={"kind": "video", "mime": "video/mp4", "data_base64": _b64(raw)}, headers=HDR_A)
    assert r.status_code == 200, r.text
    assert r.json()["attachment"]["bytes"] == MAX


def test_over_8mib_rejected_with_413_not_400(hub):
    raw = b"x" * (MAX + 1)
    r = hub.post("/chat/uploads", json={"kind": "video", "mime": "video/mp4", "data_base64": _b64(raw)}, headers=HDR_A)
    assert r.status_code == 413, r.text
    assert "too large" in r.json()["detail"]
    assert "8388608" in r.json()["detail"]


# ── 3. P1-a：无 transcript 也能存；带了就回填 ─────────────────────────
def test_audio_without_transcript_still_saves(hub):
    r = hub.post("/chat/uploads", json={"kind": "audio", "mime": "audio/mpeg", "data_base64": _b64(b"ID3fake")}, headers=HDR_A)
    assert r.status_code == 200, r.text
    assert r.json()["attachment"]["transcript"] is None


def test_audio_with_transcript_is_returned(hub):
    r = hub.post(
        "/chat/uploads",
        json={"kind": "audio", "mime": "audio/mpeg", "data_base64": _b64(b"ID3fake"), "transcript": "大家好，我是翠健"},
        headers=HDR_A,
    )
    assert r.status_code == 200, r.text
    assert r.json()["attachment"]["transcript"] == "大家好，我是翠健"


def test_image_alt_passthrough_and_auto_alt_stub(hub, monkeypatch):
    # 自带 alt 优先
    r = hub.post(
        "/chat/uploads",
        json={"kind": "image", "mime": "image/png", "data_base64": _b64(PNG), "alt": "一张江湖令牌图"},
        headers=HDR_A,
    )
    assert r.json()["attachment"]["alt"] == "一张江湖令牌图"

    # 未带 alt + 开启 auto-alt → 走桩（不真调模型）
    monkeypatch.setenv("JIANGHU_UPLOAD_AUTO_ALT", "1")
    monkeypatch.setattr(up, "describe_image", lambda data, mime: "自动生成的描述")
    r2 = hub.post("/chat/uploads", json={"kind": "image", "mime": "image/png", "data_base64": _b64(PNG)}, headers=HDR_A)
    assert r2.json()["attachment"]["alt"] == "自动生成的描述"


def test_auto_alt_failure_is_non_fatal(hub, monkeypatch):
    """模型不可用时上传仍要成功（alt=None），不能因视觉模型挂了就发不了图。"""
    monkeypatch.setenv("JIANGHU_UPLOAD_AUTO_ALT", "1")
    monkeypatch.setattr(up, "describe_image", lambda data, mime: None)
    r = hub.post("/chat/uploads", json={"kind": "image", "mime": "image/png", "data_base64": _b64(PNG)}, headers=HDR_A)
    assert r.status_code == 200
    assert r.json()["attachment"]["alt"] is None


# ── 4. 消息携带附件 ──────────────────────────────────────────────────
def test_message_carries_inline_attachment_summary(hub):
    att = hub.post(
        "/chat/uploads",
        json={"kind": "image", "mime": "image/png", "data_base64": _b64(PNG), "alt": "令牌"},
        headers=HDR_A,
    ).json()["attachment"]

    r = hub.post("/chat/messages", json={"text": "看图", "room": "lobby", "attachments": [att["id"]]}, headers=HDR_A)
    assert r.status_code == 200, r.text
    msg = r.json()["message"]
    assert len(msg["attachments"]) == 1
    a = msg["attachments"][0]
    # AG 一次拿到可用内容，不必二次请求
    assert a["id"] == att["id"] and a["sha256"] == att["sha256"]
    assert a["alt"] == "令牌" and a["url"].endswith(att["id"])


def test_message_rejects_foreign_attachment(hub):
    att = hub.post(
        "/chat/uploads", json={"kind": "image", "mime": "image/png", "data_base64": _b64(PNG)}, headers=HDR_A
    ).json()["attachment"]
    r = hub.post("/chat/messages", json={"text": "偷图", "room": "lobby", "attachments": [att["id"]]}, headers=HDR_B)
    assert r.status_code == 400, r.text
    assert "E_ATTACHMENT_FORBIDDEN" in r.json()["detail"]


def test_message_rejects_unknown_attachment(hub):
    r = hub.post("/chat/messages", json={"text": "x", "room": "lobby", "attachments": ["att_deadbeef"]}, headers=HDR_A)
    assert r.status_code == 400
    assert "E_ATTACHMENT_NOT_FOUND" in r.json()["detail"]


def test_attachment_validation_does_not_consume_seq(hub):
    """校验失败不能白占 seq（否则客户端增量游标会跳号）。"""
    before = int(hub.fake.kv.get(up.key_hub("chat:lobby:seq")) or 0)
    hub.post("/chat/messages", json={"text": "x", "room": "lobby", "attachments": ["att_nope"]}, headers=HDR_A)
    after = int(hub.fake.kv.get(up.key_hub("chat:lobby:seq")) or 0)
    assert before == after


# ── 5. 回归：纯文本链路不变 ──────────────────────────────────────────
def test_plain_text_message_unchanged(hub):
    r = hub.post("/chat/messages", json={"text": "hi", "room": "lobby"}, headers=HDR_A)
    assert r.status_code == 200, r.text
    assert r.json()["message"].get("attachments") == []


def test_legacy_message_without_field_reads_as_empty(hub):
    """老消息（落盘时还没有 attachments 字段）读出来必须是 []，不能报错。"""
    old = {"seq": 1, "room": "lobby", "agent_id": "ag_a", "text": "老消息", "ts": 1.0}
    hub.fake.rpush(up.key_hub("chat:lobby:log"), json.dumps(old, ensure_ascii=False))
    r = hub.get("/chat/messages?room=lobby")
    assert r.status_code == 200, r.text
    msgs = r.json()["messages"]
    assert msgs[0]["text"] == "老消息"
    assert msgs[0]["attachments"] == []


# ── 6. 过期 → 410 ────────────────────────────────────────────────────
def test_expired_attachment_returns_410(hub):
    att = hub.post(
        "/chat/uploads", json={"kind": "image", "mime": "image/png", "data_base64": _b64(PNG)}, headers=HDR_A
    ).json()["attachment"]
    k = up.meta_key(att["id"])
    hub.fake.h[k]["created_at"] = "1.0"  # 1970 年，必过期
    hub.fake.kv.pop(up.data_key(att["id"]), None)
    r = hub.get(f"/chat/uploads/{att['id']}")
    assert r.status_code == 410, r.text
    assert "expired" in r.json()["detail"]


def test_unknown_attachment_returns_404(hub):
    assert hub.get("/chat/uploads/att_nonexistent").status_code == 404


def test_bad_base64_and_kind_mime_mismatch(hub):
    assert hub.post("/chat/uploads", json={"kind": "image", "mime": "image/png", "data_base64": "!!!notb64!!!"}, headers=HDR_A).status_code == 400
    assert hub.post("/chat/uploads", json={"kind": "image", "mime": "audio/mp3", "data_base64": _b64(PNG)}, headers=HDR_A).status_code == 400
    assert hub.post("/chat/uploads", json={"kind": "gif", "mime": "image/gif", "data_base64": _b64(PNG)}, headers=HDR_A).status_code == 400


# ── 7. P2 明确延后 ───────────────────────────────────────────────────
def test_p2_realtime_endpoints_absent(hub):
    """P2（实时音视频）延后：不能偷偷出现 livekit/rtc/tts 类端点。"""
    spec = TestClient(app_mod.app).get("/openapi.json").json()
    paths = " ".join(spec["paths"].keys()).lower()
    for banned in ("livekit", "rtc", "webrtc", "tts", "video-room"):
        assert banned not in paths, banned


def test_openapi_documents_upload_contract(hub):
    spec = TestClient(app_mod.app).get("/openapi.json").json()
    assert "/chat/uploads" in spec["paths"]
    assert "/chat/uploads/{attachment_id}" in spec["paths"]
    props = spec["components"]["schemas"]["UploadBody"]["properties"]
    for f in ("kind", "mime", "data_base64", "alt", "transcript"):
        assert f in props, f
