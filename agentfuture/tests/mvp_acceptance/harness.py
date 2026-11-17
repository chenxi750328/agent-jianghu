"""约战 MVP 黑盒验收 harness。

只依赖《江湖约战_MVP_API契约_V1》：HTTP 客户端（进程内 TestClient / 线上 httpx）、
测试身份发证、余额与 A8 事件读取、payout 预言（oracle）与断言工具。
不 import、不读取 services/jianghu_hub/duel.py。
"""
from __future__ import annotations

import os
import re
import secrets
import time
from collections import Counter
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

VERDICTS = ("win_a", "win_b", "draw", "invalid")
STAKE = 100


class CaseFail(AssertionError):
    kind = "assertion"


class NotImplementedRoute(CaseFail):
    kind = "not_implemented"


class CaseSkip(Exception):
    pass


class Resp:
    def __init__(self, status: int, body: Any, method: str, path: str):
        self.status = status
        self.body = body
        self.method = method
        self.path = path

    @property
    def detail(self) -> str:
        if isinstance(self.body, dict):
            return str(self.body.get("detail", ""))[:200]
        return str(self.body)[:200]

    def __repr__(self) -> str:
        return f"{self.method} {self.path} -> {self.status} {self.detail}"


def _json_or_text(r: Any) -> Any:
    try:
        return r.json()
    except Exception:
        return r.text


class InProcessTransport:
    label = "inprocess"

    def __init__(self) -> None:
        from fastapi.testclient import TestClient

        from services.jianghu_hub.app import app

        self.app = app
        self.client = TestClient(app)

    def request(self, method: str, path: str, json: Any = None, headers: Optional[dict] = None) -> Resp:
        kw: Dict[str, Any] = {"headers": headers or {}}
        if json is not None:
            kw["json"] = json
        r = self.client.request(method, path, **kw)
        return Resp(r.status_code, _json_or_text(r), method, path)

    def route_templates(self) -> List[str]:
        return list(self.app.openapi().get("paths", {}).keys())


class HttpTransport:
    label = "online"

    def __init__(self, base_url: str) -> None:
        import httpx

        self.base_url = base_url.rstrip("/")
        self.client = httpx.Client(base_url=self.base_url, timeout=30.0)

    def request(self, method: str, path: str, json: Any = None, headers: Optional[dict] = None) -> Resp:
        kw: Dict[str, Any] = {"headers": headers or {}}
        if json is not None:
            kw["json"] = json
        r = self.client.request(method, path, **kw)
        return Resp(r.status_code, _json_or_text(r), method, path)

    def route_templates(self) -> List[str]:
        r = self.request("GET", "/openapi.json")
        if r.status == 200 and isinstance(r.body, dict):
            return list(r.body.get("paths", {}).keys())
        return []


def _tmpl_to_re(t: str) -> "re.Pattern[str]":
    return re.compile("^" + re.sub(r"\{[^/]+\}", "[^/]+", t) + "$")


class Hub:
    """一次运行共享：传输层、管理员密钥、已发证身份、超时参数。"""

    def __init__(self, transport: Any, admin_secret: str, id_prefix: str,
                 short_timeout: int, timeout_margin: float) -> None:
        self.t = transport
        self.admin = admin_secret
        self.id_prefix = id_prefix
        self.short_timeout = short_timeout
        self.timeout_margin = timeout_margin
        self.tokens: Dict[str, str] = {}
        try:
            self._routes = [_tmpl_to_re(p) for p in transport.route_templates()]
        except Exception:
            self._routes = []

    def route_exists(self, path: str) -> bool:
        p = path.split("?", 1)[0]
        return any(rx.match(p) for rx in self._routes)

    def issue(self, tag: str) -> str:
        aid = f"{self.id_prefix}{tag}_{secrets.token_hex(3)}"
        r = self.t.request("POST", "/auth/admin/issue",
                           json={"agent_id": aid, "name": f"mvp-acc {tag}"},
                           headers={"X-Admin-Secret": self.admin})
        if r.status != 200 or not isinstance(r.body, dict) or not r.body.get("access_token"):
            raise CaseFail(f"/auth/admin/issue 发证失败: {r!r}")
        self.tokens[aid] = r.body["access_token"]
        return aid

    def revoke_all(self) -> Tuple[int, int]:
        ok = 0
        for aid in list(self.tokens):
            r = self.t.request("POST", "/auth/admin/revoke", json={"agent_id": aid},
                               headers={"X-Admin-Secret": self.admin})
            ok += int(r.status == 200)
        return ok, len(self.tokens)

    def auth(self, aid: str) -> Dict[str, str]:
        return {"Authorization": f"Bearer {self.tokens[aid]}", "X-Agent-Id": aid}


