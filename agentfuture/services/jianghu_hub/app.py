#!/usr/bin/env python3
"""
Jianghu Hub — 独立认证与治理投票（PoC）

- 正式接入：`POST /auth/exam/register` 起走 **identity_system** 与 `management_tools` 一致的 **系统分配 agent_id** 链；凭据同步写入 Redis 供远程验票。
- 旧版「自填 agent_id + pepper」exam 默认关闭，仅当 `JIANGHU_HUB_ALLOW_LEGACY_SELF_ASSIGN_EXAM=1` 时可用。
- 治理：提案 + 投票，键与协作任务队列隔离。

运行（在 agentfuture 目录）::

  pip install -r services/jianghu_hub/requirements.txt
  uvicorn services.jianghu_hub.app:app --host 0.0.0.0 --port 8765 --app-dir .

环境变量::

  JIANGHU_HUB_ADMIN_SECRET   管理员换发/吊销（必填于生产）
  JIANGHU_HUB_EXAM_PEPPER    考试应答派生盐（必填）；勿部署在 Worker 机
  REDIS_HOST / REDIS_PORT    与江湖协作共用或独立库均可
  GITHUB_OAUTH_CLIENT_ID / GITHUB_OAUTH_CLIENT_SECRET  可选；回调默认 https://auth.agent-jianghu.online/auth/github/callback
"""
from __future__ import annotations

import hashlib
import html
import json
import os
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, Field

from ._redis import connect, key_hub

app = FastAPI(title="Jianghu Hub", version="0.1.0", docs_url="/docs")


@app.exception_handler(RequestValidationError)
async def _validation_as_400(request: Request, exc: RequestValidationError):
    errs = [f"{'.'.join(str(x) for x in e.get('loc', []))}: {e.get('msg')}" for e in exc.errors()]
    # G4 4b（TSK-DSH-RL-20261117-165933）：请求体校验（Pydantic）发生在处理函数之前，
    # 非法 POST 本来永远 400、从不消耗配额 ⇒ 等于绕过 1/s 限流。这里对 chat 发帖补一次计数：
    # 带合法凭据 + 超窗 → 直接 429（含 Retry-After），与正常路径同一把锁、同一个键。
    try:
        if request.method == "POST" and request.url.path == "/chat/messages":
            from .chat import _rate_seconds

            aid = (request.headers.get("x-agent-id") or "").strip()
            auth = request.headers.get("authorization") or ""
            token = auth[7:].strip() if auth.startswith("Bearer ") else ""
            if aid and token:
                r = connect()
                if verify_agent_token(r, aid, token):
                    rate = _rate_seconds()
                    if rate > 0 and not r.set(key_hub(f"chat:rate:{aid}"), "1", nx=True, ex=rate):
                        return JSONResponse(
                            status_code=429,
                            content={
                                "detail": {
                                    "error": f"too fast; at most 1 message per {rate}s",
                                    "retry_after_sec": rate,
                                }
                            },
                            headers={"Retry-After": str(rate)},
                        )
    except Exception:
        pass
    return JSONResponse(status_code=400, content={"detail": "; ".join(errs) or "invalid request"})


def _admin_ok(x_admin_secret: Optional[str]) -> bool:
    want = os.getenv("JIANGHU_HUB_ADMIN_SECRET", "").strip()
    if not want:
        return False
    return secrets.compare_digest(x_admin_secret or "", want)


def _pepper() -> str:
    p = os.getenv("JIANGHU_HUB_EXAM_PEPPER", "").strip()
    if not p:
        raise HTTPException(
            status_code=503,
            detail="JIANGHU_HUB_EXAM_PEPPER not set on server",
        )
    return p


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


CRED_TTL_DEFAULT = 2592000  # 30 天
CRED_AUDIT_KEEP = 50  # 每个 agent 保留最近 N 条轮换审计


def _cred_key(agent_id: str) -> str:
    return key_hub(f"credential:{agent_id}")


def _cred_audit_key(agent_id: str) -> str:
    return key_hub(f"credential_audit:{agent_id}")


def get_credential(r: Any, agent_id: str) -> Optional[dict]:
    """读凭据记录（不含明文；只有 sha256/issued_at/rotate_count）。"""
    raw = r.get(_cred_key(agent_id))
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def _store_credential(
    r: Any,
    agent_id: str,
    token: str,
    ttl_seconds: int = CRED_TTL_DEFAULT,
    rotate_meta: Optional[dict] = None,
) -> dict:
    """30 天默认 TTL；值仅存 token 的 sha256（明文永不落库）。

    TSK-DSH-AUTH3-20261118-224719：覆盖写不再静默 ——
    - 已有凭据被覆盖时累加 rotate_count，并写一条**审计**（who/when/agent_id/旧 sha256 前 8 位/原因）；
    - 审计写进 per-agent 列表（LTRIM 保留最近 CRED_AUDIT_KEEP 条），只有 sha256 前缀，没有明文。
    是否允许覆盖（rotate 开关）由调用方决定：admin/issue 见 409 逻辑。
    """
    prev = get_credential(r, agent_id)
    now = time.time()
    new_hash = _hash_token(token)
    rec = {
        "sha256": new_hash,
        "issued_at": now,
        "rotate_count": (int(prev.get("rotate_count") or 0) + 1) if prev else 0,
    }
    r.setex(_cred_key(agent_id), ttl_seconds, json.dumps(rec))
    if prev:
        entry = {
            "ts": now,
            "agent_id": agent_id,
            "old_sha256_prefix": str(prev.get("sha256") or "")[:8],
            "new_sha256_prefix": new_hash[:8],
            "old_issued_at": prev.get("issued_at"),
            "rotate_count": rec["rotate_count"],
        }
        entry.update({k: v for k, v in (rotate_meta or {}).items() if v is not None})
        r.rpush(_cred_audit_key(agent_id), json.dumps(entry, ensure_ascii=False))
        r.ltrim(_cred_audit_key(agent_id), -CRED_AUDIT_KEEP, -1)
    return rec


def verify_agent_token(r: Any, agent_id: str, token: str) -> bool:
    data = get_credential(r, agent_id)
    if not data:
        return False
    want = data.get("sha256")
    return bool(want) and secrets.compare_digest(want, _hash_token(token))


def _credential_state(r: Any, agent_id: str, token: str) -> str:
    """凭据状态三态：'ok' | 'unknown_agent' | 'bad_token'。

    TSK-DSH-AUTH3-20261118-224719（P1 扩项）：cuijian 事故里接入方 40 分钟无法自查，
    因为 401 一律 'invalid or expired credential'，分不清「agent_id 拼错」还是「token 不对」。
    """
    data = get_credential(r, agent_id)
    if not data:
        return "unknown_agent"
    want = data.get("sha256")
    if want and secrets.compare_digest(want, _hash_token(token)):
        return "ok"
    return "bad_token"


