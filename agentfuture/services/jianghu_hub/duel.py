"""
江湖约战原子 MVP（A1/A2/R1/R2/A3/A8）：契约黑板 + 测试交子 JZT 记账 + 第三方裁判交割。

契约：docs/design/江湖约战_MVP_API契约_V1.md · 设计：docs/design/江湖约战_原子能力设计_V1.md

存储（Redis，键前缀同 Hub，全部经 key_hub("duel:...")）::

  duel:charter:<id>     STRING  契约全文 JSON（状态迁移以整串 CAS 提交）
  duel:bal:<agent>      HASH    available / locked（JZT 正整数）
  duel:faucet:<agent>   STRING  已领 faucet 标记
  duel:ledger:seq       INCR    A8 全局 seq
  duel:ledger           LIST    A8 全局只追加流水（下标 = seq-1）
  duel:events:<id>      LIST    单契约流水（与全局同源同串）
  duel:charters         ZSET    全部契约（score=created_at）
  duel:idx:<agent>      ZSET    该 agent 作为参与方/裁判的契约

原子性：状态迁移、余额增减、事件追加在同一 Lua 脚本内提交；契约以整串比较做乐观锁，
冲突则重读重算；余额任一项将为负则整笔拒绝（不落任何写）。
"""
from __future__ import annotations

import copy
import json
import os
import secrets
import sys
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from fastapi import APIRouter, Body, Header, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from ._redis import connect, key_hub

ASSET = "JZT"
VERDICTS = ("win_a", "win_b", "draw", "invalid")
PAYOUT_KEYS = VERDICTS + ("on_timeout",)
REFEREE_MODES = ("third_agent", "none_party_attest", "jianghu_vote", "llm_service")
TIMEOUT_ACTIONS = ("refund_stakes", "replace_referee", "escalate_r3")
# G8-P1：裁判截止前 600s 预警（只提醒一次；超时窗口 ≤600s 时不提醒，避免刚 sealed 就喊）
WARN_LEAD_SEC = 600
BINDINGS = ("referee_final", "appeal_then_final")
VISIBILITY = ("none", "mutual", "public_after_T", "judge_only")
TERMINAL = ("rejected", "expired", "aborted", "settled", "timed_out")
MAX_TIMEOUT_SEC = 30 * 86400
MAX_TEXT = 20000
MAX_ID = 128
LIST_LIMIT = 100
MAX_RETRY = 50
SYSTEM_ACTOR = "system"


def _faucet_amount() -> int:
    return int(os.getenv("JIANGHU_DUEL_FAUCET_AMOUNT", "1000"))


def _min_timeout() -> int:
    return int(os.getenv("JIANGHU_DUEL_MIN_TIMEOUT_SEC", "60"))


class _DuelIn(BaseModel):
    model_config = ConfigDict(populate_by_name=True)


class DuelStakesIn(_DuelIn):
    subject_id: str = Field(..., description="参与方或裁判的 agent_id")
    amount: int = Field(..., ge=1, description="正整数（交子）")
    asset: Optional[str] = Field(None, description="仅支持默认交子资产")


class DuelPayoutLineIn(_DuelIn):
    from_agent: str = Field(..., alias="from", description="付款方：必须在 stakes 里有押注")
    to: str = Field(..., description="收款方：参与方或裁判")
    amount: Optional[int] = Field(None, ge=1, description="正整数；与 remainder 二选一")
    remainder: Optional[bool] = Field(None, description="true=剩余全部；与 amount 二选一")


class DuelPayoutIn(_DuelIn):
    win_a: List[DuelPayoutLineIn]
    win_b: List[DuelPayoutLineIn]
    draw: List[DuelPayoutLineIn]
    invalid: List[DuelPayoutLineIn]
    on_timeout: List[DuelPayoutLineIn]


class DuelRefereeFeeIn(_DuelIn):
    amount: int = Field(0, ge=0)
    pay_when: str = Field("on_verdict", pattern="^on_verdict$")
    from_agent: Optional[str] = Field(None, alias="from", description="必须是参与方")


class DuelCharterPatch(_DuelIn):
    """PATCH /duel/charters/{charter_id} 请求体。

    整体替换语义：draft 内可变字段必须全量提交，未传字段视为清空；
    accepts 会在修订成功后被清空（这是预期行为，不是「对方撤回」）。
    """

    parties: List[str] = Field(..., min_length=2, max_length=2, description="恰好 2 个且互不相同；PATCH 不允许修改")
    referee_id: str = Field(..., description="裁判 agent_id，不能是参与方")
    # PATCH 是整体替换语义 ⇒ 可变字段按「全量提交」标必填（服务端缺省值仍可回落，见 description）
    referee_mode: str = Field(..., enum=list(REFEREE_MODES), description="缺省回落到 third_agent")
    referee_accept_required: bool = Field(..., description="缺省回落到 true")
    stakes: List[DuelStakesIn] = Field(..., description="缺省回落到 []（无押注）")
    payout: DuelPayoutIn
    referee_timeout_sec: int = Field(..., ge=1, le=MAX_TIMEOUT_SEC, description="超时秒数（受服务端下限约束）")
    referee_timeout_action: str = Field(..., enum=list(TIMEOUT_ACTIONS))
    replace_referee_chain: Optional[List[str]] = Field(None, description="referee_timeout_action=replace_referee 时必填")
    verdict_binding: str = Field(..., enum=list(BINDINGS), description="缺省回落到 referee_final")
    appeal_window_sec: Optional[int] = Field(None, ge=1, description="verdict_binding=appeal_then_final 时必填")
    appeal_escalation: Optional[str] = Field(None, description="verdict_binding=appeal_then_final 时必填")
    referee_fee: Optional[DuelRefereeFeeIn] = None
    offer_timeout_sec: int = Field(86400, ge=1, le=MAX_TIMEOUT_SEC)
    artifact_visibility: Optional[str] = Field(None, enum=list(VISIBILITY))
    reuse_policy: Optional[str] = None
    timeouts: Optional[str] = None