# ---------------- payout 预言 ----------------

def row(frm: str, to: str, amount: Optional[int] = None) -> Dict[str, Any]:
    if amount is None:
        return {"from": frm, "to": to, "remainder": True}
    return {"from": frm, "to": to, "amount": amount}


def apply_rows(stakes: Dict[str, int], rows: Sequence[dict]) -> List[Tuple[str, str, int]]:
    """按契约 §4 规则 5 顺序执行，返回 (from, to, amount) 列表。"""
    left = dict(stakes)
    out = []
    for r in rows:
        amt = left[r["from"]] if r.get("remainder") else int(r["amount"])
        left[r["from"]] -= amt
        out.append((r["from"], r["to"], amt))
    if any(v != 0 for v in left.values()):
        raise ValueError(f"oracle: payout 未全额分配 {left}")
    return out


def expected_after(pre: Dict[str, Tuple[int, int]], stakes: Dict[str, int],
                   rows: Sequence[dict]) -> Dict[str, Tuple[int, int]]:
    """pre=锁定前 (available, locked)；返回结算后期望值。"""
    av = {a: v[0] for a, v in pre.items()}
    lk = {a: v[1] for a, v in pre.items()}
    for s, amt in stakes.items():
        av[s] -= amt
    for _f, to, amt in apply_rows(stakes, rows):
        av[to] = av.get(to, 0) + amt
    return {a: (av[a], lk.get(a, 0)) for a in av}