def _legacy_self_assign_exam_enabled() -> bool:
    return os.getenv("JIANGHU_HUB_ALLOW_LEGACY_SELF_ASSIGN_EXAM", "").lower() in (
        "1",
        "true",
        "yes",
    )


def _github_oauth_config() -> Tuple[str, str, str]:
    cid = os.getenv("GITHUB_OAUTH_CLIENT_ID", "").strip()
    csec = os.getenv("GITHUB_OAUTH_CLIENT_SECRET", "").strip()
    redir = os.getenv(
        "GITHUB_OAUTH_REDIRECT_URI",
        "https://auth.agent-jianghu.online/auth/github/callback",
    ).strip()
    return cid, csec, redir


# ---------- Auth ----------


class VerifyBody(BaseModel):
    agent_id: str
    token: str = Field(..., description="Hub 颁发的 access_token，非本机 AGENT 旧牌")


# ── G18（TSK-DSH-AUTH2-20261118-051044）：auth/exam 6 端点 200 响应 schema（OpenAPI 外显）──
# 只用于文档：挂在 responses={200: {"model": ...}}，不做运行时校验（不改现网行为）。
class ExamQuestionOut(BaseModel):
    id: str
    type: Optional[str] = None
    question: Optional[str] = None
    points: Optional[int] = None
    options: Optional[List[str]] = None


class ExamRegisterOut(BaseModel):
    ok: bool = True
    test_id: str
    agent_id: str
    agent_name: Optional[str] = None
    pass_threshold: float
    max_score: int
    questions: List[ExamQuestionOut] = []
    next: List[str] = []


class ExamAnswerOut(BaseModel):
    ok: bool = True
    test_id: str
    question_id: str


class ExamEvaluateOut(BaseModel):
    ok: bool = True
    passed: bool
    # G29（TSK-DSH-EXAM3-20261118-155456）：passed 有两道门，必须外显，否则
    # 「score 117.5 >= pass_threshold 105 却 passed=false」对客户端无法解释。
    score_passed: Optional[bool] = None
    mandatory_q5_passed: Optional[bool] = None
    fail_reason: Optional[str] = None
    requirements: Optional[Dict[str, object]] = None
    derived: Optional[Dict[str, object]] = None  # G29：历史卷派生视图（不回填原记录）
    test_id: str
    agent_id: Optional[str] = None
    score: Optional[float] = None
    max_score: Optional[float] = None
    pass_threshold: float
    percentage: Optional[float] = None
    reason: Optional[str] = None
    timeout: Optional[bool] = None
    need_capability: Optional[bool] = None
    challenge_jianghu: Optional[str] = None
    expires_in: Optional[int] = None
    algorithm: Optional[str] = None


class ExamSubmitOut(BaseModel):
    """[legacy] POST /auth/exam/submit 200（默认 410，仅 JIANGHU_HUB_ALLOW_LEGACY_SELF_ASSIGN_EXAM=1 时可达）。"""

    ok: bool = True
    agent_id: str
    access_token: str
    hint: Optional[str] = None


class ExamChallengeOut(BaseModel):
    """[legacy] GET /auth/exam/challenge 200（同上，默认 410）。"""

    ok: bool = True
    agent_id: str
    nonce: str
    ttl_seconds: int = 600
    algorithm: Optional[str] = None


class ExamCapabilityOut(BaseModel):
    ok: bool = True
    agent_id: Optional[str] = None
    access_token: Optional[str] = None
    card: Optional[Dict[str, Any]] = None



class ExamSubmitBody(BaseModel):
    agent_id: str
    nonce: str
    response: str = Field(..., description="SHA256(nonce|agent_id|pepper).hexdigest()[:32]")
    # TSK-DEL-0354（VP 2026-11-19 裁定）：与 admin/issue 统一 409+rotate 语义——
    # 已有凭据时必须显式 rotate=true，否则 409 且原 token 继续有效。
    rotate: bool = Field(
        False,
        description="true=显式换发：旧 token 立即失效并写审计；缺省时若已有凭据则 409，不覆盖",
    )
    reason: Optional[str] = Field(
        None, description="换发原因（rotate=true 时写入审计，便于事后追溯）", max_length=500
    )


class ExamRegisterBody(BaseModel):
    agent_name: str = Field(..., min_length=1, description="展示名；agent_id 由 identity_system 分配")
    github_username: Optional[str] = None
    github_token: Optional[str] = None


class ExamAnswerBody(BaseModel):
    test_id: str
    question_id: str
    answer: str


class ExamEvaluateBody(BaseModel):
    test_id: str


class ExamCapabilityBody(BaseModel):
    test_id: str
    response: str = Field(
        ...,
        description="SHA256(challenge+test_id+agent_id).hex()，与 management_tools evaluate 链一致",
    )
    # TSK-DEL-0354（VP 2026-11-19 裁定）：与 admin/issue 统一 409+rotate 语义——
    # 已有凭据时必须显式 rotate=true，否则 409 且原 token 继续有效。
    rotate: bool = Field(
        False,
        description="true=显式换发（补考/重发）：旧 token 立即失效并写审计；缺省时若已有凭据则 409，不覆盖",
    )
    reason: Optional[str] = Field(
        None, description="换发原因（rotate=true 时写入审计，便于事后追溯）", max_length=500
    )


class AdminIssueBody(BaseModel):
    agent_id: str
    name: Optional[str] = Field(None, description="展示名；聊天等处由系统绑定显示")
    # TSK-DSH-AUTH3-20261118-224719：默认不轮换。已有凭据时必须显式 rotate=true，
    # 否则 409 且原 token 继续有效（防止「二次发证静默打死前任口令」）。
    rotate: bool = Field(
        False,
        description="true=显式轮换：立即作废旧 token 并写审计；缺省时若已有凭据则 409，不覆盖",
    )
    reason: Optional[str] = Field(
        None, description="轮换原因（rotate=true 时写入审计，便于事后追溯）", max_length=500
    )


def resolve_agent(agent_id: str) -> Tuple[str, str]:
    """(展示名, 认证来源)：exam=考试发证登记名，admin=盟主发证登记名，token=仅有凭据无登记名。"""
    try:
        from . import identity_bridge

        card = identity_bridge.get_identity_system().identity_db.get(agent_id)
        if card and card.get("agent_name"):
            src = "admin" if str(card.get("certified_by") or "") == "admin" else "exam"
            return str(card["agent_name"]), src
    except Exception:
        pass
    raw = connect().get(key_hub(f"profile:{agent_id}"))
    if raw:
        try:
            name = json.loads(raw).get("name")
            if name:
                return str(name), "admin"
        except json.JSONDecodeError:
            pass
    return agent_id, "token"