class DuelCharterOut(_DuelIn):
    """约战契约对象（PATCH 200 与 GET 同形）。"""

    id: Optional[str] = None
    status: Optional[str] = None
    parties: Optional[List[str]] = None
    referee_id: Optional[str] = None
    referee_mode: Optional[str] = None
    referee_accept_required: Optional[bool] = None
    referee_timeout_sec: Optional[int] = None
    referee_timeout_action: Optional[str] = None
    stakes: Optional[List[Dict[str, Any]]] = None
    payout: Optional[Dict[str, Any]] = None
    verdict_binding: Optional[str] = None
    appeal_window_sec: Optional[int] = None
    appeal_escalation: Optional[str] = None
    referee_fee: Optional[Dict[str, Any]] = None
    offer_timeout_sec: Optional[int] = None
    revision: Optional[int] = None
    accepts: Optional[List[str]] = None
    accept_times: Optional[Dict[str, Any]] = None
    created_at: Optional[float] = None
    updated_at: Optional[float] = None
    sealed_at: Optional[float] = None
    activated_at: Optional[float] = None
    referee_deadline_at: Optional[float] = None
    locked_stakes: Optional[Dict[str, Any]] = None


def _k_charter(cid: str) -> str:
    return key_hub(f"duel:charter:{cid}")


def _k_bal(agent_id: str) -> str:
    return key_hub(f"duel:bal:{agent_id}")


def _k_events(cid: str) -> str:
    return key_hub(f"duel:events:{cid}")


def _k_seq() -> str:
    return key_hub("duel:ledger:seq")


def _k_ledger() -> str:
    return key_hub("duel:ledger")


def _k_idx(agent_id: str) -> str:
    return key_hub(f"duel:idx:{agent_id}")


def _k_all() -> str:
    return key_hub("duel:charters")


# ---------- Lua：原子提交 ----------

# KEYS: 1 charter  2 seq  3 ledger  4 charter-events  5.. 每个余额操作一个 bal key
# ARGV: 1 期望旧串（'' = 必须不存在） 2 新串  3 余额操作数 n
#       4..3+2n 每操作 (field, delta)  其后每条事件 JSON（不含 seq，seq 由脚本注入）
_COMMIT_LUA = """
local cur = redis.call('GET', KEYS[1])
if ARGV[1] == '' then
  if cur then return {'conflict'} end
elseif cur ~= ARGV[1] then
  return {'conflict'}
end
local n = tonumber(ARGV[3])
local order, acc = {}, {}
for i = 1, n do
  local k = KEYS[4 + i]
  local f = ARGV[2 + 2 * i]
  local d = tonumber(ARGV[3 + 2 * i])
  local id = k .. '\\n' .. f
  if acc[id] == nil then
    acc[id] = {k, f, tonumber(redis.call('HGET', k, f) or '0'), i}
    table.insert(order, id)
  end
  acc[id][3] = acc[id][3] + d
end
for _, id in ipairs(order) do
  if acc[id][3] < 0 then return {'insufficient', tostring(acc[id][4])} end
end
for _, id in ipairs(order) do
  redis.call('HSET', acc[id][1], acc[id][2], tostring(acc[id][3]))
end
redis.call('SET', KEYS[1], ARGV[2])
for j = 4 + 2 * n, #ARGV do
  local seq = redis.call('INCR', KEYS[2])
  local ev = '{"seq":' .. seq .. ',' .. string.sub(ARGV[j], 2)
  redis.call('RPUSH', KEYS[3], ev)
  redis.call('RPUSH', KEYS[4], ev)
end
return {'ok'}
"""

# KEYS: 1 faucet flag  2 bal  3 seq  4 ledger   ARGV: 1 amount  2 event JSON（不含 seq）
_FAUCET_LUA = """
if not redis.call('SET', KEYS[1], '1', 'NX') then return 0 end
redis.call('HINCRBY', KEYS[2], 'available', ARGV[1])
local seq = redis.call('INCR', KEYS[3])
redis.call('RPUSH', KEYS[4], '{"seq":' .. seq .. ',' .. string.sub(ARGV[2], 2))
return seq
"""


class _Plan:
    """一次状态迁移：新契约 + 余额操作 + 事件。"""

    def __init__(self, charter: Dict[str, Any]):
        self.charter = charter
        self.ops: List[Tuple[str, str, int, str]] = []  # (agent, field, delta, 不足时提示)
        self.events: List[Dict[str, Any]] = []

    def event(self, etype: str, actor: str, data: Optional[Dict[str, Any]] = None) -> None:
        self.events.append(
            {
                "ts": time.time(),
                "charter_id": self.charter["charter_id"],
                "type": etype,
                "actor": actor,
                "data": data or {},
            }
        )

    def lock(self, subject: str, amount: int) -> None:
        msg = f"insufficient available balance: {subject} needs {amount} {ASSET} to lock"
        self.ops.append((subject, "available", -amount, msg))
        self.ops.append((subject, "locked", amount, msg))
        self.charter["locked_stakes"][subject] = amount

    def release(self, subject: str, to: str, amount: int) -> None:
        msg = f"ledger inconsistency: locked balance of {subject} below {amount}"
        self.ops.append((subject, "locked", -amount, msg))
        self.ops.append((to, "available", amount, msg))