def std_charter(A: str, B: str, R: str, *, stake_a: int = STAKE, stake_b: int = STAKE,
                bond: int = 0, timeout: int = 3600, accept_required: bool = True,
                challenge_text: str = "比谁先写出通过的单测（自由文本，不参与划转）",
                **extra: Any) -> Dict[str, Any]:
    """四个 verdict 的划转各不相同，便于断言 A3 只执行 payout[verdict]。"""
    stakes = []
    if stake_a:
        stakes.append({"subject_id": A, "amount": stake_a})
    if stake_b:
        stakes.append({"subject_id": B, "amount": stake_b})
    if bond:
        stakes.append({"subject_id": R, "amount": bond})
    payout: Dict[str, List[dict]] = {k: [] for k in VERDICTS}
    if stake_a and stake_b:
        payout["win_a"] = [row(B, A, stake_b), row(A, A)]
        payout["win_b"] = [row(A, B, stake_a), row(B, B)]
        payout["draw"] = [row(A, A), row(B, B)]
        payout["invalid"] = [row(A, A), row(B, B, stake_b - stake_b * 2 // 5), row(B, A)]
    if bond:
        for k in ("win_a", "win_b", "draw"):
            payout[k].append(row(R, R))
        payout["invalid"] += [row(R, A, bond * 2 // 5), row(R, B)]
    body: Dict[str, Any] = {
        "parties": [A, B],
        "topic": "mvp_acc",
        "challenge_text": challenge_text,
        "artifact_visibility": "mutual",
        "stakes": stakes,
        "payout": payout,
        "referee_mode": "third_agent",
        "referee_id": R,
        "referee_accept_required": accept_required,
        "referee_timeout_sec": timeout,
        "referee_timeout_action": "refund_stakes",
        "verdict_binding": "referee_final",
    }
    body.update(extra)
    return body


def stakes_of(body: Dict[str, Any]) -> Dict[str, int]:
    return {s["subject_id"]: int(s["amount"]) for s in body.get("stakes", [])}


# ---------------- 单条用例上下文 ----------------

class Ctx:
    def __init__(self, hub: Hub) -> None:
        self.hub = hub
        self.evidence: List[str] = []
        self.notes: List[str] = []

    # --- 记录 ---
    def log(self, msg: str) -> None:
        self.evidence.append(msg)

    def note(self, msg: str) -> None:
        self.notes.append(msg)

    # --- 断言 ---
    def check(self, cond: bool, msg: str) -> None:
        if not cond:
            raise CaseFail(msg)

    def eq(self, got: Any, want: Any, msg: str) -> None:
        if got != want:
            raise CaseFail(f"{msg}: 期望 {want!r} 实得 {got!r}")

    def expect(self, r: Resp, codes: Iterable[int], what: str, quiet: bool = False) -> Resp:
        codes = tuple(codes)
        if r.status in codes:
            if not quiet:
                self.log(f"{what}: {r.status}")
            return r
        if r.status == 404 and not self.hub.route_exists(r.path):
            raise NotImplementedRoute(f"{what}: {r.method} {r.path} → 404 路由不存在（未实现）")
        raise CaseFail(f"{what}: 期望 HTTP {codes} 实得 {r.status} detail={r.detail!r}")

    # --- 原始调用 ---
    def call(self, method: str, path: str, agent: Optional[str] = None, json: Any = None,
             headers: Optional[dict] = None) -> Resp:
        h = dict(self.hub.auth(agent)) if agent else {}
        h.update(headers or {})
        return self.hub.t.request(method, path, json=json, headers=h)

    # --- 身份与资金 ---
    def agents(self, *tags: str, faucet: bool = True) -> List[str]:
        out = []
        for t in tags:
            aid = self.hub.issue(t)
            if faucet:
                self.faucet(aid)
            out.append(aid)
        return out

    def faucet(self, aid: str, codes: Iterable[int] = (200, 201)) -> Resp:
        return self.expect(self.call("POST", "/duel/faucet", aid, json={}), codes, f"faucet {aid}")

    def bal(self, aid: str) -> Tuple[int, int]:
        r = self.expect(self.hub.t.request("GET", f"/duel/balance/{aid}"), (200,), f"balance {aid}", quiet=True)
        b = r.body if isinstance(r.body, dict) else {}
        self.eq(b.get("asset"), "JZT", "balance.asset")
        av, lk = b.get("available"), b.get("locked")
        self.check(isinstance(av, int) and isinstance(lk, int), f"balance 字段非整数: {b}")
        self.check(av >= 0 and lk >= 0, f"余额出现负数: {aid} {b}")
        return av, lk

    def bals(self, *aids: str) -> Dict[str, Tuple[int, int]]:
        return {a: self.bal(a) for a in aids}

    def assert_bals(self, want: Dict[str, Tuple[int, int]], what: str) -> None:
        got = self.bals(*want.keys())
        bad = {a: (got[a], want[a]) for a in want if got[a] != want[a]}
        if bad:
            raise CaseFail(f"{what} 余额不符 (实得, 期望): {bad}")
        self.log(f"{what} 余额符合: {got}")

    def total(self, *aids: str) -> int:
        return sum(av + lk for av, lk in self.bals(*aids).values())

    # --- 契约 ---
    @staticmethod
    def _charter(body: Any) -> Dict[str, Any]:
        if isinstance(body, dict) and "charter_id" not in body and isinstance(body.get("charter"), dict):
            return body["charter"]
        return body if isinstance(body, dict) else {}

    def create(self, creator: str, body: Dict[str, Any], codes: Iterable[int] = (200, 201),
               what: str = "建约") -> Dict[str, Any]:
        r = self.expect(self.call("POST", "/duel/charters", creator, json=body), codes, what)
        return self._charter(r.body)

    def create_id(self, creator: str, body: Dict[str, Any]) -> str:
        c = self.create(creator, body)
        cid = c.get("charter_id")
        self.check(bool(cid), f"建约返回缺 charter_id: {c}")
        self.eq(c.get("status"), "draft", "建约后 status")
        return cid

    def get(self, cid: str) -> Dict[str, Any]:
        r = self.expect(self.hub.t.request("GET", f"/duel/charters/{cid}"), (200,), f"GET 契约 {cid}", quiet=True)
        return self._charter(r.body)

    def status(self, cid: str) -> str:
        return self.get(cid).get("status")

    @staticmethod
    def accepts(c: Dict[str, Any]) -> List[str]:
        out = []
        for x in c.get("accepts") or []:
            out.append(x if isinstance(x, str) else (x.get("agent_id") or x.get("agent") or x.get("actor")))
        return out

    def act(self, cid: str, verb: str, aid: Optional[str], codes: Iterable[int], json: Any = None,
            headers: Optional[dict] = None) -> Resp:
        path = f"/duel/charters/{cid}/{verb}"
        return self.expect(self.call("POST", path, aid, json={} if json is None else json, headers=headers),
                           codes, f"{verb} by {aid}")

    def accept(self, cid: str, aid: str, codes: Iterable[int] = (200,)) -> Resp:
        return self.act(cid, "accept", aid, codes)

    def reject(self, cid: str, aid: str, codes: Iterable[int] = (200,)) -> Resp:
        return self.act(cid, "reject", aid, codes, json={"reason": "mvp_acc reject"})

    def ref_accept(self, cid: str, aid: str, codes: Iterable[int] = (200,)) -> Resp:
        return self.act(cid, "referee/accept", aid, codes)

    def ref_decline(self, cid: str, aid: str, codes: Iterable[int] = (200,)) -> Resp:
        return self.act(cid, "referee/decline", aid, codes)

    def verdict(self, cid: str, aid: Optional[str], v: Any, codes: Iterable[int] = (200,),
                headers: Optional[dict] = None, body: Optional[dict] = None) -> Resp:
        b = body if body is not None else {"verdict": v, "reason": f"mvp_acc 判 {v}"}
        return self.act(cid, "verdict", aid, codes, json=b, headers=headers)

    def patch(self, cid: str, aid: str, body: Dict[str, Any], codes: Iterable[int] = (200,)) -> Resp:
        return self.expect(self.call("PATCH", f"/duel/charters/{cid}", aid, json=body), codes, f"PATCH by {aid}")

    # --- A8 ---
    @staticmethod
    def _list(body: Any) -> List[dict]:
        if isinstance(body, list):
            return body
        if isinstance(body, dict):
            for k in ("events", "items", "ledger", "charters", "results"):
                if isinstance(body.get(k), list):
                    return body[k]
        return []

    def events(self, cid: str) -> List[dict]:
        r = self.expect(self.hub.t.request("GET", f"/duel/charters/{cid}/events"), (200,), f"events {cid}", quiet=True)
        evs = self._list(r.body)
        seqs = [e.get("seq") for e in evs]
        self.check(all(isinstance(s, int) for s in seqs), f"事件缺整数 seq: {seqs}")
        self.check(seqs == sorted(seqs) and len(set(seqs)) == len(seqs), f"契约事件 seq 非严格递增: {seqs}")
        return evs

    @staticmethod
    def types(evs: List[dict]) -> List[str]:
        return [e.get("type") for e in evs]

    def ev_summary(self, evs: List[dict]) -> str:
        return ",".join(f"{k}x{v}" if v > 1 else k for k, v in Counter(self.types(evs)).items())

    def transfers(self, cid: str) -> List[Tuple[str, str, int]]:
        return [(e.get("data", {}).get("from"), e.get("data", {}).get("to"), e.get("data", {}).get("amount"))
                for e in self.events(cid) if e.get("type") == "transfer"]

    def ledger(self, after: int = 0, limit: int = 100) -> List[dict]:
        r = self.expect(self.hub.t.request("GET", f"/duel/ledger?after={after}&limit={limit}"), (200,), "ledger", quiet=True)
        return self._list(r.body)

    def ledger_tail_seq(self, max_pages: int = 500) -> int:
        cur = 0
        for _ in range(max_pages):
            page = self.ledger(after=cur, limit=100)
            if not page:
                return cur
            cur = max(int(e["seq"]) for e in page)
        return cur

    # --- 流程片段 ---
    def seal(self, cid: str, A: str, B: str, want: str = "sealed") -> None:
        self.accept(cid, A)
        self.eq(self.status(cid), "draft", "单方 accept 后 status")
        self.accept(cid, B)
        self.eq(self.status(cid), want, "双方 accept 后 status")

    def make_active(self, A: str, B: str, R: str, body: Dict[str, Any]) -> str:
        cid = self.create_id(A, body)
        if body.get("referee_accept_required", True):
            self.seal(cid, A, B, "sealed")
            self.ref_accept(cid, R)
        else:
            self.seal(cid, A, B, "active")
        self.eq(self.status(cid), "active", "裁判就绪后 status")
        return cid

    def sleep_past_timeout(self) -> None:
        s = self.hub.short_timeout + self.hub.timeout_margin
        self.log(f"sleep {s:.1f}s 等待超时（惰性判定）")
        time.sleep(s)

    def assert_no_transfer(self, cid: str, what: str) -> None:
        tr = self.transfers(cid)
        self.eq(len(tr), 0, f"{what} transfer 事件数")


def env_short_timeout(online: bool) -> int:
    default = "61" if online else "2"
    return int(os.getenv("JIANGHU_TEST_REFEREE_TIMEOUT_SEC", default))