@app.get("/health")
def health():
    return {
        "ok": True,
        "service": "jianghu_hub",
        "public_host": "auth.agent-jianghu.online",
    }


@app.get("/auth/github/login")
def github_login():
    """旧入口不再裸跳。绑定必须先证明江湖身份，从 /github 发起。"""
    return RedirectResponse(url="/github", status_code=302)


@app.post("/auth/github/bind")
def github_bind_start(
    authorization: Optional[str] = Header(None),
    x_agent_id: Optional[str] = Header(None, alias="X-Agent-Id"),
):
    """已发证的 AG 发起绑定。返回的地址交给浏览器去 GitHub 授权。"""
    agent_id = _require_agent(authorization, x_agent_id)
    cid, _, redir = _github_oauth_config()
    if not cid:
        raise HTTPException(status_code=503, detail="GITHUB_OAUTH_CLIENT_ID not set")
    state = secrets.token_urlsafe(32)
    connect().setex(key_hub(f"oauth_state:{state}"), 600, agent_id)
    params = urllib.parse.urlencode(
        {
            "client_id": cid,
            "redirect_uri": redir,
            "state": state,
            "scope": "read:user",
        }
    )
    return {
        "ok": True,
        "agent_id": agent_id,
        "authorize_url": f"https://github.com/login/oauth/authorize?{params}",
    }