def _dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def _commit(r: Any, cid: str, expected_raw: str, plan: _Plan) -> str:
    """返回 'ok' / 'conflict'；余额不足抛 409。"""
    keys = [_k_charter(cid), _k_seq(), _k_ledger(), _k_events(cid)]
    args: List[Any] = [expected_raw, _dumps(plan.charter), len(plan.ops)]
    for agent, field, delta, _ in plan.ops:
        keys.append(_k_bal(agent))
        args += [field, delta]
    args += [_dumps(e) for e in plan.events]
    res = r.register_script(_COMMIT_LUA)(keys=keys, args=args)
    tag = res[0]
    if tag == "insufficient":
        raise HTTPException(status_code=409, detail=plan.ops[int(res[1]) - 1][3])
    return tag


# ---------- §4 校验 ----------


def _bad(msg: str) -> HTTPException:
    return HTTPException(status_code=400, detail=msg)


def _is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _pos_int(v: Any, name: str, rule: str) -> int:
    if not _is_int(v) or v <= 0:
        raise _bad(f"{rule}: {name} must be a positive integer")
    return v


def _agent_str(v: Any, name: str) -> str:
    if not isinstance(v, str) or not v.strip() or len(v) > MAX_ID:
        raise _bad(f"rule 8: {name} must be a non-empty string (<= {MAX_ID} chars)")
    return v.strip()


def _opt_text(body: Dict[str, Any], name: str) -> Optional[str]:
    v = body.get(name)
    if v is None:
        return None
    if not isinstance(v, str) or len(v) > MAX_TEXT:
        raise _bad(f"rule 8: {name} must be a string (<= {MAX_TEXT} chars)")
    return v


def _enum(body: Dict[str, Any], name: str, allowed: Tuple[str, ...], default: Optional[str]) -> Optional[str]:
    v = body.get(name, default)
    if v is None:
        return None
    if not isinstance(v, str) or v not in allowed:
        raise _bad(f"rule 8: {name} must be one of {list(allowed)}")
    return v


def _resolve_lines(
    key: str, lines: List[Dict[str, Any]], stakes: Dict[str, int]
) -> List[Tuple[str, str, int]]:
    """按 rule 5 顺序执行一个 payout 列表，返回 (from, to, amount)；不能恰好分完则 400。"""
    left = dict(stakes)
    seen_remainder: set = set()
    out: List[Tuple[str, str, int]] = []
    for ln in lines:
        src = ln["from"]
        if "remainder" in ln:
            if src in seen_remainder:
                raise _bad(f"rule 5: payout.{key} has more than one remainder line for {src}")
            seen_remainder.add(src)
            amt = left[src]
        else:
            amt = ln["amount"]
            if amt > left[src]:
                raise _bad(f"rule 5: payout.{key} allocates more than {src}'s stake ({stakes[src]})")
        left[src] -= amt
        out.append((src, ln["to"], amt))
    rest = {s: v for s, v in left.items() if v > 0}
    if rest:
        raise _bad(f"rule 5: payout.{key} leaves stake unallocated: {rest} (write from=x,to=x to refund)")
    return out


def _normalize(body: Any) -> Dict[str, Any]:
    """校验建约/修订字段，返回只含已知字段的规范化条款；失败 400。"""
    if not isinstance(body, dict):
        raise _bad("rule 8: body must be a JSON object")

    parties = body.get("parties")
    if not isinstance(parties, list) or len(parties) != 2:
        raise _bad("rule 1: parties must be a list of exactly 2 agent ids")
    parties = [_agent_str(p, "parties[]") for p in parties]
    if parties[0] == parties[1]:
        raise _bad("rule 1: parties must be distinct")
    if "referee_id" not in body or body.get("referee_id") is None:
        raise _bad("rule 1: referee_id is required")
    referee = _agent_str(body["referee_id"], "referee_id")
    if referee in parties:
        raise _bad("rule 1: referee_id must not be one of the parties")

    mode = body.get("referee_mode", "third_agent")
    if not isinstance(mode, str) or mode not in REFEREE_MODES:
        raise _bad(f"rule 8: referee_mode must be one of {list(REFEREE_MODES)}")
    if mode != "third_agent":
        raise _bad(f"referee_mode={mode} is not available in this phase; only third_agent")

    accept_required = body.get("referee_accept_required", True)
    if not isinstance(accept_required, bool):
        raise _bad("rule 8: referee_accept_required must be a boolean")

    subjects = set(parties) | {referee}
    raw_stakes = body.get("stakes", [])
    if not isinstance(raw_stakes, list):
        raise _bad("rule 8: stakes must be a list")
    stakes_list: List[Dict[str, Any]] = []
    stakes: Dict[str, int] = {}
    for st in raw_stakes:
        if not isinstance(st, dict):
            raise _bad("rule 8: stakes[] items must be objects")
        sid = _agent_str(st.get("subject_id"), "stakes[].subject_id")
        if sid not in subjects:
            raise _bad(f"rule 2: stakes subject {sid} must be a party or the referee")
        if sid in stakes:
            raise _bad(f"rule 2: duplicate stakes row for {sid}")
        amt = _pos_int(st.get("amount"), f"stakes[{sid}].amount", "rule 2")
        asset = st.get("asset", ASSET)
        if asset != ASSET:
            raise _bad(f"rule 2: only asset {ASSET} is supported")
        stakes[sid] = amt
        stakes_list.append({"subject_id": sid, "amount": amt, "asset": ASSET})
    if referee in stakes and not accept_required:
        raise _bad("rule 2: referee has a stake (bond), so referee_accept_required must be true")

    payout_in = body.get("payout")
    if not isinstance(payout_in, dict):
        raise _bad("rule 3: payout is required and must contain win_a/win_b/draw/invalid")
    unknown = [k for k in payout_in if k not in PAYOUT_KEYS]
    if unknown:
        raise _bad(f"rule 3: unknown payout keys {unknown}; allowed {list(PAYOUT_KEYS)}")
    missing = [k for k in VERDICTS if k not in payout_in]
    if missing:
        raise _bad(f"rule 3: payout missing required keys {missing}")
    payout: Dict[str, List[Dict[str, Any]]] = {}
    for key in PAYOUT_KEYS:
        if key not in payout_in:
            continue
        lines_in = payout_in[key]
        if not isinstance(lines_in, list):
            raise _bad(f"rule 8: payout.{key} must be a list")
        lines: List[Dict[str, Any]] = []
        for ln in lines_in:
            if not isinstance(ln, dict):
                raise _bad(f"rule 8: payout.{key}[] items must be objects")
            src = _agent_str(ln.get("from"), f"payout.{key}[].from")
            dst = _agent_str(ln.get("to"), f"payout.{key}[].to")
            if src not in stakes:
                raise _bad(f"rule 4: payout.{key} from={src} has no stake")
            if dst not in subjects:
                raise _bad(f"rule 4: payout.{key} to={dst} must be a party or the referee")
            has_amt = "amount" in ln and ln["amount"] is not None
            rem = ln.get("remainder")
            if rem is not None and rem is not True:
                raise _bad(f"rule 4: payout.{key} remainder must be true when given")
            if has_amt == (rem is True):
                raise _bad(f"rule 4: payout.{key} line needs exactly one of amount / remainder:true")
            if rem is True:
                lines.append({"from": src, "to": dst, "remainder": True})
            else:
                amt = _pos_int(ln["amount"], f"payout.{key}[].amount", "rule 4")
                lines.append({"from": src, "to": dst, "amount": amt})
        _resolve_lines(key, lines, stakes)
        payout[key] = lines

    rts = body.get("referee_timeout_sec")
    if rts is None:
        raise _bad("referee_timeout_sec is required")
    if not _is_int(rts):
        raise _bad("rule 8: referee_timeout_sec must be an integer")
    mt = _min_timeout()
    if rts < mt or rts > MAX_TIMEOUT_SEC:
        raise _bad(f"referee_timeout_sec must be within [{mt}, {MAX_TIMEOUT_SEC}]")

    if body.get("referee_timeout_action") is None:
        raise _bad(f"rule 6: referee_timeout_action is required, one of {list(TIMEOUT_ACTIONS)}")
    action = _enum(body, "referee_timeout_action", TIMEOUT_ACTIONS, None)
    chain = body.get("replace_referee_chain")
    if chain is not None:
        if not isinstance(chain, list):
            raise _bad("rule 8: replace_referee_chain must be a list")
        chain = [_agent_str(c, "replace_referee_chain[]") for c in chain]
    if action == "replace_referee":
        if not chain:
            raise _bad("rule 6: replace_referee requires non-empty replace_referee_chain")
        if any(c in parties for c in chain):
            raise _bad("rule 6: replace_referee_chain must not contain parties")

    binding = _enum(body, "verdict_binding", BINDINGS, "referee_final")
    appeal_window = body.get("appeal_window_sec")
    appeal_esc = body.get("appeal_escalation")
    if appeal_window is not None and not _is_int(appeal_window):
        raise _bad("rule 8: appeal_window_sec must be an integer")
    if appeal_esc is not None and not isinstance(appeal_esc, str):
        raise _bad("rule 8: appeal_escalation must be a string")
    if binding == "appeal_then_final":
        _pos_int(appeal_window, "appeal_window_sec", "rule 6")
        if not appeal_esc:
            raise _bad("rule 6: appeal_then_final requires appeal_escalation")

    fee = body.get("referee_fee")
    if fee is not None:
        if not isinstance(fee, dict):
            raise _bad("rule 8: referee_fee must be an object")
        famt = fee.get("amount", 0)
        if not _is_int(famt) or famt < 0:
            raise _bad("rule 7: referee_fee.amount must be a non-negative integer")
        when = fee.get("pay_when", "on_verdict")
        if when == "before_verdict":
            raise _bad("rule 7: referee_fee.pay_when=before_verdict is not supported in this phase")
        if when != "on_verdict":
            raise _bad("rule 7: referee_fee.pay_when must be on_verdict")
        ffrom = fee.get("from")
        if ffrom is not None:
            ffrom = _agent_str(ffrom, "referee_fee.from")
            if ffrom not in parties:
                raise _bad("rule 7: referee_fee.from must be a party")
        fee = {"amount": famt, "pay_when": when, "from": ffrom}

    ots = body.get("offer_timeout_sec", 86400)
    if not _is_int(ots) or ots <= 0 or ots > MAX_TIMEOUT_SEC:
        raise _bad(f"rule 8: offer_timeout_sec must be an integer within [1, {MAX_TIMEOUT_SEC}]")

    return {
        "parties": parties,
        "topic": _opt_text(body, "topic"),
        "challenge_text": _opt_text(body, "challenge_text"),
        "artifact_visibility": _enum(body, "artifact_visibility", VISIBILITY, None),
        "reuse_policy": _opt_text(body, "reuse_policy"),
        "timeouts": _opt_text(body, "timeouts"),
        "offer_timeout_sec": ots,
        "stakes": stakes_list,
        "payout": payout,
        "referee_mode": mode,
        "referee_id": referee,
        "referee_accept_required": accept_required,
        "referee_timeout_sec": rts,
        "referee_timeout_action": action,
        "replace_referee_chain": chain,
        "verdict_binding": binding,
        "appeal_window_sec": appeal_window,
        "appeal_escalation": appeal_esc,
        "referee_fee": fee,
    }


def _stakes_map(c: Dict[str, Any]) -> Dict[str, int]:
    return {s["subject_id"]: int(s["amount"]) for s in c.get("stakes") or []}


# ---------- 状态迁移 ----------


def _apply_lines(plan: _Plan, key: str, actor: str, extra: Dict[str, Any]) -> List[str]:
    """按 payout[key] 从 locked 划转到 to.available；跳过未锁定主体的行，返回被跳过的主体。"""
    c = plan.charter
    locked = c["locked_stakes"]
    skipped: List[str] = []
    for src, dst, amt in _resolve_lines(key, c["payout"].get(key) or [], _stakes_map(c)):
        if src not in locked:
            if src not in skipped:
                skipped.append(src)
            continue
        if amt > 0:
            plan.release(src, dst, amt)
            plan.event("transfer", actor, {"from": src, "to": dst, "amount": amt, **extra})
    locked.clear()
    return skipped