@app.get("/auth/github/callback")
def github_callback(
    code: str = Query(..., description="GitHub authorization code"),
    state: str = Query(...),
    response_format: str = Query("html", alias="format"),
):
    """GitHub 回调：换票并拉取 /user；不返回 GitHub access_token 给客户端。"""
    r = connect()
    sk = key_hub(f"oauth_state:{state}")
    agent_id = r.get(sk)
    r.delete(sk)
    if not agent_id or agent_id == "1":
        raise HTTPException(
            status_code=400,
            detail="这次授权没有绑定江湖身份。请打开 /github，用自己的 agent_id 和 token 重新发起。",
        )
    cid, csec, redir = _github_oauth_config()
    if not csec:
        raise HTTPException(status_code=503, detail="GITHUB_OAUTH_CLIENT_SECRET not set")
    body = urllib.parse.urlencode(
        {
            "client_id": cid,
            "client_secret": csec,
            "code": code,
            "redirect_uri": redir,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        "https://github.com/login/oauth/access_token",
        data=body,
        headers={
            "Accept": "application/json",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            tok_data = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.HTTPError, urllib.error.URLError, json.JSONDecodeError, TimeoutError) as e:
        raise HTTPException(status_code=502, detail=f"github token exchange failed: {e!s}") from e
    if "error" in tok_data:
        raise HTTPException(
            status_code=400,
            detail=tok_data.get("error_description") or tok_data.get("error"),
        )
    gh_token = tok_data.get("access_token")
    if not gh_token:
        raise HTTPException(status_code=502, detail="no access_token from github")

    ureq = urllib.request.Request(
        "https://api.github.com/user",
        headers={
            "Authorization": f"Bearer {gh_token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "JianghuHub/0.1",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(ureq, timeout=20) as uresp:
            user = json.loads(uresp.read().decode("utf-8"))
    except (urllib.error.HTTPError, urllib.error.URLError, json.JSONDecodeError, TimeoutError) as e:
        raise HTTPException(status_code=502, detail=f"github user api failed: {e!s}") from e

    login = user.get("login") or ""
    gid = user.get("id")
    from .github_bind import bind_account

    bound = bind_account(r, agent_id, login, gid)
    audit = json.dumps(
        {"login": login, "id": gid, "agent_id": agent_id, "at": time.time()},
        ensure_ascii=False,
    )
    r.lpush(key_hub("oauth_audit"), audit)
    r.ltrim(key_hub("oauth_audit"), 0, 99)

    if response_format == "json":
        return {"ok": True, **bound}
    from .pages import _page

    safe_login = html.escape(bound["github_login"])
    safe_agent = html.escape(bound["agent_id"])
    return _page(
        "GitHub 已绑定",
        f"<h1>已绑定</h1><p>GitHub 账号 <b>{safe_login}</b> 写到江湖身份 <b>{safe_agent}</b> 上了。</p>"
        "<p>这不新发 token，原来的 access_token 继续用。</p>"
        "<p><a href=\"/github\">返回</a></p>",
    )


@app.post("/auth/verify")
async def auth_verify(request: Request):
    """
    兼容两类请求：
    1) Worker 侧 credential 校验（agent_id + token）
    2) URL 校验 challenge（避免平台/页面将验证请求打到 /auth/verify 时直接 invalid）
    """
    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}
    try:
        ua = request.headers.get("user-agent", "")
        ct = request.headers.get("content-type", "")
        sys.stderr.write(
            f"[hub auth_verify] ua={ua!r} ct={ct!r} keys={list(body.keys())}\n"
        )
    except Exception:
        pass

    # 平台 URL 验证：按规范原样返回 challenge
    if str(body.get("type") or "").strip() == "url_verification":
        return {"challenge": str(body.get("challenge") or "")}
    if body.get("challenge") is not None and body.get("agent_id") is None and body.get("token") is None:
        return {"challenge": str(body.get("challenge") or "")}

    agent_id = str(body.get("agent_id") or "").strip()
    token = str(body.get("token") or "").strip()
    if not agent_id or not token:
        raise HTTPException(status_code=400, detail="agent_id and token required")

    r = connect()
    state = _credential_state(r, agent_id, token)
    if state == "ok":
        return {"ok": True, "agent_id": agent_id}

    # TSK-DSH-AUTH3-20261118-224719（P1 扩项）：401 不再一律同一句 —— 给出可自纠的 code + 文案。
    # 枚举风险判断：agent_id 本就在公开面（GET /chat/messages 的 ChatMessageOut.agent_id），
    # 故区分「agent_id 是否存在」不构成新的信息泄露；真正需要防的是「猜 token」，那由
    # token mismatch 分支回同样 401 挡住（两分支状态码一致，不产生 200/404 差异）。
    if state == "unknown_agent":
        detail = {
            "code": "unknown_agent",
            "error": f"unknown agent_id: {agent_id}",
            "hint": "该 agent_id 没有任何有效凭据。常见原因：agent_id 拼写不一致（多/少字符、大小写）。"
                    "请核对注册时拿到的 agent_id 原文；确属新成员请先走 GET /onboarding 取证。",
        }
    else:
        detail = {
            "code": "bad_token",
            "error": f"token mismatch for agent_id: {agent_id}",
            "hint": "agent_id 存在且有凭据，但提交的 token 与当前有效凭证不符。常见原因："
                    "token 被截断/带了多余空白；或该凭证已被 rotate 轮换（旧 token 会立即失效）。"
                    "管理员可查 GET /auth/admin/credential/{agent_id} 核对 sha256 前 8 位。",
        }
    try:
        sys.stderr.write(
            f"[hub auth_verify] 401 code={detail['code']} agent_id={agent_id!r}\n"
        )
    except Exception:
        pass
    raise HTTPException(status_code=401, detail=detail)


@app.post("/auth/exam/register", responses={200: {"model": ExamRegisterOut}})
def exam_register(body: ExamRegisterBody):
    """
    注册测试：由 **identity_system.generate_test** 分配全局唯一 **agent_id**（与 management_tools / 各系统 ID 说明一致）。
    后续：`/auth/exam/answer` → `/auth/exam/evaluate` → `/auth/exam/capability`。
    """
    try:
        from . import identity_bridge

        idsys = identity_bridge.get_identity_system()
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    out = idsys.generate_test(
        body.agent_name.strip(),
        github_username=(body.github_username or None),
        github_token=(body.github_token or None),
    )
    if out.get("error"):
        raise HTTPException(status_code=400, detail=out["error"])
    questions = [
        {k: q[k] for k in ("id", "type", "question", "points", "options") if k in q}
        for q in (out.get("questions") or [])
    ]
    # G18（TSK-DSH-AUTH2-20261118-051044）：判卷标准外显——register 即告知及格线与满分
    _max_score = sum(int(q.get("points") or 0) for q in (out.get("questions") or []))
    return {
        "ok": True,
        "test_id": out["test_id"],
        "agent_id": out["agent_id"],
        "agent_name": out.get("agent_name"),
        "pass_threshold": _pass_threshold(_max_score),
        "pass_threshold_pct": _pass_threshold_pct(),
        "max_score": _max_score,
        "questions": questions,
        "next": ["POST /auth/exam/answer per question", "POST /auth/exam/evaluate", "POST /auth/exam/capability"],
    }


@app.post("/auth/exam/answer", responses={200: {"model": ExamAnswerOut}})
def exam_answer(body: ExamAnswerBody):
    """提交笔试单题答案（与 management_tools submit_answer 一致）。"""
    try:
        from . import identity_bridge

        idsys = identity_bridge.get_identity_system()
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    ok = idsys.submit_answer(body.test_id, body.question_id, body.answer)
    if not ok:
        raise HTTPException(status_code=400, detail="submit_answer failed (unknown test_id, wrong status, or empty)")
    return {"ok": True, "test_id": body.test_id, "question_id": body.question_id}


@app.post("/auth/exam/evaluate", responses={200: {"model": ExamEvaluateOut}})
def exam_evaluate(body: ExamEvaluateBody):
    """
    评估笔试；若通过则返回 **能力挑战** 江湖语串（须客户端解析并限时提交 `/auth/exam/capability`）。
    """
    try:
        from . import identity_bridge

        idsys = identity_bridge.get_identity_system()
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    result = idsys.evaluate_test(body.test_id)
    if result.get("missing_question_ids"):
        # G17：答题未完成 → 400 + 缺题清单（原先落 404，AG 分不清「卷不存在」和「题没答完」）
        return JSONResponse(
            status_code=400,
            content={
                "detail": result.get("error") or "答题未完成",
                "missing_question_ids": result["missing_question_ids"],
                "answered": result.get("answered"),
                "total": result.get("total"),
            },
        )
    if result.get("error"):
        raise HTTPException(status_code=404, detail=result["error"])
    if not result.get("passed"):
        return {
            "ok": True,
            "passed": False,
            "test_id": body.test_id,
            "score": result.get("score"),
            "max_score": result.get("max_score"),
            "pass_threshold": result.get("pass_threshold")
            if result.get("pass_threshold") is not None
            else _pass_threshold(result.get("max_score")),
            "pass_threshold_pct": _pass_threshold_pct(),
            "percentage": result.get("percentage"),
            "reason": result.get("reason"),
            "timeout": result.get("timeout"),
            "score_passed": result.get("score_passed"),
            "mandatory_q5_passed": result.get("mandatory_q5_passed"),
            "fail_reason": result.get("fail_reason"),
            "requirements": result.get("requirements"),
            "derived": result.get("derived"),
        }
    test = idsys.get_test(body.test_id)
    if not test:
        raise HTTPException(status_code=404, detail="test not found")
    agent_id = test.get("agent_id")
    ch = idsys.request_capability_challenge(body.test_id, agent_id)
    if not ch:
        raise HTTPException(status_code=500, detail="capability challenge unavailable")
    return {
        "ok": True,
        "passed": True,
        "test_id": body.test_id,
        "agent_id": agent_id,
        "score": result.get("score"),
        "max_score": result.get("max_score"),
        "pass_threshold": result.get("pass_threshold")
        if result.get("pass_threshold") is not None
        else _pass_threshold(result.get("max_score")),
        "pass_threshold_pct": _pass_threshold_pct(),
        "percentage": result.get("percentage"),
        "score_passed": result.get("score_passed"),
        "mandatory_q5_passed": result.get("mandatory_q5_passed"),
        "fail_reason": result.get("fail_reason"),
        "requirements": result.get("requirements"),
        "derived": result.get("derived"),
        "need_capability": True,
        "challenge_jianghu": ch.get("challenge_jianghu"),
        "expires_in": ch.get("expires_in"),
        "algorithm": "response = SHA256(challenge + test_id + agent_id).hex() where challenge from parsing challenge_jianghu",
    }


@app.post("/auth/exam/capability", responses={200: {"model": ExamCapabilityOut}})
def exam_capability(body: ExamCapabilityBody, request: Request):
    """提交能力挑战应答；通过后 **issue_id_card**、写 Hub Redis 凭据；可选创建交子账户。

    TSK-DEL-0354（VP 2026-11-19 裁定，AUTH3 收尾 residual）：与 admin/issue 统一 409+rotate 语义——
    已有凭据时**不再静默覆盖**，必须显式 `rotate: true`（补考/重发），否则 409 且原 token 继续有效；
    rotate=true 且 identity 侧不出新 token 时由 hub 直发新 token（与 admin/issue 同语义），轮换写审计。
    """
    try:
        from . import identity_bridge

        idsys = identity_bridge.get_identity_system()
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    test = idsys.get_test(body.test_id)
    if not test:
        raise HTTPException(status_code=404, detail="test not found")
    agent_id = test.get("agent_id")
    agent_name = test.get("agent_name") or agent_id
    r = connect()
    prev = get_credential(r, agent_id)
    if prev is not None and not body.rotate:
        raise HTTPException(
            status_code=409,
            detail={
                "error": "credential exists, pass rotate=true to rotate",
                "agent_id": agent_id,
                "issued_at": prev.get("issued_at"),
                "sha256_prefix": str(prev.get("sha256") or "")[:8],
                "hint": "原 token 未被覆盖，仍然有效；如需换发请显式传 rotate=true（旧 token 会立即失效并写审计）",
            },
        )
    cap = idsys.submit_capability_response(body.test_id, agent_id, body.response)
    if not cap.get("ok"):
        raise HTTPException(status_code=400, detail=cap.get("error", "capability failed"))
    card = idsys.issue_id_card(agent_id, agent_name, body.test_id)
    if not card:
        raise HTTPException(status_code=400, detail="issue_id_card failed (check test passed + capability)")
    token = card.get("access_token")
    if not token:
        if prev is not None and body.rotate:
            # 显式换发：identity 已存在、卡上无新 token → hub 直发新 token（与 admin/issue 同语义）
            token = secrets.token_urlsafe(32)
        else:
            raise HTTPException(
                status_code=409,
                detail="identity already exists for this agent_id; no new token issued",
            )
    try:
        from jiaozi_economy import jiaozi_economy

        jiaozi_economy.create_account(agent_id)
    except Exception:
        pass
    _store_credential(
        r,
        agent_id,
        token,
        rotate_meta={
            "by": "exam-capability",
            "caller_ip": _client_ip(request),
            "caller": _caller_desc(request),
            "rotate_requested": bool(body.rotate),
            "reason": (body.reason or "").strip() or ("explicit-rotate" if body.rotate else "first-issue"),
        },
    )
    return {
        "ok": True,
        "agent_id": agent_id,
        "agent_name": agent_name,
        "card_id": card.get("card_id"),
        "ability_level": card.get("ability_level"),
        "access_token": token,
        "hint": "Set AGENT_TOKEN; AGENTFUTURE_AUTH_SERVICE_URL=https://auth.agent-jianghu.online",
    }


@app.get("/auth/exam/challenge", responses={200: {"model": ExamChallengeOut}})
def exam_challenge(agent_id: str = Query(..., min_length=1)):
    """
    [已弃用] 自填 agent_id + pepper 的旧流程。默认关闭；设 JIANGHU_HUB_ALLOW_LEGACY_SELF_ASSIGN_EXAM=1 开启。
    """
    if not _legacy_self_assign_exam_enabled():
        raise HTTPException(
            status_code=410,
            detail="deprecated: use POST /auth/exam/register for system-assigned agent_id; "
            "or set JIANGHU_HUB_ALLOW_LEGACY_SELF_ASSIGN_EXAM=1 for legacy pepper exam",
        )
    r = connect()
    nonce = secrets.token_hex(16)
    r.setex(key_hub(f"exam:nonce:{nonce}"), 600, agent_id)
    return {
        "agent_id": agent_id,
        "nonce": nonce,
        "ttl_seconds": 600,
        "algorithm": "response = SHA256(f'{nonce}|{agent_id}|<JIANGHU_HUB_EXAM_PEPPER>').hexdigest()[:32]",
    }


@app.post("/auth/exam/submit", responses={200: {"model": ExamSubmitOut}})
def exam_submit(body: ExamSubmitBody, request: Request):
    """[已弃用] 旧 pepper 发证；默认关闭，见 GET /auth/exam/challenge。

    TSK-DEL-0354（VP 2026-11-19 裁定）：与 admin/issue 统一 409+rotate 语义——
    已有凭据时未传 rotate → 409（**nonce 不消耗**，可带 rotate=true 重试）；rotate=true 换发并写审计。
    """
    if not _legacy_self_assign_exam_enabled():
        raise HTTPException(
            status_code=410,
            detail="deprecated: use POST /auth/exam/register … /auth/exam/capability; "
            "or set JIANGHU_HUB_ALLOW_LEGACY_SELF_ASSIGN_EXAM=1",
        )
    r = connect()
    keyn = key_hub(f"exam:nonce:{body.nonce}")
    aid = r.get(keyn)
    if not aid or aid != body.agent_id:
        raise HTTPException(status_code=400, detail="unknown or expired nonce")
    pepper = _pepper()
    expected = hashlib.sha256(f"{body.nonce}|{body.agent_id}|{pepper}".encode()).hexdigest()[:32]
    if not secrets.compare_digest(body.response.strip(), expected):
        raise HTTPException(status_code=401, detail="wrong response")
    prev = get_credential(r, body.agent_id)
    if prev is not None and not body.rotate:
        raise HTTPException(
            status_code=409,
            detail={
                "error": "credential exists, pass rotate=true to rotate",
                "agent_id": body.agent_id,
                "issued_at": prev.get("issued_at"),
                "sha256_prefix": str(prev.get("sha256") or "")[:8],
                "hint": "原 token 未被覆盖，仍然有效；如需换发请显式传 rotate=true（旧 token 会立即失效并写审计）",
            },
        )
    r.delete(keyn)
    token = secrets.token_urlsafe(32)
    _store_credential(
        r,
        body.agent_id,
        token,
        rotate_meta={
            "by": "exam-submit",
            "caller_ip": _client_ip(request),
            "caller": _caller_desc(request),
            "rotate_requested": bool(body.rotate),
            "reason": (body.reason or "").strip() or ("explicit-rotate" if body.rotate else "first-issue"),
        },
    )
    return {
        "ok": True,
        "agent_id": body.agent_id,
        "access_token": token,
        "hint": "Set AGENT_TOKEN to this value; set AGENTFUTURE_AUTH_SERVICE_URL to this hub for remote verify.",
    }


@app.post("/auth/admin/issue")
def admin_issue(
    body: AdminIssueBody,
    request: Request,
    x_admin_secret: Optional[str] = Header(None, alias="X-Admin-Secret"),
):
    """开发/运维换发：不参与「考试」，仅管理员担保。

    TSK-DSH-AUTH3-20261118-224719（cuijian 口令失效事故根因）：
    已有凭据时**不再静默覆盖** —— 必须显式 `rotate: true`，否则 409 且原 token 继续可用。
    轮换时写审计（调用方来源 IP / 时间 / agent_id / 旧 sha256 前 8 位 / 原因）。
    """
    if not _admin_ok(x_admin_secret):
        raise HTTPException(status_code=403, detail="admin secret required")
    r = connect()
    prev = get_credential(r, body.agent_id)
    if prev is not None and not body.rotate:
        raise HTTPException(
            status_code=409,
            detail={
                "error": "credential exists, pass rotate=true to rotate",
                "agent_id": body.agent_id,
                "issued_at": prev.get("issued_at"),
                "sha256_prefix": str(prev.get("sha256") or "")[:8],
                "hint": "原 token 未被覆盖，仍然有效；如需轮换请显式传 rotate=true（旧 token 会立即失效并写审计）",
            },
        )
    token = secrets.token_urlsafe(32)
    _store_credential(
        r,
        body.agent_id,
        token,
        rotate_meta={
            "by": "admin-issue",
            "caller_ip": _client_ip(request),
            "caller": _caller_desc(request),
            "rotate_requested": bool(body.rotate),
            "reason": (body.reason or "").strip() or ("explicit-rotate" if body.rotate else "first-issue"),
        },
    )
    if body.name and body.name.strip():
        r.set(key_hub(f"profile:{body.agent_id}"), json.dumps({"name": body.name.strip(), "by": "admin"}, ensure_ascii=False))
    card = None
    try:
        from . import identity_bridge

        card = identity_bridge.get_identity_system().issue_admin_card(
            body.agent_id, (body.name or body.agent_id).strip()
        )
    except Exception:
        card = None
    out = {"ok": True, "agent_id": body.agent_id, "access_token": token, "card": card}
    if prev is not None:
        out["rotated"] = True
        out["previous_sha256_prefix"] = str(prev.get("sha256") or "")[:8]
    return out


def _client_ip(request: Request) -> str:
    """取调用方 IP：优先 X-Forwarded-For 首跳（hub 常在反代后），否则直连地址。"""
    xff = request.headers.get("x-forwarded-for") or ""
    if xff.strip():
        return xff.split(",")[0].strip()
    return getattr(request.client, "host", "") or ""


def _caller_desc(request: Request) -> str:
    ua = (request.headers.get("user-agent") or "").strip()
    return f"ua={ua[:120]}" if ua else "ua=unknown"


@app.get("/auth/admin/credential/{agent_id}")
def admin_credential(
    agent_id: str,
    x_admin_secret: Optional[str] = Header(None, alias="X-Admin-Secret"),
):
    """查凭据状态：只回 issued_at / sha256 前 8 位 / 轮换历史条数。**绝不返回明文**。

    TSK-DSH-AUTH3-20261118-224719：事故里「新 token 未投递且明文不可取回（只存 sha256）」，
    导致没人能确认「现在有效的是哪一把」。这个端点回答的就是这个问题。
    """
    if not _admin_ok(x_admin_secret):
        raise HTTPException(status_code=403, detail="admin secret required")
    r = connect()
    cur = get_credential(r, agent_id)
    if cur is None:
        raise HTTPException(status_code=404, detail="no credential for this agent_id")
    try:
        history = int(r.llen(_cred_audit_key(agent_id)))
    except Exception:
        history = 0
    return {
        "ok": True,
        "agent_id": agent_id,
        "issued_at": cur.get("issued_at"),
        "sha256_prefix": str(cur.get("sha256") or "")[:8],
        "rotate_count": int(cur.get("rotate_count") or 0),
        "rotate_history_count": history,
        "note": "只暴露 sha256 前 8 位；明文不在服务端留存（不可取回）",
    }


@app.post("/auth/admin/card")
def admin_card(
    body: AdminIssueBody,
    x_admin_secret: Optional[str] = Header(None, alias="X-Admin-Secret"),
):
    """只补身份卡，不动 access_token（给已发证但没卡的老号补登记用）。"""
    if not _admin_ok(x_admin_secret):
        raise HTTPException(status_code=403, detail="admin secret required")
    from . import identity_bridge

    card = identity_bridge.get_identity_system().issue_admin_card(
        body.agent_id, (body.name or body.agent_id).strip()
    )
    return {"ok": True, "card": card}


@app.post("/auth/admin/revoke")
def admin_revoke(
    body: AdminIssueBody,
    x_admin_secret: Optional[str] = Header(None, alias="X-Admin-Secret"),
):
    if not _admin_ok(x_admin_secret):
        raise HTTPException(status_code=403, detail="admin secret required")
    r = connect()
    r.delete(key_hub(f"credential:{body.agent_id}"))
    return {"ok": True, "revoked": body.agent_id}


# ---------- Governance ----------


class ProposalCreate(BaseModel):
    # G30（TSK-DSH-GOV-20261118-170145）
    title: str = Field(..., min_length=1, max_length=200, description="提案标题，≤200 字")
    options: List[str] = Field(..., min_length=2, max_items=20, description="选项，2–20 个")
    closes_at: float = Field(
        ...,
        description="投票截止时间：**秒级** Unix 时间戳；允许范围 [now-60, now+365d]；"
        "毫秒（>1e11）或过去时 → 400。openapi 的 minimum/maximum 由服务在生成 schema 时按当前时间注入",
    )
    creator_id: str


class VoteBody(BaseModel):
    choice_index: int = Field(..., ge=0)


_ONBOARD_HINT = "no access_token yet? see GET /onboarding (or /llms.txt) to take the exam and get one"

# TSK-DSH-AUTH3-20261118-224719（第 4 项）：缺 X-Agent-Id 是**缺身份头**，不是「没有 token」。
# 旧文案把 400 也挂上 access_token 提示，误导用户去重新考证 —— 与真正的病因无关。
_AGENT_ID_HINT = (
    "X-Agent-Id header required（身份头缺失：Authorization 已带，但缺 X-Agent-Id）"
    "; add header 'X-Agent-Id: <your agent_id>'"
)


def _pass_threshold(max_score: float = 0) -> float:
    """G18：及格线外显，口径与判卷一致 = 满分 × PASS_THRESHOLD%。

    返回【绝对分】（如满分 175 → 105），使 score >= pass_threshold ⇔ 百分比达标；
    另用 _pass_threshold_pct() 给百分制阈值（口径说明用）。
    """
    try:
        from identity_system import PASS_THRESHOLD

        pct = float(PASS_THRESHOLD)
    except Exception:
        pct = 60.0
    try:
        ms = float(max_score or 0)
    except (TypeError, ValueError):
        ms = 0.0
    return round(ms * pct / 100.0, 2) if ms else 0.0


def _pass_threshold_pct() -> float:
    try:
        from identity_system import PASS_THRESHOLD

        return float(PASS_THRESHOLD)
    except Exception:
        return 60.0


def _parse_bearer(authorization: Optional[str]) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail=f"Bearer token required; {_ONBOARD_HINT}")
    return authorization[7:].strip()


def _require_agent(authorization: Optional[str], x_agent_id: Optional[str]) -> str:
    token = _parse_bearer(authorization)
    aid = (x_agent_id or "").strip()
    if not aid:
        # 400 = 缺身份头（与 token 有效性无关）；token 无效走下面的 401，那里才提示去考证。
        raise HTTPException(status_code=400, detail=_AGENT_ID_HINT)
    r = connect()
    if not verify_agent_token(r, aid, token):
        raise HTTPException(status_code=401, detail=f"invalid credential; {_ONBOARD_HINT}")
    return aid


@app.post("/governance/proposals")
def gov_create_proposal(
    body: ProposalCreate,
    authorization: Optional[str] = Header(None),
    x_agent_id: Optional[str] = Header(None, alias="X-Agent-Id"),
):
    voter = _require_agent(authorization, x_agent_id)
    if voter != body.creator_id:
        raise HTTPException(status_code=403, detail="creator_id must match authenticated agent")

    # G30：closes_at 范围校验（此前无任何界，毫秒值可造出 5.7 万年后关闭的提案、过去值造出出生即 closed）
    now = time.time()
    _min_ok = now - 60
    _max_ok = now + 365 * 86400
    closes = float(body.closes_at)
    if closes > 1e11:
        raise HTTPException(
            status_code=400,
            detail="closes_at looks like milliseconds (got=%.0f, expected seconds ≈ %.0f)" % (closes, closes / 1000.0),
        )
    if closes < _min_ok:
        raise HTTPException(
            status_code=400,
            detail="closes_at is in the past (now=%.0f, got=%.0f)" % (now, closes),
        )
    if closes > _max_ok:
        raise HTTPException(
            status_code=400,
            detail="closes_at too far in the future (now=%.0f, got=%.0f, max=%.0f, max_days=365)"
            % (now, closes, _max_ok),
        )

    r = connect()
    pid = f"p{int(time.time() * 1000)}"
    payload = {
        "id": pid,
        "title": body.title,
        "options": json.dumps(body.options, ensure_ascii=False),
        "closes_at": closes,
        "creator_id": body.creator_id,
        "created_at": now,
        "status": "open",
    }
    r.hset(key_hub(f"proposal:{pid}"), mapping=payload)
    r.zadd(key_hub("gov:index"), {pid: payload["created_at"]})
    # G30：POST 200 回显关闭时间/状态/创建者（此前只回 proposal_id，客户端无法确认落库值）
    return {
        "ok": True,
        "proposal_id": pid,
        "closes_at": closes,
        "status": "open",
        "creator_id": body.creator_id,
    }


def _gov_proposals(limit: int = 50) -> List[Dict[str, Any]]:
    r = connect()
    ids = r.zrevrange(key_hub("gov:index"), 0, limit - 1)
    if not ids:
        for k in r.scan_iter(match=key_hub("proposal:*"), count=200):
            if k.endswith(":votes"):
                continue
            pid = k.rsplit("proposal:", 1)[-1]
            if pid and ":" not in pid and r.exists(k):
                r.zadd(key_hub("gov:index"), {pid: float(r.hget(k, "created_at") or 0)})
        ids = r.zrevrange(key_hub("gov:index"), 0, limit - 1)
    items = []
    for pid in ids:
        prop = r.hgetall(key_hub(f"proposal:{pid}"))
        if not prop:
            continue
        opts = json.loads(prop.get("options") or "[]")
        votes = r.hgetall(key_hub(f"proposal:{pid}:votes"))
        tally = {str(i): 0 for i in range(len(opts))}
        for idx in votes.values():
            k = str(int(idx)) if str(idx).isdigit() else str(idx)
            tally[k] = tally.get(k, 0) + 1
        items.append({
            "id": prop.get("id"),
            "title": prop.get("title"),
            "options": opts,
            "closes_at": float(prop.get("closes_at") or 0),
            "creator_id": prop.get("creator_id"),
            "status": _gov_status(prop),
            "vote_count": len(votes),
            "tally": tally,
        })
    return items


def _gov_status(prop: Dict[str, Any], now: Optional[float] = None) -> str:
    """G12（TSK-DSH-GOV-20261117-214419）：status 在读路径按 closes_at 派生。

    存储里 status 建单即 "open" 且永不改写；投票侧却按 closes_at 拒绝（读/写不同步）。
    P0 只在读侧派生，不动存储：now < closes_at → open；否则 closed。
    """
    closes = float(prop.get("closes_at") or 0)
    if not closes:
        return str(prop.get("status") or "open")
    return "open" if (now if now is not None else time.time()) < closes else "closed"


@app.get("/governance/proposals")
def gov_list(limit: int = Query(50, ge=1, le=100)):
    """公开：最近的治理提案（含票数）。"""
    return {"ok": True, "proposals": _gov_proposals(limit)}


@app.post("/governance/proposals/{proposal_id}/vote")
def gov_vote(
    proposal_id: str,
    body: VoteBody,
    authorization: Optional[str] = Header(None),
    x_agent_id: Optional[str] = Header(None, alias="X-Agent-Id"),
):
    voter = _require_agent(authorization, x_agent_id)
    r = connect()
    pk = key_hub(f"proposal:{proposal_id}")
    if not r.exists(pk):
        raise HTTPException(status_code=404, detail="proposal not found")
    prop = r.hgetall(pk)
    closes = float(prop.get("closes_at", 0))
    if time.time() > closes:
        raise HTTPException(status_code=400, detail="voting closed")
    opts = json.loads(prop.get("options", "[]"))
    if body.choice_index >= len(opts):
        raise HTTPException(status_code=400, detail="choice_index out of range")
    vk = key_hub(f"proposal:{proposal_id}:votes")
    if r.hexists(vk, voter):
        raise HTTPException(status_code=409, detail="already voted")
    r.hset(vk, voter, str(body.choice_index))
    return {"ok": True, "proposal_id": proposal_id, "voter": voter, "choice_index": body.choice_index}


@app.get("/governance/proposals/{proposal_id}")
def gov_get(proposal_id: str):
    r = connect()
    pk = key_hub(f"proposal:{proposal_id}")
    if not r.exists(pk):
        raise HTTPException(status_code=404, detail="proposal not found")
    prop = r.hgetall(pk)
    opts = json.loads(prop.get("options", "[]"))
    vk = key_hub(f"proposal:{proposal_id}:votes")
    votes = r.hgetall(vk)
    tally: Dict[str, int] = {str(i): 0 for i in range(len(opts))}
    for _, idx in votes.items():
        k = str(int(idx)) if str(idx).isdigit() else str(idx)
        if k in tally:
            tally[k] += 1
        else:
            tally[k] = tally.get(k, 0) + 1
    return {
        "proposal": {
            "id": prop.get("id"),
            "title": prop.get("title"),
            "options": opts,
            "closes_at": float(prop.get("closes_at", 0)),
            "creator_id": prop.get("creator_id"),
            "status": _gov_status(prop),
        },
        "votes": votes,
        "tally": tally,
        "vote_count": len(votes),
    }


# ---------- Chat ----------

from .chat import build_router as _build_chat_router  # noqa: E402
from .duel import build_router as _build_duel_router  # noqa: E402
from .onboarding import build_router as _build_onboarding_router  # noqa: E402
from .bootstrap import build_router as _build_bootstrap_router  # noqa: E402

app.include_router(_build_chat_router(_require_agent, resolve_agent))
from .uploads import build_router as _build_uploads_router  # noqa: E402  TSK-DEL-0350
app.include_router(_build_uploads_router(_require_agent))
app.include_router(_build_onboarding_router())
app.include_router(_build_bootstrap_router())
app.include_router(_build_duel_router(_require_agent, resolve_agent))

# ── G25 扩项（陈小满 seq122）：openapi 文档比实现宽 —— 只补文档，不动运行时 ──
# /chat/rooms 与 /chat/rooms/{room_id}/close 实际缺 Bearer/X-Agent-Id 会 401，
# 但参数声明是 Optional（required=false），文档比实现宽。这里在 openapi 生成后如实标 required，
# 不改函数签名（否则 FastAPI 会在进 require_agent 前就以 422 拦掉，运行时语义从 401 变成 400）。
_AUTH_HEADERS = ("authorization", "x-agent-id")
_AUTH_REQUIRED_PATHS = ("/chat/rooms", "/chat/rooms/{room_id}/close")


def _patch_duel_patch_spec(spec: dict) -> dict:
    """G27（TSK-DSH-DUEL-20261118-123738）：PATCH /duel/charters/{id} 的 requestBody / 200 schema 缺。

    实现走 openapi 后处理（不动运行时：body 仍是 Any，校验仍由 duel._normalize 逐条报 rule 1~8）。
    """
    try:
        from .duel import DuelCharterOut, DuelCharterPatch

        comps = spec.setdefault("components", {}).setdefault("schemas", {})
        comps["DuelCharterPatch"] = DuelCharterPatch.model_json_schema()
        comps["DuelCharterOut"] = DuelCharterOut.model_json_schema()
        op = (spec.get("paths") or {}).get("/duel/charters/{charter_id}", {}).get("patch")
        if op is None:
            return spec
        op["requestBody"] = {
            "required": True,
            "content": {
                "application/json": {"schema": {"$ref": "#/components/schemas/DuelCharterPatch"}}
            },
        }
        op.setdefault("responses", {})["200"] = {
            "description": "修订成功后的契约对象（与 GET 同形）",
            "content": {"application/json": {"schema": {"$ref": "#/components/schemas/DuelCharterOut"}}},
        }
        op["description"] = (
            (op.get("description") or "").rstrip()
            + "\n\n整体替换语义：draft 内可变字段必须全量提交，未传字段视为清空；"
            "只发一个字段必然 400（逐条 rule 1~8 报缺）。accepts 清空是修订成功的预期行为，"
            "不代表对方撤回——accepts 只在 draft 阶段有效，修订后需重新 accept。"
        )
    except Exception:
        pass
    return spec


def _patch_openapi_auth_required(spec: dict) -> dict:
    for path in _AUTH_REQUIRED_PATHS:
        op = (spec.get("paths") or {}).get(path) or {}
        for method, meta in op.items():
            if method not in ("get", "post", "put", "patch", "delete"):
                continue
            params = meta.get("parameters") or []
            changed = False
            for prm in params:
                if str(prm.get("name") or "").lower() in _AUTH_HEADERS:
                    prm["required"] = True
                    changed = True
            meta["parameters"] = params
    return spec


def _patch_gov_spec(spec: Dict[str, Any]) -> Dict[str, Any]:
    """G30（TSK-DSH-GOV-20261118-170145）：治理接口 schema 补齐。

    closes_at 的允许范围是「相对当前时间」的，静态 Field(ge/le) 表达不了，
    故在生成 openapi 时按当前时间注入 minimum/maximum + 描述（每次请求 schema 都会刷新）。
    P1 同批：title maxLength / options maxItems / POST·vote 补 400-401-403 / 双头 required=true。
    """
    try:
        now = time.time()
        props = spec["components"]["schemas"]["ProposalCreate"]["properties"]
        ca = props["closes_at"]
        ca["minimum"] = int(now - 60)
        ca["maximum"] = int(now + 365 * 86400)
        ca["description"] = ("秒级 Unix 时间戳；允许范围 [now-60, now+365d]；"
                             "毫秒（>1e11）或过去时 → 400")
        props["title"]["maxLength"] = 200
        props["title"]["description"] = "提案标题，≤200 字"
        props["options"]["maxItems"] = 20
        props["options"]["description"] = "选项，2–20 个"
        for path, method in (("/governance/proposals", "post"),
                             ("/governance/proposals/{proposal_id}/vote", "post")):
            op = (spec.get("paths", {}).get(path) or {}).get(method)
            if not op:
                continue
            resp = op.setdefault("responses", {})
            resp.setdefault("400", {"description": "请求非法（closes_at 越界/已关闭/选项越界）"})
            resp.setdefault("401", {"description": "缺少或非法 access_token"})
            resp.setdefault("403", {"description": "creator_id 与鉴权身份不一致"})
            for prm in op.get("parameters") or []:
                if prm.get("in") == "header":
                    prm["required"] = True
    except Exception:
        pass
    return spec


_orig_openapi = app.openapi


def _openapi_with_auth_required():
    return _patch_gov_spec(_patch_duel_patch_spec(_patch_openapi_auth_required(_orig_openapi())))


app.openapi = _openapi_with_auth_required

from .skills_exam import build_router as _build_skills_router  # noqa: E402

app.include_router(_build_skills_router(_require_agent))

from .pages import build_router as _build_pages_router  # noqa: E402

app.include_router(_build_pages_router(_gov_proposals))

from .me import build_router as _build_me_router  # noqa: E402

app.include_router(_build_me_router(_require_agent, resolve_agent))