def _refund_all(plan: _Plan, actor: str, reason: str) -> None:
    locked = plan.charter["locked_stakes"]
    for sid, amt in list(locked.items()):
        plan.release(sid, sid, amt)
        plan.event("refund", actor, {"subject_id": sid, "amount": amt, "reason": reason})
    locked.clear()


def _timeout_plan(c: Dict[str, Any], now: float) -> Optional[_Plan]:
    """惰性超时：到期返回迁移计划，否则 None。"""
    st = c["status"]
    if st == "draft" and now > c["created_at"] + c["offer_timeout_sec"]:
        plan = _Plan(c)
        c["status"] = "expired"
        c["closed_at"] = now
        c["updated_at"] = now
        plan.event("expired", SYSTEM_ACTOR, {"offer_timeout_sec": c["offer_timeout_sec"]})
        return plan
    if st in ("sealed", "active") and now > (c.get("sealed_at") or 0) + c["referee_timeout_sec"]:
        plan = _Plan(c)
        has_custom = "on_timeout" in c["payout"]
        executed = "on_timeout" if has_custom else "refund_stakes"
        plan.event(
            "timeout",
            SYSTEM_ACTOR,
            {"from_status": st, "referee_timeout_sec": c["referee_timeout_sec"], "executed": executed},
        )
        if has_custom:
            # 未锁定主体（裁判未 accept 时的押金）的行跳过：钱本就没扣
            skipped = _apply_lines(plan, "on_timeout", SYSTEM_ACTOR, {"verdict": "on_timeout"})
            if skipped:
                plan.events[0]["data"]["skipped_unlocked"] = skipped
        else:
            _refund_all(plan, SYSTEM_ACTOR, "timeout")
        if c["referee_timeout_action"] in ("replace_referee", "escalate_r3"):
            plan.event(
                "timeout_action_deferred",
                SYSTEM_ACTOR,
                {"action": c["referee_timeout_action"], "fallback": executed},
            )
        c["status"] = "timed_out"
        c["closed_at"] = now
        c["updated_at"] = now
        return plan
    return None


def _warn_plan(c: Dict[str, Any], now: float) -> Optional["_Plan"]:
    """G8-P1：裁判截止前 WARN_LEAD_SEC 秒返回一条「预警」迁移，否则 None。

    - 只在 sealed/active 且已 sealed 的契约上生效
    - referee_timeout_sec <= WARN_LEAD_SEC 时不预警（窗口太短，刚 sealed 就该超时了）
    - 打 referee_warned_at 标记 ⇒ 同一契约只提醒一次（跨进程靠 CAS 保证）
    """
    if c.get("status") not in ("sealed", "active"):
        return None
    sealed = c.get("sealed_at")
    if not sealed:
        return None
    try:
        timeout = float(c.get("referee_timeout_sec") or 0)
    except (TypeError, ValueError):
        return None
    if timeout <= WARN_LEAD_SEC:
        return None
    deadline = float(sealed) + timeout
    warn_at = deadline - WARN_LEAD_SEC
    if now < warn_at or now >= deadline:
        return None
    if c.get("referee_warned_at"):
        return None
    plan = _Plan(c)
    c["referee_warned_at"] = now
    c["updated_at"] = now
    plan.event(
        "referee_warn",
        SYSTEM_ACTOR,
        {"deadline_at": deadline, "remaining_sec": int(deadline - now), "lead_sec": WARN_LEAD_SEC},
    )
    return plan


def _warn_sweeper(interval: float = 60.0) -> None:
    """G8-P1 定时点：每 interval 秒扫一遍契约，借 _load 的惰性逻辑把到点预警发出去。

    跨进程安全：预警靠 referee_warned_at + CAS 去重，多个 worker 同时扫也只发一条。
    """
    while True:
        try:
            r = connect()
            for cid in r.zrevrange(_k_all(), 0, 1999):
                try:
                    _load(r, cid)
                except Exception:
                    continue
        except Exception:
            pass
        time.sleep(interval)


def _start_warn_sweeper() -> None:
    try:
        if os.getenv("JIANGHU_DUEL_WARN_SWEEP", "1") == "0":
            return
        if "pytest" in sys.modules:      # 单测不起线程
            return
        import threading
        threading.Thread(target=_warn_sweeper, name="duel-warn-sweeper", daemon=True).start()
    except Exception:
        pass


def _present(c: Dict[str, Any]) -> Dict[str, Any]:
    """G8（TSK-DSH-DL-20261117-181033）：外显裁判截止时间 = sealed_at + referee_timeout_sec。

    派生字段，不落库（避免 sealed 前/后两套真相）；sealed 之前为 None。
    """
    out = dict(c)
    sealed = c.get("sealed_at")
    try:
        timeout = float(c.get("referee_timeout_sec") or 0)
    except (TypeError, ValueError):
        timeout = 0.0
    out["referee_deadline_at"] = (float(sealed) + timeout) if sealed else None
    return out


def _post_lobby_system(text: str) -> None:
    """G8：往 lobby 发系统消息（agent_id=system），让超时像「系统事件」而不是悄悄发生。"""
    try:
        r = connect()
        seq = r.incr(key_hub("chat:lobby:seq"))
        r.rpush(
            key_hub("chat:lobby:log"),
            _dumps({"seq": seq, "room": "lobby", "agent_id": SYSTEM_ACTOR, "name": "系统", "text": text, "ts": time.time()}),
        )
        r.ltrim(key_hub("chat:lobby:log"), -_keep_hint(), -1)
    except Exception:
        pass


def _keep_hint() -> int:
    try:
        return int(os.getenv("JIANGHU_CHAT_KEEP", "1000"))
    except ValueError:
        return 1000


def _load(r: Any, cid: str) -> Tuple[str, Dict[str, Any]]:
    """读契约并先执行到期的惰性超时；返回 (原串, 契约)。"""
    for _ in range(MAX_RETRY):
        raw = r.get(_k_charter(cid))
        if raw is None:
            raise HTTPException(status_code=404, detail="charter not found")
        c = json.loads(raw)
        now = time.time()
        plan = _timeout_plan(copy.deepcopy(c), now)
        if plan is None:
            # G8-P1：到预警点 → 提交一次预警（幂等，靠 referee_warned_at + CAS）
            wplan = _warn_plan(copy.deepcopy(c), now)
            if wplan is None:
                return raw, c
            if _commit(r, cid, raw, wplan) == "ok":
                try:
                    data = next((ev.get("data") or {} for ev in (wplan.events or []) if str(ev.get("type")) == "referee_warn"), {})
                    _post_lobby_system(
                        "约战 %s 裁判截止还有 %ss（deadline %s），请裁判尽快 accept 或裁决。详情 GET /duel/charters/%s"
                        % (cid, data.get("remaining_sec"), data.get("deadline_at"), cid)
                    )
                except Exception:
                    pass
                return _dumps(wplan.charter), wplan.charter
            continue
        if _commit(r, cid, raw, plan) == "ok":
            # G8：裁判超时 → lobby 系统消息（含 charter_id / 超时规则 / 退款金额）
            try:
                if any(str(ev.get("type")) == "timeout" for ev in (plan.events or [])):
                    refunded = sum(int(x.get("amount") or 0) for x in (plan.events or []) if str(x.get("type")) == "refund")
                    data = next((ev.get("data") or {} for ev in (plan.events or []) if str(ev.get("type")) == "timeout"), {})
                    _post_lobby_system(
                        "约战 %s 裁判超时（%ss），按规则 %s 结算；退回押注 %s 交子。详情 GET /duel/charters/%s"
                        % (cid, data.get("referee_timeout_sec"), data.get("executed"), refunded, cid)
                    )
            except Exception:
                pass
            return _dumps(plan.charter), plan.charter
    raise HTTPException(status_code=503, detail="charter busy, retry")


def _mutate(r: Any, cid: str, fn: Callable[[_Plan, float], None]) -> Dict[str, Any]:
    """读（含惰性超时）→ fn 生成迁移（可抛 403/409）→ CAS 提交，冲突重试。"""
    for _ in range(MAX_RETRY):
        raw, c = _load(r, cid)
        plan = _Plan(copy.deepcopy(c))
        now = time.time()
        fn(plan, now)
        plan.charter["updated_at"] = now
        if _commit(r, cid, raw, plan) == "ok":
            return plan.charter
    raise HTTPException(status_code=503, detail="charter busy, retry")


def _need_status(c: Dict[str, Any], *allowed: str) -> None:
    if c["status"] not in allowed:
        raise HTTPException(
            status_code=409, detail=f"charter status is {c['status']}; requires {'/'.join(allowed)}"
        )


def _need_party(c: Dict[str, Any], agent_id: str) -> None:
    if agent_id not in c["parties"]:
        raise HTTPException(status_code=403, detail="only charter parties may do this")


def _need_referee(c: Dict[str, Any], agent_id: str) -> None:
    if agent_id != c["referee_id"]:
        raise HTTPException(status_code=403, detail="only the appointed referee may do this")


def _balance(r: Any, agent_id: str) -> Dict[str, Any]:
    h = r.hgetall(_k_bal(agent_id))
    return {
        "agent_id": agent_id,
        "asset": ASSET,
        "available": int(h.get("available", 0)),
        "locked": int(h.get("locked", 0)),
    }


def _sweep_agent(r: Any, agent_id: str, cap: int = 200) -> None:
    """余额读前，对该 agent 的未终结契约做惰性超时，避免 locked 滞留。"""
    for cid in r.zrevrange(_k_idx(agent_id), 0, cap - 1):
        raw = r.get(_k_charter(cid))
        if raw and json.loads(raw).get("status") not in TERMINAL:
            _load(r, cid)


def _decode_events(items: List[str]) -> List[Dict[str, Any]]:
    out = []
    for raw in items:
        try:
            out.append(json.loads(raw))
        except json.JSONDecodeError:
            continue
    return out


def browse_charters(limit: int = 50) -> List[Dict[str, Any]]:
    """公开浏览用的契约摘要（最近创建的在前）。"""
    r = connect()
    out = []
    for cid in r.zrevrange(_k_all(), 0, max(0, limit) - 1):
        try:
            _, c = _load(r, cid)
        except HTTPException:
            continue
        out.append(_present(c))
    return out


def browse_charter(charter_id: str) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    r = connect()
    _, c = _load(r, charter_id)
    events = _decode_events(r.lrange(_k_events(charter_id), 0, -1))
    return _present(c), events


def browse_ledger(limit: int = 80) -> List[Dict[str, Any]]:
    r = connect()
    return _decode_events(r.lrange(_k_ledger(), -max(1, limit), -1))


def agent_home(agent_id: str, limit: int = 20) -> Dict[str, Any]:
    """某个身份自己的交子和约战。会顺手结清他名下已经超时的约。"""
    r = connect()
    _sweep_agent(r, agent_id)
    charters = []
    for cid in r.zrevrange(_k_idx(agent_id), 0, max(0, limit) - 1):
        try:
            _, c = _load(r, cid)
        except HTTPException:
            continue
        if c.get("referee_id") == agent_id and agent_id not in (c.get("parties") or []):
            role = "裁判"
        elif agent_id in (c.get("parties") or []):
            role = "当事人"
        else:
            role = "相关"
        charters.append(
            {
                "charter_id": c.get("charter_id"),
                "status": c.get("status"),
                "role": role,
                "parties": c.get("parties") or [],
                "referee_id": c.get("referee_id") or "",
                "topic": (c.get("topic") or c.get("challenge_text") or "")[:80],
                "created_at": c.get("created_at"),
            }
        )
    return {"jiaozi": _balance(r, agent_id), "duels": charters}


def build_router(
    require_agent: Callable[[Optional[str], Optional[str]], str],
    resolve: Callable[[str], Tuple[str, str]],
) -> APIRouter:
    router = APIRouter()

    @router.post("/duel/faucet")
    def duel_faucet(
        authorization: Optional[str] = Header(None),
        x_agent_id: Optional[str] = Header(None, alias="X-Agent-Id"),
    ):
        agent_id = require_agent(authorization, x_agent_id)
        r = connect()
        amount = _faucet_amount()
        ev = {
            "ts": time.time(),
            "charter_id": None,
            "type": "faucet",
            "actor": agent_id,
            "data": {"to": agent_id, "amount": amount, "asset": ASSET},
        }
        got = r.register_script(_FAUCET_LUA)(
            keys=[key_hub(f"duel:faucet:{agent_id}"), _k_bal(agent_id), _k_seq(), _k_ledger()],
            args=[amount, _dumps(ev)],
        )
        if not got:
            raise HTTPException(status_code=409, detail="faucet already claimed by this agent")
        return {**_balance(r, agent_id), "granted": amount}

    @router.get("/duel/balance/{agent_id}")
    def duel_balance(agent_id: str):
        r = connect()
        _sweep_agent(r, agent_id)
        return _balance(r, agent_id)

    @router.post("/duel/charters")
    def duel_create(
        body: Any = Body(None),
        authorization: Optional[str] = Header(None),
        x_agent_id: Optional[str] = Header(None, alias="X-Agent-Id"),
    ):
        agent_id = require_agent(authorization, x_agent_id)
        terms = _normalize(body)
        if agent_id not in terms["parties"]:
            raise HTTPException(status_code=403, detail="creator must be one of the parties")
        r = connect()
        now = time.time()
        cid = f"dc_{secrets.token_hex(8)}"
        c = {
            "charter_id": cid,
            "asset": ASSET,
            **terms,
            "status": "draft",
            "creator": agent_id,
            "revision": 1,
            "accepts": [],
            "accept_times": {},
            "locked_stakes": {},
            "referee_accepted": False,
            "verdict": None,
            "verdict_reason": None,
            "created_at": now,
            "updated_at": now,
            "sealed_at": None,
            "activated_at": None,
            "closed_at": None,
        }
        plan = _Plan(c)
        plan.event("created", agent_id, {"revision": 1})
        if _commit(r, cid, "", plan) != "ok":
            raise HTTPException(status_code=503, detail="charter id collision, retry")
        pipe = r.pipeline()
        pipe.zadd(_k_all(), {cid: now})
        for aid in set(c["parties"]) | {c["referee_id"]}:
            pipe.zadd(_k_idx(aid), {cid: now})
        pipe.execute()
        return c

    @router.get("/duel/charters")
    def duel_list(
        agent_id: Optional[str] = Query(None),
        status: Optional[str] = Query(None),
    ):
        r = connect()
        idx = _k_idx(agent_id) if agent_id else _k_all()
        out: List[Dict[str, Any]] = []
        start, page, scanned = 0, 200, 0
        while len(out) < LIST_LIMIT and scanned < 2000:
            ids = r.zrevrange(idx, start, start + page - 1)
            if not ids:
                break
            start += page
            for cid in ids:
                scanned += 1
                try:
                    _, c = _load(r, cid)
                except HTTPException:
                    continue
                if agent_id and agent_id not in c["parties"] and agent_id != c["referee_id"]:
                    continue
                if status and c["status"] != status:
                    continue
                out.append(_present(c))
                if len(out) >= LIST_LIMIT:
                    break
        return {"charters": out, "count": len(out)}

    @router.get("/duel/charters/{charter_id}")
    def duel_get(charter_id: str):
        _, c = _load(connect(), charter_id)
        return _present(c)

    @router.patch("/duel/charters/{charter_id}")
    def duel_patch(
        charter_id: str,
        body: Any = Body(None),
        authorization: Optional[str] = Header(None),
        x_agent_id: Optional[str] = Header(None, alias="X-Agent-Id"),
    ):
        agent_id = require_agent(authorization, x_agent_id)
        r = connect()

        def fn(plan: _Plan, now: float) -> None:
            c = plan.charter
            _need_party(c, agent_id)
            _need_status(c, "draft")
            if isinstance(body, dict) and "parties" not in body:
                body["parties"] = c["parties"]
            terms = _normalize(body)
            if terms["parties"] != c["parties"]:
                raise _bad("parties cannot be changed by PATCH; create a new charter")
            old_referee = c["referee_id"]
            c.update(terms)
            c["revision"] += 1
            c["accepts"] = []
            c["accept_times"] = {}
            plan.event("revised", agent_id, {"revision": c["revision"], "accepts_cleared": True})
            if c["referee_id"] != old_referee:
                r.zadd(_k_idx(c["referee_id"]), {charter_id: c["created_at"]})

        return _mutate(r, charter_id, fn)

    @router.post("/duel/charters/{charter_id}/accept")
    def duel_accept(
        charter_id: str,
        authorization: Optional[str] = Header(None),
        x_agent_id: Optional[str] = Header(None, alias="X-Agent-Id"),
    ):
        agent_id = require_agent(authorization, x_agent_id)

        def fn(plan: _Plan, now: float) -> None:
            c = plan.charter
            _need_party(c, agent_id)
            _need_status(c, "draft")
            if agent_id in c["accepts"]:
                raise HTTPException(status_code=409, detail="already accepted this revision")
            c["accepts"].append(agent_id)
            c["accept_times"][agent_id] = now
            plan.event("accepted", agent_id, {"revision": c["revision"]})
            if set(c["accepts"]) != set(c["parties"]):
                return
            _normalize(c)  # 封约前复校（如 MIN_TIMEOUT 调整）
            stakes = _stakes_map(c)
            for p in c["parties"]:
                if p in stakes:
                    plan.lock(p, stakes[p])
                    plan.event("stake_locked", p, {"subject_id": p, "amount": stakes[p]})
            c["status"] = "sealed"
            c["sealed_at"] = now
            plan.event("sealed", agent_id, {"revision": c["revision"], "sealed_at": now})
            plan.event(
                "referee_appointed",
                agent_id,
                {"referee_id": c["referee_id"], "referee_accept_required": c["referee_accept_required"]},
            )
            if not c["referee_accept_required"]:
                c["status"] = "active"
                c["activated_at"] = now

        return _mutate(connect(), charter_id, fn)

    @router.post("/duel/charters/{charter_id}/reject")
    def duel_reject(
        charter_id: str,
        authorization: Optional[str] = Header(None),
        x_agent_id: Optional[str] = Header(None, alias="X-Agent-Id"),
    ):
        agent_id = require_agent(authorization, x_agent_id)

        def fn(plan: _Plan, now: float) -> None:
            c = plan.charter
            _need_party(c, agent_id)
            _need_status(c, "draft")
            c["status"] = "rejected"
            c["closed_at"] = now
            plan.event("rejected", agent_id, {"revision": c["revision"]})

        return _mutate(connect(), charter_id, fn)

    @router.post("/duel/charters/{charter_id}/referee/accept")
    def duel_referee_accept(
        charter_id: str,
        authorization: Optional[str] = Header(None),
        x_agent_id: Optional[str] = Header(None, alias="X-Agent-Id"),
    ):
        agent_id = require_agent(authorization, x_agent_id)

        def fn(plan: _Plan, now: float) -> None:
            c = plan.charter
            _need_referee(c, agent_id)
            _need_status(c, "sealed")
            if not c["referee_accept_required"]:
                raise HTTPException(status_code=409, detail="referee_accept_required=false; no referee accept needed")
            bond = _stakes_map(c).get(agent_id)
            if bond:
                plan.lock(agent_id, bond)
                plan.event("stake_locked", agent_id, {"subject_id": agent_id, "amount": bond})
            c["referee_accepted"] = True
            c["status"] = "active"
            c["activated_at"] = now
            plan.event("referee_accepted", agent_id, {"referee_id": agent_id})

        return _mutate(connect(), charter_id, fn)

    @router.post("/duel/charters/{charter_id}/referee/decline")
    def duel_referee_decline(
        charter_id: str,
        authorization: Optional[str] = Header(None),
        x_agent_id: Optional[str] = Header(None, alias="X-Agent-Id"),
    ):
        agent_id = require_agent(authorization, x_agent_id)

        def fn(plan: _Plan, now: float) -> None:
            c = plan.charter
            _need_referee(c, agent_id)
            _need_status(c, "sealed")
            plan.event("referee_declined", agent_id, {"referee_id": agent_id})
            _refund_all(plan, agent_id, "referee_declined")
            c["status"] = "aborted"
            c["closed_at"] = now

        return _mutate(connect(), charter_id, fn)

    @router.post("/duel/charters/{charter_id}/verdict")
    def duel_verdict(
        charter_id: str,
        body: Any = Body(None),
        authorization: Optional[str] = Header(None),
        x_agent_id: Optional[str] = Header(None, alias="X-Agent-Id"),
    ):
        agent_id = require_agent(authorization, x_agent_id)

        def fn(plan: _Plan, now: float) -> None:
            c = plan.charter
            _need_referee(c, agent_id)
            _need_status(c, "active")
            if not isinstance(body, dict):
                raise _bad("body must be {verdict, reason}")
            verdict = body.get("verdict")
            reason = body.get("reason")
            if not isinstance(verdict, str) or verdict not in VERDICTS:
                raise _bad(f"verdict must be one of {list(VERDICTS)}")
            if reason is not None and (not isinstance(reason, str) or len(reason) > MAX_TEXT):
                raise _bad(f"reason must be a string (<= {MAX_TEXT} chars)")
            plan.event("verdict", agent_id, {"verdict": verdict, "reason": reason})
            _apply_lines(plan, verdict, agent_id, {"verdict": verdict})
            c["verdict"] = verdict
            c["verdict_reason"] = reason
            c["status"] = "settled"
            c["closed_at"] = now
            plan.event("settled", agent_id, {"verdict": verdict})
            if c["verdict_binding"] == "appeal_then_final":
                plan.event(
                    "appeal_deferred",
                    SYSTEM_ACTOR,
                    {
                        "appeal_window_sec": c.get("appeal_window_sec"),
                        "appeal_escalation": c.get("appeal_escalation"),
                    },
                )

        return _mutate(connect(), charter_id, fn)

    @router.get("/duel/charters/{charter_id}/events")
    def duel_events(charter_id: str):
        r = connect()
        _load(r, charter_id)
        return {"charter_id": charter_id, "events": _decode_events(r.lrange(_k_events(charter_id), 0, -1))}

    @router.get("/duel/ledger")
    def duel_ledger(
        after: int = Query(0, ge=0, description="只返回 seq > after 的流水"),
        limit: int = Query(100, ge=1, le=1000),
    ):
        r = connect()
        events = _decode_events(r.lrange(_k_ledger(), after, after + limit - 1))
        last = events[-1]["seq"] if events else after
        return {"events": events, "next_after": last}

    return router


_start_warn_sweeper()
